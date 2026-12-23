"""Release gates: the conditions that separate "it looks finished" from "it is finished"."""

from collections.abc import Sequence

from pydantic import BaseModel

from ai_factory.documents.manual import broken_links
from ai_factory.domain.plan import Plan
from ai_factory.domain.requirements import Priority, RequirementsSpec
from ai_factory.domain.states import TaskStatus
from ai_factory.persistence.models import Finding, Task
from ai_factory.quality.acceptance import CriterionResult, Verdict
from ai_factory.quality.audit import OPINION, is_blocking
from ai_factory.quality.results import SUITE_TITLES, Report, SuiteName, SuiteStatus
from ai_factory.workspace.files import ProjectFiles

REQUIRED_SUITES = tuple(SuiteName)
REQUIRED_DOCUMENTS = (
    "README.md",
    "docs/USER_GUIDE.md",
    "docs/TECHNICAL.md",
    "docs/REQUIREMENTS.md",
    "docs/ARCHITECTURE.md",
    "docs/reports/TESTS.md",
    "docs/reports/AUDIT.md",
)


class Gate(BaseModel):
    key: str
    title: str
    passed: bool
    detail: str


def work_gate(plan: Plan, tasks: Sequence[Task]) -> Gate:
    """Development is only complete when tests confirmed it, not when an agent says so."""
    by_key = {task.key: task for task in tasks}
    pending = [
        f"{planned.key} {by_key[planned.key].status if planned.key in by_key else 'missing'}"
        for planned in plan.tasks
        if planned.kind.is_development
        and (planned.key not in by_key or by_key[planned.key].status != TaskStatus.COMPLETED.value)
    ]
    total = sum(planned.kind.is_development for planned in plan.tasks)
    detail = ", ".join(pending) or f"{total} development tasks completed and verified"
    title = "All the planned work is verified"
    return Gate(key="work", title=title, passed=not pending, detail=detail)


def tests_gate(report: Report) -> Gate:
    problems = []
    for name in REQUIRED_SUITES:
        suite = report.suite(name)
        if suite is None or suite.status is SuiteStatus.NOT_RUN:
            problems.append(f"{SUITE_TITLES[name]}: not run")
        elif suite.status is SuiteStatus.ERROR:
            problems.append(f"{SUITE_TITLES[name]}: could not finish")
        elif suite.status is SuiteStatus.FAILED:
            problems.append(f"{SUITE_TITLES[name]}: {len(suite.failures)} failed")
    detail = "; ".join(problems) or f"{len(report.cases)} checks and tests passed"
    title = "Every test suite ran and passed"
    return Gate(key="tests", title=title, passed=not problems, detail=detail)


def criteria_gate(requirements: RequirementsSpec, results: Sequence[CriterionResult]) -> Gate:
    """No criterion fails, and everything indispensable has been proved at least once."""
    failed = [r.criterion for r in results if r.verdict is Verdict.FAILED]
    unproved = [
        item.id
        for item in requirements.functional
        if item.priority is Priority.MUST
        and not any(r.requirement == item.id and r.verdict is Verdict.VERIFIED for r in results)
    ]
    verified = sum(r.verdict is Verdict.VERIFIED for r in results)
    detail = f"{verified} of {len(results)} criteria verified"
    if failed:
        detail += f"; failed: {', '.join(failed)}"
    if unproved:
        detail += f"; essential requirements without any proof: {', '.join(unproved)}"
    return Gate(
        key="criteria",
        title="The acceptance criteria are met",
        passed=not failed and not unproved,
        detail=detail,
    )


def audit_gate(findings: Sequence[Finding], checks: Sequence[dict[str, str]]) -> Gate:
    blocking = [finding.title for finding in findings if is_blocking(finding)]
    missing = [c["name"] for c in checks if c["status"] == "not_run" and "model" not in c["name"]]
    opinions = sum(finding.source == OPINION for finding in findings)
    detail = f"{len(checks)} checks, {len(findings) - opinions} minor findings"
    if opinions:
        detail += f"; {opinions} opinions of the model are open, for a person to judge"
    if blocking:
        detail = f"Serious findings: {'; '.join(blocking[:5])}"
    elif missing:
        detail = f"Checks that did not run: {', '.join(missing)}"
    return Gate(
        key="audit",
        title="The checks of the audit found nothing serious",
        passed=not blocking and not missing,
        detail=detail,
    )


def documents_gate(files: ProjectFiles) -> Gate:
    existing = set(files.paths())
    missing = [path for path in REQUIRED_DOCUMENTS if path not in existing]
    broken = [
        f"{path} -> {target}"
        for path in REQUIRED_DOCUMENTS
        if path in existing
        for target in broken_links(files.read(path), path, existing)
    ]
    problems = [f"missing: {', '.join(missing)}"] if missing else []
    if broken:
        problems.append(f"broken links: {', '.join(broken)}")
    return Gate(
        key="documents",
        title="The documentation is complete",
        passed=not problems,
        detail="; ".join(problems) or f"{len(REQUIRED_DOCUMENTS)} documents, no broken links",
    )


def integrity_gate(files: ProjectFiles, *, locked: int) -> Gate:
    """Nobody adapted a test, or any other protected file, to the code."""
    changed = files.tampered()
    detail = f"{locked} protected files are intact"
    if changed:
        detail = f"Changed without permission: {', '.join(changed)}"
    return Gate(
        key="integrity",
        title="Tests and contract are the original ones",
        passed=not changed and locked > 0,
        detail=detail,
    )
