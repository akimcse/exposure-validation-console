"""Microsoft Perception MCP Server (Streamable HTTP / SSE) client."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from . import trace

DEFAULT_MCP_URL = "https://perception.microsoft.com/mcp"
PROTOCOL_VERSION = "2025-03-26"


def _describe_tool(name: str, args: Dict[str, Any]) -> str:
    """Short, non-secret description of a tool call (target host or session id) for the audit trace."""
    if name == "start_session":
        for item in args.get("inputs", []):
            if item.get("key") == "target" and item.get("values"):
                return f"target: {item['values'][0]}"
        return ""
    sid = args.get("sessionId")
    return f"session: {str(sid)[:8]}…" if sid else ""


class PerceptionMcpClient:
    def __init__(self, access_token: str, url: str = DEFAULT_MCP_URL, timeout: int = 45):
        self.access_token = access_token
        self.url = url
        self.timeout = timeout
        self._session_id: Optional[str] = None
        self._req_id = 0
        self._initialized = False

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id

        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self._session_id = sid
                ct = resp.headers.get("Content-Type", "")
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Perception MCP HTTP {exc.code}: {detail[:500]}") from exc

        if not raw.strip():
            return {}

        if "text/event-stream" in ct:
            last_obj: Dict[str, Any] = {}
            for line in raw.splitlines():
                if line.startswith("data:"):
                    chunk = line[5:].strip()
                    if chunk:
                        last_obj = json.loads(chunk)
            return last_obj

        return json.loads(raw)

    def initialize(self) -> Dict[str, Any]:
        if self._initialized:
            return {}
        started = time.perf_counter()
        ok = False
        try:
            result = self._initialize()
            ok = True
            return result
        finally:
            trace.record(
                trace.MCP,
                "initialize",
                "MCP 세션 초기화",
                status="ok" if ok else "error",
                ok=ok,
                ms=(time.perf_counter() - started) * 1000,
                target=self.url.split("://", 1)[-1],
            )

    def _initialize(self) -> Dict[str, Any]:
        resp = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "easm-perception-orchestrator", "version": "0.1.0"},
                },
            }
        )
        if "error" in resp:
            raise RuntimeError(f"Perception MCP initialize error: {resp['error']}")
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:
            pass
        self._initialized = True
        return resp.get("result", {})

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        self.initialize()
        started = time.perf_counter()
        ok = False
        try:
            result = self._call_tool(name, arguments)
            ok = True
            return result
        finally:
            trace.record(
                trace.MCP,
                name,
                _describe_tool(name, arguments or {}),
                status="ok" if ok else "error",
                ok=ok,
                ms=(time.perf_counter() - started) * 1000,
                target=self.url.split("://", 1)[-1],
            )

    def _call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Any:
        resp = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            }
        )
        if "error" in resp:
            raise RuntimeError(f"Perception MCP tool '{name}' RPC error: {resp['error']}")

        result = resp.get("result") or {}
        if result.get("isError"):
            text = "\n".join(c.get("text", "") for c in result.get("content", []))
            raise RuntimeError(f"Perception MCP tool '{name}' returned error: {text}")

        contents = result.get("content") or []
        if not contents:
            return result
        text = contents[0].get("text", "")
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {"text": text}

    def list_playbooks(self) -> List[Dict[str, Any]]:
        data = self.call_tool("list_playbooks", {})
        return data.get("value", data) if isinstance(data, dict) else data

    def find_playbook(self, unique_name: str = "red-web-pentest") -> Optional[Dict[str, Any]]:
        for pb in self.list_playbooks():
            if pb.get("uniqueName") == unique_name:
                return pb
        return None

    def start_web_pentest_session(
        self,
        playbook_id: str,
        target_host: str,
        exclusions: Optional[List[str]] = None,
        attack_categories: Optional[List[str]] = None,
        action_approval: str = "required",
        method: str = "manual",
    ) -> Dict[str, Any]:
        inputs: List[Dict[str, Any]] = [
            {"key": "target", "type": "target", "values": [target_host]},
        ]
        if exclusions:
            inputs.append({"key": "target-exclusions", "type": "targetExclusions", "values": exclusions})
        if attack_categories:
            inputs.append({"key": "attack-category", "type": "attackCategory", "values": attack_categories})
        if action_approval:
            inputs.append({"key": "action-approval", "type": "actionApproval", "values": [action_approval]})

        return self.call_tool(
            "start_session",
            {"playbookId": playbook_id, "inputs": inputs, "method": method},
        )

    def get_session(self, session_id: str) -> Dict[str, Any]:
        return self.call_tool("get_session", {"sessionId": session_id})

    def list_outputs(self, session_id: str) -> List[Dict[str, Any]]:
        data = self.call_tool("list_outputs", {"sessionId": session_id})
        return data.get("value", []) if isinstance(data, dict) else data

    def read_output(self, session_id: str, output_id: str) -> str:
        data = self.call_tool("read_output", {"sessionId": session_id, "outputId": output_id})
        return data.get("text", "") if isinstance(data, dict) else str(data)

    def get_session_summary(self, session_id: str) -> str:
        data = self.call_tool("get_session_summary", {"sessionId": session_id})
        return data.get("text", "") if isinstance(data, dict) else str(data)
