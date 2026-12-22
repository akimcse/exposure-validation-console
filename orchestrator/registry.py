"""SQLite-backed Target & Session Registry for operational 2-track orchestration."""

from __future__ import annotations

import csv
import json
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import trace

VALID_STATUSES = ("unverified", "pending_dns", "verified", "excluded", "out_of_scope")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_msft_verify_txt(hostname: str) -> Tuple[bool, List[str]]:
    """Best-effort DNS TXT lookup for _msft-verify.<hostname> using nslookup."""
    record = f"_msft-verify.{hostname}"
    started = time.perf_counter()
    proc = subprocess.run(
        ["nslookup", "-type=TXT", record],
        capture_output=True,
        text=True,
        timeout=15,
    )
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    tokens: List[str] = []
    for line in output.splitlines():
        stripped = line.strip()
        if '"' in stripped and "Non-authoritative" not in stripped and "Server:" not in stripped:
            parts = stripped.split('"')
            if len(parts) >= 2 and parts[1].strip():
                tokens.append(parts[1].strip())
    trace.record(
        trace.DNS,
        "TXT lookup (nslookup)",
        record,
        status="TXT 있음" if tokens else "TXT 없음",
        ok=proc.returncode == 0,
        ms=(time.perf_counter() - started) * 1000,
    )
    return (len(tokens) > 0), tokens


class TargetRegistry:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS targets (
                    hostname TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'unverified',
                    source_kinds TEXT NOT NULL DEFAULT '[]',
                    origins TEXT NOT NULL DEFAULT '[]',
                    findings_json TEXT NOT NULL DEFAULT '[]',
                    high_risk_count INTEGER NOT NULL DEFAULT 0,
                    dns_txt_observed INTEGER NOT NULL DEFAULT 0,
                    notes TEXT DEFAULT '',
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    verified_at TEXT
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    hostname TEXT NOT NULL,
                    playbook_id TEXT NOT NULL,
                    playbook_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    status_detail TEXT DEFAULT '',
                    web_url TEXT DEFAULT '',
                    report_dir TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (hostname) REFERENCES targets(hostname)
                );
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(targets)")}
            if "origins" not in cols:
                conn.execute("ALTER TABLE targets ADD COLUMN origins TEXT NOT NULL DEFAULT '[]'")
                conn.execute(
                    """
                    UPDATE targets SET origins = CASE
                        WHEN source_kinds LIKE '%manual%' THEN '["manual"]'
                        WHEN high_risk_count > 0 THEN '["easm-high-risk"]'
                        ELSE '[]' END
                    """
                )

    def upsert_easm_host(
        self,
        hostname: str,
        source_kinds: List[str],
        findings: List[Dict[str, Any]],
        origins: Optional[List[str]] = None,
        update_findings: bool = True,
    ) -> str:
        """Insert or refresh a host. Origins and asset kinds are merged; findings are only replaced
        when update_findings is True so an inventory sync never wipes high-risk findings."""
        now = _utc_now()
        origins = origins or []
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status, source_kinds, origins FROM targets WHERE hostname = ?", (hostname,)
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO targets (
                        hostname, status, source_kinds, origins, findings_json,
                        high_risk_count, first_seen_at, last_seen_at
                    ) VALUES (?, 'unverified', ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        hostname,
                        json.dumps(sorted(set(source_kinds)), ensure_ascii=False),
                        json.dumps(sorted(set(origins)), ensure_ascii=False),
                        json.dumps(findings if update_findings else [], ensure_ascii=False),
                        len(findings) if update_findings else 0,
                        now,
                        now,
                    ),
                )
                return "unverified"

            merged_kinds = sorted(set(json.loads(row["source_kinds"] or "[]")) | set(source_kinds))
            merged_origins = sorted(set(json.loads(row["origins"] or "[]")) | set(origins))
            if update_findings:
                conn.execute(
                    """
                    UPDATE targets
                    SET source_kinds = ?, origins = ?, findings_json = ?, high_risk_count = ?, last_seen_at = ?
                    WHERE hostname = ?
                    """,
                    (
                        json.dumps(merged_kinds, ensure_ascii=False),
                        json.dumps(merged_origins, ensure_ascii=False),
                        json.dumps(findings, ensure_ascii=False),
                        len(findings),
                        now,
                        hostname,
                    ),
                )
            else:
                conn.execute(
                    "UPDATE targets SET source_kinds = ?, origins = ?, last_seen_at = ? WHERE hostname = ?",
                    (
                        json.dumps(merged_kinds, ensure_ascii=False),
                        json.dumps(merged_origins, ensure_ascii=False),
                        now,
                        hostname,
                    ),
                )
            return str(row["status"])

    def set_status(self, hostname: str, status: str, notes: Optional[str] = None, dns_ok: Optional[bool] = None) -> None:
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Expected one of {VALID_STATUSES}")
        now = _utc_now()
        with self._connect() as conn:
            row = conn.execute("SELECT hostname FROM targets WHERE hostname = ?", (hostname,)).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO targets (
                        hostname, status, notes, dns_txt_observed,
                        first_seen_at, last_seen_at, verified_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        hostname,
                        status,
                        notes or "",
                        1 if dns_ok else 0,
                        now,
                        now,
                        now if status == "verified" else None,
                    ),
                )
            else:
                verified_at = now if status == "verified" else None
                conn.execute(
                    """
                    UPDATE targets
                    SET status = ?,
                        notes = COALESCE(?, notes),
                        dns_txt_observed = COALESCE(?, dns_txt_observed),
                        verified_at = CASE WHEN ? = 'verified' THEN ? ELSE verified_at END
                    WHERE hostname = ?
                    """,
                    (
                        status,
                        notes,
                        (1 if dns_ok else 0) if dns_ok is not None else None,
                        status,
                        verified_at,
                        hostname,
                    ),
                )

    def delete_target(self, hostname: str) -> bool:
        """Remove a host from the registry. Session history is kept; a later sync re-registers the host."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM targets WHERE hostname = ?", (hostname,))
            return cur.rowcount > 0

    def get_target(self, hostname: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM targets WHERE hostname = ?", (hostname,)).fetchone()
        return dict(row) if row else None

    def list_targets(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM targets WHERE status = ? ORDER BY high_risk_count DESC, hostname ASC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM targets ORDER BY status ASC, high_risk_count DESC, hostname ASC"
                ).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["source_kinds"] = json.loads(item["source_kinds"])
            item["origins"] = json.loads(item.get("origins") or "[]")
            item["findings"] = json.loads(item["findings_json"])
            result.append(item)
        return result

    def export_onboarding_csv(self, output_path: str | Path, mark_pending: bool = False) -> List[str]:
        """Export unverified High-risk hosts as 1-domain-per-row CSV for Perception Approved targets upload."""
        unverified = self.list_targets(status="unverified")
        hosts = [t["hostname"] for t in unverified]
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            for host in hosts:
                writer.writerow([host])

        if mark_pending and hosts:
            for host in hosts:
                self.set_status(host, "pending_dns", notes=f"Exported to {out.name}")
        return hosts

    def record_session(
        self,
        session_id: str,
        hostname: str,
        playbook_id: str,
        playbook_name: str,
        status: str,
        status_detail: str = "",
        web_url: str = "",
    ) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, hostname, playbook_id, playbook_name,
                    status, status_detail, web_url, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    status = excluded.status,
                    status_detail = excluded.status_detail,
                    web_url = CASE WHEN excluded.web_url != '' THEN excluded.web_url ELSE sessions.web_url END,
                    updated_at = excluded.updated_at
                """,
                (session_id, hostname, playbook_id, playbook_name, status, status_detail, web_url, now, now),
            )

    def update_session_report(self, session_id: str, report_dir: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET report_dir = ?, updated_at = ? WHERE session_id = ?",
                (report_dir, _utc_now(), session_id),
            )

    def list_sessions(self, active_only: bool = False) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if active_only:
                rows = conn.execute(
                    "SELECT * FROM sessions WHERE status IN ('notStarted', 'running') ORDER BY created_at DESC"
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM sessions ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]
