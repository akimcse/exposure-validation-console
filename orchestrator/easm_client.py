"""Microsoft Defender EASM Data Plane REST API client (2024-10-01-preview)."""

from __future__ import annotations

import ipaddress
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import trace
from .policy import assert_pinned_easm

API_VERSION = "2024-10-01-preview"


@dataclass
class EasmWorkspaceConfig:
    subscription_id: str
    resource_group: str
    workspace_name: str
    region: str
    tenant_id: Optional[str] = None

    @property
    def base_url(self) -> str:
        return (
            f"https://{self.region}.easm.defender.microsoft.com"
            f"/subscriptions/{self.subscription_id}"
            f"/resourceGroups/{self.resource_group}"
            f"/workspaces/{self.workspace_name}"
        )


@dataclass
class HighRiskHost:
    hostname: str
    source_kinds: List[str] = field(default_factory=list)
    sample_asset_ids: List[str] = field(default_factory=list)
    findings: List[Dict[str, Any]] = field(default_factory=list)


def _is_ip_literal(value: str) -> bool:
    try:
        ipaddress.ip_address(value.strip("[]"))
        return True
    except ValueError:
        return False


def _extract_hostname(kind: str, name: str) -> Optional[str]:
    """Normalize an EASM asset to a valid non-IP hostname, or return None."""
    if not name:
        return None
    kind_lower = (kind or "").lower()
    raw = name.strip()

    if kind_lower == "ipaddress" or kind_lower == "ipblock":
        return None

    host: Optional[str] = None
    if kind_lower == "host":
        host = raw.lower().rstrip(".")
    elif kind_lower == "page":
        parsed = urllib.parse.urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").lower().rstrip(".")
    elif kind_lower == "domain":
        host = raw.lower().rstrip(".")

    if not host or _is_ip_literal(host):
        return None
    # Wildcard DNS records (*.example.com) are not concrete, testable hosts
    if "*" in host:
        return None
    # Skip non-web DNS artifacts (DKIM, SRV, DMARC, verification TXT hosts)
    if host.startswith("_") or "._domainkey." in host or "._" in host:
        return None
    if "." not in host:
        return None
    return host


def _describe_request(path: str, body: Optional[Dict[str, Any]]) -> str:
    """Short, non-secret description of what a request asked for (filter / metric), for the audit trace."""
    parts: List[str] = []
    query = urllib.parse.parse_qs(urllib.parse.urlparse(path).query)
    if query.get("filter"):
        parts.append(f"filter: {query['filter'][0]}")
    if body:
        if body.get("metricCategories"):
            parts.append("metricCategories: " + ", ".join(body["metricCategories"]))
        if body.get("metric"):
            parts.append(f"metric: {body['metric']}")
    return " · ".join(parts)


class EasmClient:
    def __init__(self, config: EasmWorkspaceConfig, access_token: str, timeout: int = 30):
        assert_pinned_easm(config)
        self.config = config
        self.access_token = access_token
        self.timeout = timeout

    def _request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        sep = "&" if "?" in path else "?"
        url = f"{self.config.base_url}{path}{sep}api-version={API_VERSION}"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        started = time.perf_counter()
        status: Any = None
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status = resp.status
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            status = exc.code
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"EASM API {method} {path} failed ({exc.code}): {detail[:500]}") from exc
        finally:
            trace.record(
                trace.EASM,
                f"{method} {path.split('?')[0]}",
                _describe_request(path, body),
                status=status if status else "error",
                ok=bool(status and status < 400),
                ms=(time.perf_counter() - started) * 1000,
                target=self.config.workspace_name,
            )

    def count_hosts(self, state: str = "confirmed") -> int:
        filt = f'kind = "host" AND state = "{state}"' if state else 'kind = "host"'
        q = urllib.parse.quote(filt)
        data = self._request("GET", f"/assets?filter={q}&maxpagesize=1&responseType=ID")
        return int(data.get("totalElements", 0))

    def get_high_severity_metrics(self) -> List[Dict[str, Any]]:
        """Fetch non-zero child metrics under priority_high_severity."""
        resp = self._request(
            "POST",
            "/reports/assets:getSummary",
            {"metricCategories": ["priority_high_severity"]},
        )
        metrics: List[Dict[str, Any]] = []
        for summary in resp.get("assetSummaries", []):
            children = summary.get("children") or []
            if children:
                for child in children:
                    if (child.get("count") or 0) > 0 and child.get("metric"):
                        metrics.append(child)
            elif (summary.get("count") or 0) > 0 and summary.get("metric"):
                metrics.append(summary)
        return metrics

    def get_metric_snapshot_assets(self, metric: str, page_size: int = 100) -> List[Dict[str, Any]]:
        """Page through all assets in a single EASM metric snapshot."""
        all_assets: List[Dict[str, Any]] = []
        page = 0
        while True:
            snap = self._request(
                "POST",
                "/reports/assets:getSnapshot",
                {"metric": metric, "page": page, "size": page_size},
            )
            assets_obj = snap.get("assets") or {}
            batch = assets_obj.get("value") or []
            all_assets.extend(batch)
            total = int(assets_obj.get("totalElements") or len(all_assets))
            if not batch or len(all_assets) >= total:
                break
            page += 1
        return all_assets

    def get_asset_observations(self, asset_id: str) -> Dict[str, Any]:
        encoded = urllib.parse.quote(asset_id, safe="")
        return self._request("POST", f"/assets/{encoded}:getObservations")

    def list_inventory_hosts(
        self,
        state: str = "confirmed",
        page_size: int = 100,
        max_assets: int = 50000,
    ) -> Tuple[List[str], Dict[str, Any]]:
        """Return normalized non-IP hostnames of kind=host in the given inventory state (no severity filter)."""
        filt = f'kind = "host" AND state = "{state}"' if state else 'kind = "host"'
        q = urllib.parse.quote(filt)
        hosts: Dict[str, None] = {}
        stats = {"state": state, "assets_scanned": 0, "skipped_nonweb": 0, "pages": 0, "truncated": False}
        mark = "*"
        while True:
            data = self._request(
                "GET",
                f"/assets?filter={q}&maxpagesize={page_size}&responseType=REDUCED&mark={urllib.parse.quote(mark, safe='')}",
            )
            batch = data.get("value") or []
            stats["pages"] += 1
            for asset in batch:
                stats["assets_scanned"] += 1
                host = _extract_hostname("host", asset.get("name") or "")
                if host:
                    hosts[host] = None
                else:
                    stats["skipped_nonweb"] += 1
            next_mark = data.get("mark")
            if stats["assets_scanned"] >= max_assets:
                stats["truncated"] = bool(next_mark)
                break
            if not batch or not next_mark or next_mark == mark:
                break
            mark = next_mark
        return sorted(hosts), stats

    def extract_high_risk_hosts(
        self,
        allowed_kinds: Sequence[str] = ("host", "page"),
    ) -> Tuple[List[HighRiskHost], Dict[str, Any]]:
        """Extract deduplicated non-IP hostnames from EASM priority_high_severity snapshots."""
        allowed = {k.lower() for k in allowed_kinds}
        metrics = self.get_high_severity_metrics()

        host_map: Dict[str, HighRiskHost] = {}
        stats = {
            "high_severity_metrics": len(metrics),
            "raw_assets_scanned": 0,
            "skipped_by_kind": {},
            "skipped_ip_or_nonweb": 0,
        }

        for metric_info in metrics:
            metric_id = metric_info["metric"]
            metric_name = metric_info.get("displayName") or metric_id
            assets = self.get_metric_snapshot_assets(metric_id)

            for asset in assets:
                stats["raw_assets_scanned"] += 1
                kind = (asset.get("kind") or "unknown").lower()
                if kind not in allowed:
                    stats["skipped_by_kind"][kind] = stats["skipped_by_kind"].get(kind, 0) + 1
                    continue

                hostname = _extract_hostname(kind, asset.get("name") or "")
                if not hostname:
                    stats["skipped_ip_or_nonweb"] += 1
                    continue

                entry = host_map.setdefault(hostname, HighRiskHost(hostname=hostname))
                if kind not in entry.source_kinds:
                    entry.source_kinds.append(kind)
                aid = asset.get("id")
                if aid and aid not in entry.sample_asset_ids:
                    entry.sample_asset_ids.append(aid)

                finding = {
                    "metric": metric_id,
                    "title": metric_name,
                    "asset_kind": kind,
                    "asset_name": asset.get("name"),
                }
                if finding not in entry.findings:
                    entry.findings.append(finding)

        hosts = sorted(host_map.values(), key=lambda h: (-len(h.findings), h.hostname))
        stats["unique_high_risk_hosts"] = len(hosts)
        return hosts, stats
