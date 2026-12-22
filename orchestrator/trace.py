"""Lightweight per-action trace of external calls (EASM API, Perception MCP, Entra, DNS).

Only service, endpoint/tool, a short non-secret detail, status and timing are recorded; never
tokens or request bodies. The dashboard starts a trace around each action and stores the summary
in the audit log.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Dict, List, Optional

_active: ContextVar[Optional[List[Dict[str, Any]]]] = ContextVar("call_trace", default=None)

EASM = "Defender EASM API"
MCP = "Perception MCP"
ENTRA = "Microsoft Entra ID"
DNS = "DNS"


def begin() -> List[Dict[str, Any]]:
    calls: List[Dict[str, Any]] = []
    _active.set(calls)
    return calls


def end() -> None:
    _active.set(None)


def record(
    service: str,
    name: str,
    detail: str = "",
    status: Any = None,
    ok: bool = True,
    ms: float = 0.0,
    target: str = "",
) -> None:
    calls = _active.get()
    if calls is None:
        return
    calls.append(
        {
            "service": service,
            "name": name,
            "detail": detail[:160],
            "status": "" if status is None else str(status),
            "ok": ok,
            "ms": round(ms, 1),
            "target": target,
        }
    )


def summarize(calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Collapse repeated identical calls (e.g. 32 paged GET /assets) into one entry with a count."""
    merged: Dict[tuple, Dict[str, Any]] = {}
    for c in calls:
        key = (c["service"], c["name"], c["detail"], c["target"])
        m = merged.get(key)
        if m is None:
            merged[key] = {**c, "count": 1, "failed": 0 if c["ok"] else 1, "statuses": [c["status"]]}
            continue
        m["count"] += 1
        m["ms"] = round(m["ms"] + c["ms"], 1)
        m["failed"] += 0 if c["ok"] else 1
        if c["status"] not in m["statuses"]:
            m["statuses"].append(c["status"])
    out = []
    for m in merged.values():
        m["status"] = ",".join(s for s in m.pop("statuses") if s)
        m["ok"] = m["failed"] == 0
        out.append(m)
    return out
