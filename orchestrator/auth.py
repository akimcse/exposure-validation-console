"""Token acquisition helpers supporting separate tenants for EASM and Perception MCP."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from typing import Optional

from . import trace

EASM_SCOPE = "https://easm.defender.microsoft.com/.default"
PERCEPTION_MCP_SCOPE = "https://api.securitycopilot.microsoft.com/Perception.Operate.All"


def _scope_label(scope: str) -> str:
    return {EASM_SCOPE: "scope: Defender EASM", PERCEPTION_MCP_SCOPE: "scope: Perception MCP"}.get(scope, f"scope: {scope}")


def _find_az() -> str:
    for candidate in ("az.cmd", "az"):
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    raise RuntimeError("Azure CLI ('az') not found in PATH. Install Azure CLI or set env token.")


def get_access_token(
    scope: str,
    tenant_id: Optional[str] = None,
    env_var: Optional[str] = None,
    subscription_id: Optional[str] = None,
) -> str:
    """Acquire an Entra ID access token via environment override or Azure CLI delegated login.

    subscription_id pins the signed-in account used by az (az otherwise uses the default
    subscription's account, which breaks when several tenants are logged in).
    """
    if env_var and os.environ.get(env_var):
        trace.record(trace.ENTRA, "access token", f"{_scope_label(scope)} (환경 변수 {env_var})", status="env", ms=0)
        return os.environ[env_var].strip()

    cmd = [_find_az(), "account", "get-access-token", "--scope", scope, "--query", "accessToken", "-o", "tsv"]
    if subscription_id:
        cmd.extend(["--subscription", subscription_id])
    elif tenant_id:
        cmd.extend(["--tenant", tenant_id])

    started = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    trace.record(
        trace.ENTRA,
        "az account get-access-token",
        _scope_label(scope),
        status="ok" if proc.returncode == 0 and proc.stdout.strip() else "error",
        ok=proc.returncode == 0 and bool(proc.stdout.strip()),
        ms=(time.perf_counter() - started) * 1000,
        target=(tenant_id or "")[:8],
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        hint = f"Run: az login --tenant {tenant_id} --scope {scope}" if tenant_id else f"Run: az login --scope {scope}"
        raise RuntimeError(f"Failed to get token for scope '{scope}': {err}\nHint: {hint}")

    token = proc.stdout.strip()
    if not token:
        raise RuntimeError(f"Empty token returned for scope '{scope}'")
    return token
