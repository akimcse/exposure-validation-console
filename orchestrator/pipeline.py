"""Operational 2-track orchestration: EASM High-risk Host -> Registry/Onboarding -> Perception MCP."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .auth import EASM_SCOPE, PERCEPTION_MCP_SCOPE, get_access_token
from .easm_client import EasmClient, EasmWorkspaceConfig
from .perception_mcp import DEFAULT_MCP_URL, PerceptionMcpClient
from .policy import assert_pinned_easm
from .registry import TargetRegistry

# Keyword-based mapping from EASM CVE/Insight titles to Perception attack-category allowedValues
CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "injection": ["sql", "injection", "xss", "rce", "remote code execution", "command", "php", "deserializ"],
    "auth-session": ["auth bypass", "authentication", "session", "login", "jwt", "cookie", "toolshell"],
    "access-control": ["authorization", "privilege", "idor", "access control", "bypass", "file copy"],
    "server-side": ["ssrf", "sharepoint", "apache", "nginx", "iis", "openssl", "server", "buffer overflow"],
    "client-side": ["xss", "csrf", "cors", "clickjack", "client"],
    "crypto-encoding": ["tls", "ssl", "certificate", "cipher", "crypto", "cms"],
    "cloud": ["s3", "blob", "metadata", "iam", "cloud", "azure", "aws"],
    "protocol": ["graphql", "websocket", "http/2", "smuggling"],
}


def in_authorized_scope(hostname: str, cfg: Dict[str, Any]) -> bool:
    """Host must equal or be a subdomain of an entry in authorization.authorized_domains."""
    auth = cfg.get("authorization", {})
    if not auth.get("require_scope_match", True):
        return True
    host = hostname.lower().rstrip(".")
    for domain in auth.get("authorized_domains", []):
        d = domain.lower().strip().lstrip("*.").rstrip(".")
        if d and (host == d or host.endswith("." + d)):
            return True
    return False


def load_config(path: str | Path) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"설정 파일을 찾을 수 없습니다: {p}\nconfig.example.json을 복사해 값을 채운 뒤 -c 옵션으로 지정하거나 config.json으로 저장하세요.")
    with p.open("r", encoding="utf-8-sig") as f:
        return json.load(f)


def build_easm_client(cfg: Dict[str, Any]) -> EasmClient:
    e = cfg["easm"]
    ws_cfg = EasmWorkspaceConfig(
        subscription_id=e["subscription_id"],
        resource_group=e["resource_group"],
        workspace_name=e["workspace_name"],
        region=e["region"],
        tenant_id=e.get("tenant_id"),
    )
    assert_pinned_easm(ws_cfg)
    tok = get_access_token(
        EASM_SCOPE,
        tenant_id=ws_cfg.tenant_id,
        env_var="EASM_ACCESS_TOKEN",
        subscription_id=ws_cfg.subscription_id,
    )
    return EasmClient(ws_cfg, tok)


def build_perception_client(cfg: Dict[str, Any]) -> PerceptionMcpClient:
    p = cfg["perception"]
    tok = get_access_token(
        PERCEPTION_MCP_SCOPE,
        tenant_id=p.get("tenant_id"),
        env_var="PERCEPTION_MCP_ACCESS_TOKEN",
        subscription_id=p.get("subscription_id"),
    )
    return PerceptionMcpClient(tok, url=p.get("mcp_url", DEFAULT_MCP_URL))


def build_registry(cfg: Dict[str, Any], base_dir: Path) -> TargetRegistry:
    db_rel = cfg.get("storage", {}).get("registry_db", "outputs/registry.db")
    db_path = Path(db_rel) if Path(db_rel).is_absolute() else base_dir / db_rel
    return TargetRegistry(db_path)


def suggest_attack_categories(findings: List[Dict[str, Any]]) -> List[str]:
    joined = " ".join((f.get("title") or "").lower() for f in findings)
    matched: List[str] = []
    for cat, words in CATEGORY_KEYWORDS.items():
        if any(w in joined for w in words):
            matched.append(cat)
    return matched


def check_environment(cfg: Dict[str, Any]) -> Dict[str, Any]:
    easm = build_easm_client(cfg)
    confirmed_hosts = easm.count_hosts("confirmed")
    high_metrics = easm.get_high_severity_metrics()

    mcp = build_perception_client(cfg)
    init_info = mcp.initialize()
    playbook_name = cfg["perception"].get("playbook_unique_name", "red-web-pentest")
    pb = mcp.find_playbook(playbook_name)

    return {
        "easm": {
            "workspace": cfg["easm"]["workspace_name"],
            "region": cfg["easm"]["region"],
            "confirmed_hosts": confirmed_hosts,
            "high_severity_metrics": len(high_metrics),
        },
        "perception": {
            "server": init_info.get("serverInfo"),
            "tenant_id": cfg["perception"].get("tenant_id"),
            "playbook_unique_name": playbook_name,
            "playbook_id": pb.get("id") if pb else None,
            "setup_status": pb.get("setupStatus") if pb else "not_found",
            "web_url": pb.get("webUrl") if pb else None,
            "input_keys": [
                i.get("key") for i in (pb.get("triggers", [{}])[0].get("inputs", []))
            ] if pb else [],
        },
    }


SYNC_MODES = ("high-risk", "inventory", "both")


def sync_easm_targets(
    cfg: Dict[str, Any],
    registry: TargetRegistry,
    mode: str = "high-risk",
    strict_host_only: bool = False,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Pull hosts from EASM into the registry.

    high-risk: hosts carrying High Severity insights (everything outside the authorized scope is
               recorded as out_of_scope).
    inventory: every confirmed host inside the authorized scope, regardless of severity. Hosts
               outside the scope are only counted, never stored.
    both:      union of the two.
    """
    if mode not in SYNC_MODES:
        raise ValueError(f"mode must be one of {SYNC_MODES}")
    easm = build_easm_client(cfg)
    allowed_kinds = ("host",) if strict_host_only else tuple(cfg["easm"].get("allowed_kinds", ["host", "page"]))

    candidates: Dict[str, Dict[str, Any]] = {}
    stats: Dict[str, Any] = {"high_risk": None, "inventory": None}
    warnings: List[str] = []

    def candidate(host: str) -> Dict[str, Any]:
        return candidates.setdefault(host, {"origins": set(), "kinds": set(), "findings": []})

    if mode in ("high-risk", "both"):
        hosts, hr_stats = easm.extract_high_risk_hosts(allowed_kinds=allowed_kinds)
        stats["high_risk"] = hr_stats
        for h in hosts:
            c = candidate(h.hostname)
            c["origins"].add("easm-high-risk")
            c["kinds"].update(h.source_kinds)
            c["findings"] = h.findings

    if mode in ("inventory", "both"):
        auth = cfg.get("authorization", {})
        if auth.get("require_scope_match", True) and not auth.get("authorized_domains"):
            warnings.append("authorization.authorized_domains가 비어 있어 인벤토리 모드에서 가져올 호스트가 없습니다.")
            stats["inventory"] = {"state": cfg["easm"].get("inventory_state", "confirmed"), "in_scope_hosts": 0, "skipped": "no authorized domains"}
        else:
            inv_hosts, inv_stats = easm.list_inventory_hosts(state=cfg["easm"].get("inventory_state", "confirmed"))
            in_scope_hosts = [h for h in inv_hosts if in_authorized_scope(h, cfg)]
            inv_stats["in_scope_hosts"] = len(in_scope_hosts)
            inv_stats["skipped_out_of_scope"] = len(inv_hosts) - len(in_scope_hosts)
            stats["inventory"] = inv_stats
            if inv_stats["truncated"]:
                warnings.append("인벤토리가 너무 커서 일부만 조회했습니다.")
            for host in in_scope_hosts:
                c = candidate(host)
                c["origins"].add("easm-inventory")
                c["kinds"].add("host")

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "verified": [],
        "pending_dns": [],
        "unverified": [],
        "excluded": [],
        "out_of_scope": [],
    }
    existing_map = {t["hostname"]: t["status"] for t in registry.list_targets()}
    new_hosts = 0

    for hostname, c in sorted(candidates.items(), key=lambda kv: (-len(kv[1]["findings"]), kv[0])):
        in_scope = in_authorized_scope(hostname, cfg)
        is_new = hostname not in existing_map
        new_hosts += 1 if is_new else 0
        if dry_run:
            status = existing_map.get(hostname, "unverified")
            if status == "out_of_scope" and in_scope:
                status = "unverified"
        else:
            status = registry.upsert_easm_host(
                hostname,
                sorted(c["kinds"]),
                c["findings"],
                origins=sorted(c["origins"]),
                update_findings="easm-high-risk" in c["origins"],
            )
        # Hosts outside the authorized scope never enter the onboarding / pen test queue
        if not in_scope and status in ("unverified", "pending_dns", "verified"):
            status = "out_of_scope"
            if not dry_run:
                registry.set_status(hostname, "out_of_scope", notes="Not in authorization.authorized_domains")
        elif in_scope and status == "out_of_scope" and not dry_run:
            status = "unverified"
            registry.set_status(hostname, "unverified", notes="Now in authorized scope")
        unique_titles = list(dict.fromkeys(f["title"] for f in c["findings"]))
        buckets.setdefault(status, []).append(
            {
                "hostname": hostname,
                "origins": sorted(c["origins"]),
                "source_kinds": sorted(c["kinds"]),
                "new": is_new,
                "high_risk_hits": len(c["findings"]),
                "unique_insights": len(unique_titles),
                "top_findings": unique_titles[:5],
            }
        )

    stats["total_hosts"] = len(candidates)
    stats["new_hosts"] = new_hosts
    stats["already_tracked"] = len(candidates) - new_hosts
    return {
        "mode": mode,
        "dry_run": dry_run,
        "allowed_kinds": list(allowed_kinds),
        "stats": stats,
        "warnings": warnings,
        "buckets": buckets,
    }


def run_pentests(
    cfg: Dict[str, Any],
    registry: TargetRegistry,
    host_filter: Optional[str] = None,
    execute: bool = False,
    approval_override: Optional[str] = None,
    categories_override: Optional[List[str]] = None,
    auto_map_categories: bool = False,
) -> Dict[str, Any]:
    verified = [t for t in registry.list_targets(status="verified") if in_authorized_scope(t["hostname"], cfg)]
    if host_filter:
        verified = [t for t in verified if t["hostname"].lower() == host_filter.lower()]

    if not verified:
        return {
            "executed": False,
            "reason": "No verified targets ready to run. Export CSV, register/verify in Defender portal, and run `verify-target` first.",
            "planned": [],
        }

    mcp = build_perception_client(cfg)
    playbook_name = cfg["perception"].get("playbook_unique_name", "red-web-pentest")
    pb = mcp.find_playbook(playbook_name)
    if not pb:
        raise RuntimeError(f"Playbook '{playbook_name}' not found in Perception catalog.")

    setup_status = pb.get("setupStatus")
    action_approval = approval_override or cfg["perception"].get("action_approval", "required")
    exclusions = cfg["perception"].get("default_exclusions") or []
    max_per_run = int(cfg["perception"].get("max_sessions_per_run", 3))

    planned: List[Dict[str, Any]] = []
    started: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    for target in verified[:max_per_run]:
        hostname = target["hostname"]
        cats = categories_override
        if cats is None and auto_map_categories:
            cats = suggest_attack_categories(target.get("findings", [])) or None

        plan_item = {
            "hostname": hostname,
            "playbook_id": pb["id"],
            "playbook_name": playbook_name,
            "setup_status": setup_status,
            "attack_categories": cats or ["all (default)"],
            "action_approval": action_approval,
            "exclusions": exclusions,
            "high_risk_count": target["high_risk_count"],
        }
        planned.append(plan_item)

        if not execute:
            continue

        if setup_status and setup_status != "ready" and setup_status != "active":
            errors.append(
                {
                    "hostname": hostname,
                    "error": f"Playbook setupStatus is '{setup_status}'. Complete Web App Pen Test Agent setup & allowlist in Defender portal first ({pb.get('webUrl')}).",
                }
            )
            continue

        try:
            sess = mcp.start_web_pentest_session(
                playbook_id=pb["id"],
                target_host=hostname,
                exclusions=exclusions or None,
                attack_categories=cats,
                action_approval=action_approval,
            )
            registry.record_session(
                session_id=sess["id"],
                hostname=hostname,
                playbook_id=pb["id"],
                playbook_name=playbook_name,
                status=sess.get("status", "running"),
                status_detail=sess.get("statusDetail", ""),
                web_url=sess.get("webUrl", ""),
            )
            started.append(
                {
                    "hostname": hostname,
                    "session_id": sess["id"],
                    "status": sess.get("status"),
                    "status_detail": sess.get("statusDetail"),
                    "web_url": sess.get("webUrl"),
                }
            )
        except Exception as exc:
            errors.append({"hostname": hostname, "error": str(exc)})

    return {
        "executed": execute,
        "setup_status": setup_status,
        "planned": planned,
        "started": started,
        "errors": errors,
    }


def _safe_filename(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("_") or "output.txt"


def poll_and_collect_reports(
    cfg: Dict[str, Any],
    registry: TargetRegistry,
    base_dir: Path,
    session_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    mcp = build_perception_client(cfg)
    if session_id:
        sessions = [s for s in registry.list_sessions() if s["session_id"] == session_id]
        if not sessions:
            sessions = [{"session_id": session_id, "hostname": "unknown", "playbook_id": "", "playbook_name": ""}]
    else:
        sessions = registry.list_sessions(active_only=True)

    reports_root = base_dir / cfg.get("storage", {}).get("reports_dir", "outputs/reports")
    updates: List[Dict[str, Any]] = []

    for row in sessions:
        sid = row["session_id"]
        live = mcp.get_session(sid)
        status = live.get("status", "unknown")
        detail = live.get("statusDetail", "")
        web_url = live.get("webUrl") or row.get("web_url", "")

        registry.record_session(
            session_id=sid,
            hostname=row["hostname"],
            playbook_id=row.get("playbook_id", ""),
            playbook_name=row.get("playbook_name", ""),
            status=status,
            status_detail=detail,
            web_url=web_url,
        )

        entry: Dict[str, Any] = {
            "session_id": sid,
            "hostname": row["hostname"],
            "status": status,
            "status_detail": detail,
            "web_url": web_url,
            "action_required": None,
            "saved_files": [],
        }

        if detail == "waitingForInput":
            # Hook point: send Teams webhook / Logic App notification to reviewer
            entry["action_required"] = f"Plan Review approval needed in Defender portal: {web_url}"
        elif status == "succeeded":
            out_dir = reports_root / _safe_filename(f"{row['hostname']}_{sid}")
            out_dir.mkdir(parents=True, exist_ok=True)
            try:
                summary_md = mcp.get_session_summary(sid)
                summary_file = out_dir / "summary.md"
                summary_file.write_text(summary_md, encoding="utf-8")
                entry["saved_files"].append(str(summary_file))
            except Exception:
                pass

            for out_item in mcp.list_outputs(sid):
                if out_item.get("readableAsText"):
                    text = mcp.read_output(sid, out_item["id"])
                    fname = _safe_filename(Path(out_item.get("path") or out_item["id"]).name)
                    target_file = out_dir / fname
                    target_file.write_text(text, encoding="utf-8")
                    entry["saved_files"].append(str(target_file))

            registry.update_session_report(sid, str(out_dir))

        updates.append(entry)

    return updates
