"""The conditions that separate "it looks finished" from "it is finished"."""

from pathlib import Path

import pytest

from ai_factory.agents import planner
from ai_factory.agents.profiles import PLATFORM
from ai_factory.delivery import gates
from ai_factory.domain.states import TaskStatus
from ai_factory.persistence.models import Finding, Task
from ai_factory.quality.acceptance import CriterionResult, Verdict
from ai_factory.quality.results import Case, CaseStatus, Report, SuiteName, SuiteResult
from ai_factory.workspace.files import ProjectFiles
from tests.support.library import load_blueprint
from tests.support.records import task
from tests.support.requirements import REQUIREMENTS

PLAN = planner.outline_plan(load_blueprint())
CHECKS = [
    {"name": "Secrets in the code", "status": "passed", "detail": ""},
    {"name": "Review by the model", "status": "not_run", "detail": "No answer"},
]


def finished_tasks() -> list[Task]:
    tasks = [task(item.key) for item in PLAN.tasks if item.kind.is_development]
    for item in tasks:
        item.status = TaskStatus.COMPLETED.value
    return tasks


def full_report() -> Report:
    return Report(
        tuple(
            SuiteResult.from_cases(name, [Case(name, "works", CaseStatus.PASSED)], duration_ms=1)
            for name in SuiteName
        )
    )


def results(**verdicts: Verdict) -> list[CriterionResult]:
    """Every criterion verified, except the ones that are given: ``AC_1_1=Verdict.FAILED``."""
    return [
        CriterionResult(
            criterion=item.id,
            requirement=item.requirement_id,
            sentence=item.sentence,
            verdict=verdicts.get(item.id.replace("-", "_").replace(".", "_"), Verdict.VERIFIED),
        )
        for item in REQUIREMENTS.acceptance_criteria
    ]


def finding(source: str, severity: str) -> Finding:
    return Finding(source=source, severity=severity, title="A password in the code", status="open")


def test_the_work_is_done_when_tests_confirmed_it() -> None:
    tasks = finished_tasks()
    assert gates.work_gate(PLAN, tasks).passed
    tasks[0].status = TaskStatus.UNVERIFIED.value
    gate = gates.work_gate(PLAN, tasks[:-1])
    assert not gate.passed
    assert f"{tasks[0].key} unverified" in gate.detail
    assert f"{tasks[-1].key} missing" in gate.detail


@pytest.mark.parametrize(
    ("bad", "detail"),
    [
        (SuiteResult.not_run(SuiteName.E2E, "No browser"), "in a browser: not run"),
        (SuiteResult.error(SuiteName.E2E, "Out of time"), "in a browser: could not finish"),
        (
            SuiteResult.from_cases(
                SuiteName.E2E, [Case(SuiteName.E2E, "x", CaseStatus.FAILED)], duration_ms=1
            ),
            "in a browser: 1 failed",
        ),
    ],
)
def test_a_suite_that_did_not_pass_stops_the_release(bad: SuiteResult, detail: str) -> None:
    assert gates.tests_gate(full_report()).passed
    gate = gates.tests_gate(full_report().updated([bad]))
    assert not gate.passed
    assert detail in gate.detail


def test_a_suite_that_nobody_mentions_did_not_run() -> None:
    gate = gates.tests_gate(Report(full_report().suites[:-1]))
    assert not gate.passed
    assert "End-to-end tests in a browser: not run" in gate.detail


def test_essential_requirements_need_at_least_one_proof() -> None:
    assert gates.criteria_gate(REQUIREMENTS, results()).passed
    # The first requirement has another criterion that is verified.
    assert gates.criteria_gate(REQUIREMENTS, results(AC_1_1=Verdict.UNVERIFIED)).passed
    gate = gates.criteria_gate(REQUIREMENTS, results(AC_2_1=Verdict.UNVERIFIED))
    assert not gate.passed
    assert "essential requirements without any proof: FR-2" in gate.detail


def test_a_criterion_that_fails_is_enough_to_stop() -> None:
    gate = gates.criteria_gate(REQUIREMENTS, results(AC_1_1=Verdict.FAILED))
    assert not gate.passed
    assert "failed: AC-1.1" in gate.detail


def test_only_facts_stop_a_release() -> None:
    opinion, warning = finding("model", "critical"), finding("tool:ruff", "medium")
    assert gates.audit_gate([opinion, warning], CHECKS).passed
    gate = gates.audit_gate([finding("tool:secrets", "critical")], CHECKS)
    assert not gate.passed
    assert "A password in the code" in gate.detail


def test_a_check_that_did_not_run_is_not_a_pass() -> None:
    gate = gates.audit_gate([], [{**CHECKS[0], "status": "not_run"}])
    assert not gate.passed
    assert gate.detail == "Checks that did not run: Secrets in the code"


def test_the_documents_exist_and_their_links_work(tmp_path: Path) -> None:
    files = ProjectFiles(tmp_path)
    for path in gates.REQUIRED_DOCUMENTS:
        files.write(path, "# Title\n", author=PLATFORM)
    assert gates.documents_gate(files).passed
    files.write("README.md", "[Guide](docs/USER_GUIDE.md) [Lost](docs/LOST.md)", author=PLATFORM)
    files.restore("docs/TECHNICAL.md", None)
    gate = gates.documents_gate(files)
    assert not gate.passed
    assert "missing: docs/TECHNICAL.md" in gate.detail
    assert "broken links: README.md -> docs/LOST.md" in gate.detail


def test_a_test_that_was_changed_stops_the_release(tmp_path: Path) -> None:
    files = ProjectFiles(tmp_path)
    files.write("backend/tests/test_api.py", "assert 1 == 1\n", author=PLATFORM)
    files.lock(["backend/tests/test_api.py"])
    assert gates.integrity_gate(files, locked=1).passed
    assert not gates.integrity_gate(files, locked=0).passed
    (tmp_path / "backend/tests/test_api.py").write_text("assert True\n")
    gate = gates.integrity_gate(files, locked=1)
    assert not gate.passed
    assert "backend/tests/test_api.py" in gate.detail
