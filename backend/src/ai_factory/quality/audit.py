"""How the auditors report: checks that ran or did not, and findings."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from ai_factory.persistence.models import Finding

Severity = Literal["critical", "high", "medium", "low"]

OPINION = "model"
"""Source of the findings that come from a language model. They inform; they never block."""


class CheckStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_RUN = "not_run"


@dataclass(frozen=True)
class Check:
    """One automatic check of an audit, whatever its result."""

    name: str
    status: CheckStatus
    detail: str = ""


@dataclass(frozen=True)
class Audit:
    checks: list[Check] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def joined(self, other: "Audit") -> "Audit":
        return Audit([*self.checks, *other.checks], [*self.findings, *other.findings])


def is_blocking(finding: Finding) -> bool:
    """Only facts block a release: a serious problem found by a tool, not by an opinion."""
    return finding.source != OPINION and finding.severity in {"critical", "high"}


def check_of(name: str, findings: Sequence[Finding], *, clean: str) -> Check:
    if findings:
        plural = "s" if len(findings) > 1 else ""
        return Check(name, CheckStatus.FAILED, f"{len(findings)} finding{plural}")
    return Check(name, CheckStatus.PASSED, clean)


def as_data(audit: Audit) -> dict[str, Any]:
    """The part of an audit that is kept as a document. Findings have a table of their own."""
    return {
        "checks": [
            {"name": check.name, "status": check.status.value, "detail": check.detail}
            for check in audit.checks
        ]
    }
