"""Local operator dashboard for the EASM -> Perception Web App Pen Test workflow.

Runs under the operator's own `az login` session (Perception MCP only accepts delegated
user tokens), binds to 127.0.0.1 only and requires a per-launch token on every API call.
"""

from __future__ import annotations

import argparse
import hmac
import json
import re
import secrets
import sys
import threading
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

from orchestrator import trace
from orchestrator.pipeline import (
    build_registry,
    check_environment,
    in_authorized_scope,
    load_config,
    poll_and_collect_reports,
    run_pentests,
    sync_easm_targets,
    SYNC_MODES,
)
from orchestrator.registry import check_msft_verify_txt

BASE_DIR = Path(__file__).resolve().parent
INDEX_FILE = BASE_DIR / "dashboard" / "index.html"
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
ACTIVE_STATUSES = ("notStarted", "running")
MAX_BODY = 64 * 1024
MAX_REPORT_BYTES = 512 * 1024


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _group_findings(findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group raw EASM findings by insight title with the affected assets (URLs/hosts)."""
    groups: Dict[str, Dict[str, Any]] = {}
    for f in findings:
        title = f.get("title", "")
        g = groups.setdefault(title, {"title": title, "assets": []})
        name = f.get("asset_name")
        if name and name not in g["assets"]:
            g["assets"].append(name)
    return [{"title": g["title"], "asset_count": len(g["assets"]), "assets": g["assets"][:10]} for g in groups.values()]


class UserError(Exception):
    """Validation problem that should be shown to the operator as-is."""


class DashboardApp:
    def __init__(self, cfg: Dict[str, Any], config_name: str, port: int):
        self.cfg = cfg
        self.config_name = config_name
        self.port = port
        self.registry = build_registry(cfg, BASE_DIR)
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.Lock()
        self._poll_changed = False
        self.last_check: Dict[str, Any] | None = None
        out_dir = BASE_DIR / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        self.audit_path = out_dir / f"audit.{Path(config_name).stem}.log"
        self.csv_path = out_dir / f"approved_targets_pending.{Path(config_name).stem}.csv"
        self.reports_root = BASE_DIR / cfg.get("storage", {}).get("reports_dir", "outputs/reports")

    def audit(self, action: str, params: Dict[str, Any], ok: bool, detail: str = "", calls: List[Dict[str, Any]] | None = None) -> None:
        entry = {"ts": _now(), "action": action, "params": params, "ok": ok, "detail": detail[:300], "calls": calls or []}
        with self.audit_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def audit_tail(self, n: int = 30) -> List[Dict[str, Any]]:
        if not self.audit_path.exists():
            return []
        lines = self.audit_path.read_text(encoding="utf-8").splitlines()[-n:]
        out = []
        for line in reversed(lines):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def state(self) -> Dict[str, Any]:
        targets = []
        for t in self.registry.list_targets():
            targets.append(
                {
                    "hostname": t["hostname"],
                    "status": t["status"],
                    "high_risk_count": t["high_risk_count"],
                    "source_kinds": t["source_kinds"],
                    "origins": t["origins"],
                    "findings": _group_findings(t.get("findings", [])),
                    "notes": t["notes"],
                    "verified_at": t["verified_at"],
                    "first_seen_at": t["first_seen_at"],
                    "last_seen_at": t["last_seen_at"],
                }
            )
        sessions = []
        for s in self.registry.list_sessions():
            sessions.append(
                {
                    "session_id": s["session_id"],
                    "hostname": s["hostname"],
                    "playbook": s["playbook_name"],
                    "status": s["status"],
                    "status_detail": s["status_detail"],
                    "web_url": s["web_url"],
                    "has_report": bool(s["report_dir"]),
                    "created_at": s["created_at"],
                    "updated_at": s["updated_at"],
                }
            )
        e, p = self.cfg["easm"], self.cfg["perception"]
        return {
            "server_time": _now(),
            "config": {
                "name": self.config_name,
                "easm_workspace": e["workspace_name"],
                "easm_region": e["region"],
                "perception_tenant": p.get("tenant_id"),
                "playbook": p.get("playbook_unique_name", "red-web-pentest"),
                "action_approval": p.get("action_approval", "required"),
                "authorized_domains": self.cfg.get("authorization", {}).get("authorized_domains", []),
            },
            "last_check": self.last_check,
            "targets": targets,
            "sessions": sessions,
            "audit": self.audit_tail(200),
        }

    def _require_host(self, body: Dict[str, Any], must_be_in_scope: bool = True) -> str:
        host = str(body.get("hostname") or body.get("host") or "").strip().lower().rstrip(".")
        if not HOST_RE.match(host):
            raise UserError("올바른 호스트명이 아닙니다.")
        if must_be_in_scope and not in_authorized_scope(host, self.cfg):
            raise UserError("authorization.authorized_domains 범위 밖의 호스트입니다.")
        return host

    def do_action(self, body: Dict[str, Any]) -> Dict[str, Any]:
        action = str(body.get("action") or "")
        handlers = {
            "check": self._check,
            "sync": self._sync,
            "add_target": self._add_target,
            "export_csv": self._export_csv,
            "verify_target": self._verify_target,
            "exclude_target": self._exclude_target,
            "delete_target": self._delete_target,
            "reset_target": self._reset_target,
            "plan_run": self._plan_run,
            "start_run": self._start_run,
            "poll": self._poll,
        }
        handler = handlers.get(action)
        if handler is None:
            raise UserError(f"알 수 없는 동작: {action}")
        audit_params = {k: v for k, v in body.items() if k not in ("action",)}
        with self.lock:
            raw_calls = trace.begin()
            self._poll_changed = False
            try:
                try:
                    result = handler(body)
                except Exception as exc:
                    self.audit(action, audit_params, False, str(exc), trace.summarize(raw_calls))
                    raise
                # The 30s background poll is only logged when a session actually changed.
                auto_poll = action == "poll" and not body.get("session_id")
                if not (auto_poll and not self._poll_changed):
                    self.audit(action, audit_params, True, calls=trace.summarize(raw_calls))
            finally:
                trace.end()
        return result

    def _check(self, body: Dict[str, Any]) -> Dict[str, Any]:
        res = check_environment(self.cfg)
        self.last_check = {**res, "checked_at": _now()}
        return res

    def _sync(self, body: Dict[str, Any]) -> Dict[str, Any]:
        mode = str(body.get("mode") or "high-risk")
        if mode not in SYNC_MODES:
            raise UserError("알 수 없는 동기화 모드입니다.")
        res = sync_easm_targets(self.cfg, self.registry, mode=mode, dry_run=bool(body.get("dry_run")))
        hosts = [
            {"hostname": h["hostname"], "status": status, "origins": h["origins"], "new": h["new"], "high_risk_hits": h["high_risk_hits"]}
            for status, items in res["buckets"].items()
            for h in items
        ]
        hosts.sort(key=lambda x: (not x["new"], x["hostname"]))
        return {
            "mode": res["mode"],
            "dry_run": res["dry_run"],
            "stats": res["stats"],
            "warnings": res["warnings"],
            "counts": {k: len(v) for k, v in res["buckets"].items()},
            "hosts": hosts[:500],
            "hosts_truncated": len(hosts) > 500,
        }

    def _add_target(self, body: Dict[str, Any]) -> Dict[str, Any]:
        host = self._require_host(body)
        existing = self.registry.get_target(host)
        if existing:
            raise UserError(f"이미 등록된 호스트입니다 (상태: {existing['status']}).")
        self.registry.upsert_easm_host(host, ["manual"], [], origins=["manual"], update_findings=False)
        self.registry.set_status(host, "unverified", notes=str(body.get("notes") or "Manually added")[:200])
        return {"hostname": host, "status": "unverified"}

    def _export_csv(self, body: Dict[str, Any]) -> Dict[str, Any]:
        hosts = self.registry.export_onboarding_csv(self.csv_path, mark_pending=bool(body.get("mark_pending")))
        return {"count": len(hosts), "hosts": hosts, "csv_path": str(self.csv_path)}

    def _verify_target(self, body: Dict[str, Any]) -> Dict[str, Any]:
        host = self._require_host(body)
        target = self.registry.get_target(host)
        if not target:
            raise UserError("레지스트리에 없는 호스트입니다.")
        if target["status"] in ("excluded", "out_of_scope"):
            raise UserError(f"'{target['status']}' 상태의 호스트는 검증 처리할 수 없습니다.")
        if not body.get("portal_confirmed"):
            raise UserError("Defender 포털 Approved targets에서 Verified를 확인했다는 체크가 필요합니다.")
        dns_ok = None
        if body.get("check_dns"):
            dns_ok, _ = check_msft_verify_txt(host)
            if not dns_ok:
                raise UserError(f"_msft-verify.{host} TXT 레코드를 공개 DNS에서 찾지 못했습니다.")
        self.registry.set_status(host, "verified", notes="Verified in Defender portal (dashboard)", dns_ok=dns_ok)
        return {"hostname": host, "status": "verified", "dns_txt_observed": dns_ok}

    def _exclude_target(self, body: Dict[str, Any]) -> Dict[str, Any]:
        host = self._require_host(body, must_be_in_scope=False)
        if not self.registry.get_target(host):
            raise UserError("레지스트리에 없는 호스트입니다.")
        self.registry.set_status(host, "excluded", notes=str(body.get("reason") or "Excluded by operator")[:200])
        return {"hostname": host, "status": "excluded"}

    def _delete_target(self, body: Dict[str, Any]) -> Dict[str, Any]:
        host = self._require_host(body, must_be_in_scope=False)
        target = self.registry.get_target(host)
        if not target:
            raise UserError("레지스트리에 없는 호스트입니다.")
        if any(s["hostname"] == host and s["status"] in ACTIVE_STATUSES for s in self.registry.list_sessions()):
            raise UserError("진행 중인 세션이 있는 호스트는 삭제할 수 없습니다. 세션을 먼저 중지하거나 완료하세요.")
        self.registry.delete_target(host)
        return {"hostname": host, "deleted_status": target["status"]}

    def _reset_target(self, body: Dict[str, Any]) -> Dict[str, Any]:
        host = self._require_host(body)
        target = self.registry.get_target(host)
        if not target:
            raise UserError("레지스트리에 없는 호스트입니다.")
        self.registry.set_status(host, "unverified", notes="Reset by operator")
        return {"hostname": host, "status": "unverified"}

    def _plan_run(self, body: Dict[str, Any]) -> Dict[str, Any]:
        host = self._require_host(body)
        return run_pentests(self.cfg, self.registry, host_filter=host, execute=False, auto_map_categories=True)

    def _start_run(self, body: Dict[str, Any]) -> Dict[str, Any]:
        host = self._require_host(body)
        if str(body.get("confirm_host") or "").strip().lower() != host:
            raise UserError("확인용 호스트명이 일치하지 않습니다.")
        target = self.registry.get_target(host)
        if not target or target["status"] != "verified":
            raise UserError("'검증됨' 상태의 호스트만 세션을 시작할 수 있습니다.")
        if any(s["hostname"] == host and s["status"] in ACTIVE_STATUSES for s in self.registry.list_sessions()):
            raise UserError("이 호스트에는 이미 진행 중인 세션이 있습니다.")
        # Approval mode always comes from the config (default: required); the UI cannot override it.
        return run_pentests(self.cfg, self.registry, host_filter=host, execute=True, auto_map_categories=True)

    def _poll(self, body: Dict[str, Any]) -> Dict[str, Any]:
        sid = str(body.get("session_id") or "") or None
        before = {s["session_id"]: (s["status"], s["status_detail"], s["report_dir"]) for s in self.registry.list_sessions()}
        updates = poll_and_collect_reports(self.cfg, self.registry, BASE_DIR, session_id=sid)
        after = {s["session_id"]: (s["status"], s["status_detail"], s["report_dir"]) for s in self.registry.list_sessions()}
        self._poll_changed = before != after
        return {"checked": len(updates), "sessions": updates}

    def report_files(self, session_id: str) -> List[str]:
        row = next((s for s in self.registry.list_sessions() if s["session_id"] == session_id), None)
        if not row or not row["report_dir"]:
            return []
        d = Path(row["report_dir"])
        return sorted(p.name for p in d.iterdir() if p.is_file()) if d.is_dir() else []

    def read_report(self, session_id: str, filename: str) -> str:
        row = next((s for s in self.registry.list_sessions() if s["session_id"] == session_id), None)
        if not row or not row["report_dir"]:
            raise UserError("저장된 리포트가 없습니다.")
        base = Path(row["report_dir"]).resolve()
        target = (base / filename).resolve()
        if target.parent != base or not target.is_file():
            raise UserError("허용되지 않은 파일입니다.")
        if target.stat().st_size > MAX_REPORT_BYTES:
            raise UserError("파일이 너무 큽니다. 로컬 폴더에서 직접 여세요.")
        return target.read_text(encoding="utf-8", errors="replace")


def make_handler(app: DashboardApp):
    allowed_hosts = {f"127.0.0.1:{app.port}", f"localhost:{app.port}"}
    allowed_origins = {f"http://{h}" for h in allowed_hosts}
    # All scripts and styles are served from the dashboard itself; nothing inline is allowed.
    csp = (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )
    static_types = {
        "app.css": "text/css; charset=utf-8",
        "app.js": "application/javascript; charset=utf-8",
        "theme.js": "application/javascript; charset=utf-8",
    }

    class Handler(BaseHTTPRequestHandler):
        server_version = "EasmPerceptionDash/0.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", csp)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: Any) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _guard(self, need_token: bool = True) -> bool:
            if (self.headers.get("Host") or "").lower() not in allowed_hosts:
                self._json(403, {"ok": False, "error": "forbidden host"})
                return False
            if need_token and not hmac.compare_digest(self.headers.get("X-Dash-Token", ""), app.token):
                self._json(403, {"ok": False, "error": "invalid token"})
                return False
            return True

        def do_GET(self) -> None:
            url = urlparse(self.path)
            if url.path == "/":
                if not self._guard(need_token=False):
                    return
                html = INDEX_FILE.read_text(encoding="utf-8").replace("__DASH_TOKEN__", app.token)
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            elif url.path.startswith("/static/"):
                if not self._guard(need_token=False):
                    return
                name = url.path[len("/static/"):]
                if name not in static_types:
                    self._json(404, {"ok": False, "error": "not found"})
                    return
                self._send(200, (BASE_DIR / "dashboard" / name).read_bytes(), static_types[name])
            elif url.path == "/api/state":
                if self._guard():
                    self._json(200, {"ok": True, "state": app.state()})
            elif url.path == "/api/report":
                if not self._guard():
                    return
                q = parse_qs(url.query)
                sid = (q.get("session_id") or [""])[0]
                fname = (q.get("file") or [""])[0]
                try:
                    if fname:
                        self._json(200, {"ok": True, "content": app.read_report(sid, fname)})
                    else:
                        self._json(200, {"ok": True, "files": app.report_files(sid)})
                except UserError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
            else:
                self._json(404, {"ok": False, "error": "not found"})

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/api/action":
                self._json(404, {"ok": False, "error": "not found"})
                return
            if not self._guard():
                return
            origin = self.headers.get("Origin")
            if origin and origin not in allowed_origins:
                self._json(403, {"ok": False, "error": "forbidden origin"})
                return
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                self._json(415, {"ok": False, "error": "json required"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                self._json(400, {"ok": False, "error": "bad body size"})
                return
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                self._json(400, {"ok": False, "error": "invalid json"})
                return
            try:
                self._json(200, {"ok": True, "result": app.do_action(body)})
            except UserError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._json(500, {"ok": False, "error": str(exc)[:600]})

    return Handler


class _Server(ThreadingHTTPServer):
    # Windows lets a second process bind a port that is already listening when SO_REUSEADDR is set,
    # which would silently split requests between two dashboards.
    allow_reuse_address = False
    daemon_threads = True


def main() -> int:
    parser = argparse.ArgumentParser(description="Local dashboard for the EASM -> Perception workflow")
    parser.add_argument("-c", "--config", default=str(BASE_DIR / "config.json"), help="Path to config JSON (default: config.json; copy config.example.json)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="Do not open the browser automatically")
    args = parser.parse_args()

    cfg = load_config(args.config)
    app = DashboardApp(cfg, Path(args.config).name, args.port)
    try:
        server = _Server(("127.0.0.1", args.port), make_handler(app))
    except OSError as exc:
        print(f"포트 {args.port}를 사용할 수 없습니다 ({exc}). 이미 대시보드가 실행 중이면 종료하거나 --port로 다른 포트를 지정하세요.")
        return 1
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Dashboard: {url}  (config: {app.config_name})  Ctrl+C to stop")
    if not args.no_open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
