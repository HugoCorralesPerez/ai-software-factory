"""Known vulnerabilities of the pinned packages, from the public OSV database.

Only names and versions of public packages are sent. The check happens when the toolchain is built,
because runs have no network; every report therefore carries its date.
"""

import datetime as dt
from typing import Any, Literal

import httpx2
from pydantic import BaseModel

_QUERY_URL = "https://api.osv.dev/v1/querybatch"
_DETAIL_URL = "https://api.osv.dev/v1/vulns/"
_BATCH = 500


class Package(BaseModel):
    ecosystem: Literal["PyPI", "npm"]
    name: str
    version: str


class Advisory(BaseModel):
    id: str
    package: Package
    summary: str
    severity: str


class AdvisoryReport(BaseModel):
    checked_at: dt.datetime
    source: str = "OSV.dev"
    packages_checked: int = 0
    advisories: list[Advisory] = []
    error: str | None = None
    """Set when the check could not be made. An unknown result is never shown as a clean one."""


def check_advisories(
    packages: list[Package], client: httpx2.Client | None = None
) -> AdvisoryReport:
    now = dt.datetime.now(dt.UTC)
    http = client or httpx2.Client(timeout=30)
    try:
        found = _query(http, packages)
    except (httpx2.HTTPError, ValueError, KeyError) as error:
        return AdvisoryReport(checked_at=now, error=f"{type(error).__name__}: {error}")
    return AdvisoryReport(checked_at=now, packages_checked=len(packages), advisories=found)


def _query(http: httpx2.Client, packages: list[Package]) -> list[Advisory]:
    found: list[Advisory] = []
    for start in range(0, len(packages), _BATCH):
        batch = packages[start : start + _BATCH]
        queries = [
            {"package": {"ecosystem": p.ecosystem, "name": p.name}, "version": p.version}
            for p in batch
        ]
        response = http.post(_QUERY_URL, json={"queries": queries})
        response.raise_for_status()
        for package, result in zip(batch, response.json()["results"], strict=True):
            for item in result.get("vulns", []):
                detail = http.get(f"{_DETAIL_URL}{item['id']}")
                detail.raise_for_status()
                found.append(_advisory(package, detail.json()))
    return found


def _advisory(package: Package, detail: dict[str, Any]) -> Advisory:
    severity = detail.get("database_specific", {}).get("severity", "unknown")
    return Advisory(
        id=detail["id"],
        package=package,
        summary=detail.get("summary") or str(detail.get("details", ""))[:200],
        severity=str(severity).lower(),
    )
