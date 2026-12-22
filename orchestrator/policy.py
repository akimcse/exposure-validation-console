"""Hard pin for the approved EASM workspace.

Only domains approved for testing are seeded into the pinned EASM workspace, so the tool refuses to talk to
any other workspace. The pin lives in a local, git-ignored file (pinned_easm.json in the project root), NOT in
the regular config file, so a config cannot point the tool somewhere else. If the pin file is missing the tool
fails closed and refuses to run.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

PIN_FILE = Path(__file__).resolve().parent.parent / "pinned_easm.json"
PIN_KEYS = ("tenant_id", "subscription_id", "resource_group", "workspace_name", "region")


def load_pin() -> Dict[str, str]:
    if not PIN_FILE.exists():
        raise RuntimeError(
            f"고정할 EASM 워크스페이스 파일이 없습니다: {PIN_FILE.name}. "
            "pinned_easm.example.json을 pinned_easm.json으로 복사해 승인된 워크스페이스 값을 채우세요."
        )
    data = json.loads(PIN_FILE.read_text(encoding="utf-8-sig"))
    missing = [k for k in PIN_KEYS if not str(data.get(k) or "").strip() or str(data[k]).startswith("<")]
    if missing:
        raise RuntimeError(f"{PIN_FILE.name}에 값이 없거나 placeholder입니다: {', '.join(missing)}")
    return {k: str(data[k]).strip() for k in PIN_KEYS}


def assert_pinned_easm(config: Any) -> None:
    """Refuse any EASM workspace other than the pinned one (checked before any token or API call)."""
    pin = load_pin()
    mismatched = [k for k, expected in pin.items() if str(getattr(config, k, "") or "").lower() != expected.lower()]
    if mismatched:
        raise RuntimeError(
            f"EASM 워크스페이스는 '{pin['workspace_name']}'(rg: {pin['resource_group']}, {pin['region']})로 "
            f"고정되어 있습니다. 설정이 다른 값을 가리킵니다: {', '.join(mismatched)} "
            f"(요청: {getattr(config, 'workspace_name', '?')})."
        )
