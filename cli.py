"""CLI for the operational Defender EASM -> Microsoft Perception Web App Pen Test orchestrator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from orchestrator.pipeline import (
    build_registry,
    check_environment,
    in_authorized_scope,
    load_config,
    poll_and_collect_reports,
    run_pentests,
    sync_easm_targets,
)
from orchestrator.registry import check_msft_verify_txt

BASE_DIR = Path(__file__).resolve().parent


def _print_json(data: object) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    print(json.dumps(data, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Operational EASM High-risk Host -> Microsoft Perception Web App Pen Test Orchestrator"
    )
    parser.add_argument(
        "-c",
        "--config",
        default=str(BASE_DIR / "config.json"),
        help="Path to config JSON (default: config.json; copy config.example.json)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="Verify EASM workspace & Perception MCP connectivity + setupStatus")

    p_sync = sub.add_parser("sync", help="Pull hosts from EASM into the Target Registry (high-risk / inventory / both)")
    p_sync.add_argument(
        "--mode",
        choices=["high-risk", "inventory", "both"],
        default="high-risk",
        help="high-risk: hosts with High Severity insights (default). inventory: all confirmed hosts inside authorized_domains. both: union",
    )
    p_sync.add_argument("--strict-host-only", action="store_true", help="High-risk mode only: include EASM kind='host' (exclude kind='page')")
    p_sync.add_argument("--dry-run", action="store_true", help="Preview extraction without writing to SQLite registry")

    p_list = sub.add_parser("list-targets", help="List tracked targets in the SQLite Registry")
    p_list.add_argument("--status", choices=["unverified", "pending_dns", "verified", "excluded", "out_of_scope"], help="Filter by status")

    p_add = sub.add_parser("add-target", help="Manually register a host you own/are authorized to test (must match authorized_domains)")
    p_add.add_argument("hostname", help="Exact hostname (e.g. shop.contoso.com)")
    p_add.add_argument("--notes", default="", help="Authorization reference (ticket / approval ID)")

    p_csv = sub.add_parser("export-csv", help="Export unverified High-risk hosts to Perception Approved targets CSV")
    p_csv.add_argument("--out", default=None, help="Output CSV path (default: outputs/approved_targets_pending.<config name>.csv)")
    p_csv.add_argument("--mark-pending", action="store_true", help="Move exported targets from unverified -> pending_dns")

    p_verify = sub.add_parser("verify-target", help="Mark a host as verified after portal Approved targets + DNS Verify")
    p_verify.add_argument("hostname", help="Exact verified hostname (e.g. app.contoso.com)")
    p_verify.add_argument("--check-dns", action="store_true", help="Check _msft-verify.<hostname> TXT record before marking")
    p_verify.add_argument("--notes", default="", help="Optional verification note")

    p_excl = sub.add_parser("exclude-target", help="Exclude a host from automated pen testing")
    p_excl.add_argument("hostname", help="Hostname to exclude")
    p_excl.add_argument("--reason", default="Excluded by operator", help="Exclusion reason")

    p_del = sub.add_parser("delete-target", help="Remove a host from the registry (re-registered by the next sync if EASM still reports it)")
    p_del.add_argument("hostname", help="Hostname to delete")

    p_run = sub.add_parser("run", help="Plan (default dry-run) or execute Perception Web App Pen Test sessions for verified targets")
    p_run.add_argument("--host", help="Run only for a specific verified hostname")
    p_run.add_argument("--execute", action="store_true", help="Actually invoke Perception MCP start_session (omit for dry-run)")
    p_run.add_argument("--approval", choices=["required", "not-required"], help="Override action-approval policy")
    p_run.add_argument("--categories", nargs="+", help="Explicit attack-category values")
    p_run.add_argument("--auto-categories", action="store_true", help="Map EASM findings keywords to Perception attack-category")

    p_poll = sub.add_parser("poll", help="Poll active Perception sessions, surface Plan Review URLs, and save reports")
    p_poll.add_argument("--session-id", help="Poll a specific Perception session ID")

    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    registry = build_registry(cfg, BASE_DIR)

    if args.command == "check":
        _print_json(check_environment(cfg))
        return 0

    if args.command == "sync":
        res = sync_easm_targets(cfg, registry, mode=args.mode, strict_host_only=args.strict_host_only, dry_run=args.dry_run)
        _print_json(res)
        return 0

    if args.command == "add-target":
        if not in_authorized_scope(args.hostname, cfg):
            _print_json({"added": False, "hostname": args.hostname, "reason": "Host is not covered by authorization.authorized_domains in the config."})
            return 1
        existing = registry.get_target(args.hostname)
        if existing:
            _print_json({"added": False, "hostname": args.hostname, "status": existing["status"], "reason": "Already tracked; status left unchanged."})
            return 0
        registry.upsert_easm_host(args.hostname, ["manual"], [], origins=["manual"], update_findings=False)
        registry.set_status(args.hostname, "unverified", notes=args.notes or "Manually added")
        _print_json({"added": True, "hostname": args.hostname, "status": "unverified", "next": "export-csv -> Approved targets + DNS TXT verify -> verify-target"})
        return 0

    if args.command == "list-targets":
        targets = registry.list_targets(status=args.status)
        summary = [
            {
                "hostname": t["hostname"],
                "status": t["status"],
                "high_risk_count": t["high_risk_count"],
                "source_kinds": t["source_kinds"],
                "origins": t["origins"],
                "dns_txt_observed": bool(t["dns_txt_observed"]),
                "notes": t["notes"],
            }
            for t in targets
        ]
        _print_json({"count": len(summary), "targets": summary})
        return 0

    if args.command == "export-csv":
        out_path = args.out or str(BASE_DIR / "outputs" / f"approved_targets_pending.{Path(args.config).stem}.csv")
        hosts = registry.export_onboarding_csv(out_path, mark_pending=args.mark_pending)
        _print_json({"exported_count": len(hosts), "csv_path": out_path, "hosts": hosts, "marked_pending": args.mark_pending})
        return 0

    if args.command == "verify-target":
        dns_ok = None
        tokens = []
        if args.check_dns:
            dns_ok, tokens = check_msft_verify_txt(args.hostname)
            if not dns_ok:
                _print_json(
                    {
                        "verified": False,
                        "hostname": args.hostname,
                        "reason": f"TXT record _msft-verify.{args.hostname} not found in public DNS. Publish TXT and verify in Defender portal first.",
                    }
                )
                return 1
        registry.set_status(args.hostname, "verified", notes=args.notes or "Verified in Defender portal", dns_ok=dns_ok)
        _print_json({"verified": True, "hostname": args.hostname, "dns_txt_observed": dns_ok, "txt_tokens": tokens})
        return 0

    if args.command == "exclude-target":
        registry.set_status(args.hostname, "excluded", notes=args.reason)
        _print_json({"excluded": True, "hostname": args.hostname, "reason": args.reason})
        return 0

    if args.command == "delete-target":
        host = args.hostname.strip().lower().rstrip(".")
        active = [s for s in registry.list_sessions(active_only=True) if s["hostname"] == host]
        if active:
            _print_json({"deleted": False, "hostname": host, "reason": "Host has an active session. Stop or finish it first."})
            return 1
        deleted = registry.delete_target(host)
        _print_json({"deleted": deleted, "hostname": host, "reason": None if deleted else "Not in the registry."})
        return 0 if deleted else 1

    if args.command == "run":
        res = run_pentests(
            cfg,
            registry,
            host_filter=args.host,
            execute=args.execute,
            approval_override=args.approval,
            categories_override=args.categories,
            auto_map_categories=args.auto_categories,
        )
        _print_json(res)
        return 0

    if args.command == "poll":
        res = poll_and_collect_reports(cfg, registry, BASE_DIR, session_id=args.session_id)
        _print_json({"checked": len(res), "sessions": res})
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
