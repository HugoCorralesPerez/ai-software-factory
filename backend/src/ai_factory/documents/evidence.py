"""What was executed and what it proved: tests, corrections, audits, delivery and log."""

import datetime as dt
from collections.abc import Sequence
from typing import Any

from ai_factory.agents.profiles import display_name
from ai_factory.documents.markdown import bullets, document, plural, section, table
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.persistence.models import Event, Finding, FixAttempt, Run
from ai_factory.quality.acceptance import AcceptancePlan, CriterionResult, Verdict
from ai_factory.quality.audit import OPINION
from ai_factory.quality.results import SUITE_TITLES, CaseStatus, Report, SuiteResult

_VERDICTS = {
    Verdict.VERIFIED: "verified",
    Verdict.FAILED: "**failed**",
    Verdict.UNVERIFIED: "not verified",
}
_SEVERITIES = ("critical", "high", "medium", "low")


def test_report(
    report: Report,
    criteria: Sequence[CriterionResult],
    plan: AcceptancePlan,
    attempts: Sequence[FixAttempt],
) -> str:
    suites = table(
        ["Suite", "Result", "Passed", "Failed", "Skipped", "Lines covered", "Time"],
        [
            (
                SUITE_TITLES[suite.name],
                suite.status.value.replace("_", " ")
                + (f": {suite.reason}" if suite.reason else ""),
                suite.count(CaseStatus.PASSED),
                suite.count(CaseStatus.FAILED),
                suite.count(CaseStatus.SKIPPED),
                f"{suite.coverage:.1f} %" if suite.coverage is not None else "not measured",
                f"{suite.duration_ms / 1000:.1f} s",
            )
            for suite in report.suites
        ],
    )
    failures = "\n\n".join(
        f"### {case.name}\n\n`{case.file}`\n\n```text\n{case.message.strip()}\n```"
        for case in report.failures
    )
    return document(
        "Test report",
        "Every figure comes from the last complete execution of the test suites.",
        section("Suites", suites),
        section("Acceptance criteria", criteria_table(criteria)),
        section("Tests that fail", failures),
        section("Tests that were corrected", _revisions(plan)),
        section("Corrections of the code", fixes_table(attempts)),
    )


def suite_data(suite: SuiteResult) -> dict[str, Any]:
    """Summary of a suite for the database and the interface."""
    return {
        "name": suite.name.value,
        "title": SUITE_TITLES[suite.name],
        "status": suite.status.value,
        "reason": suite.reason,
        "passed": suite.count(CaseStatus.PASSED),
        "failed": suite.count(CaseStatus.FAILED),
        "skipped": suite.count(CaseStatus.SKIPPED),
        "coverage": suite.coverage,
        "duration_ms": suite.duration_ms,
    }


def acceptance_document(plan: AcceptancePlan, requirements: RequirementsSpec) -> str:
    """How each criterion will be proved, decided before anything was tested."""
    rows = []
    for criterion in requirements.acceptance_criteria:
        draft = plan.drafts.get(criterion.requirement_id)
        proofs = []
        if draft is not None:
            proofs += [f"API: {s.title}" for s in draft.scenarios if s.criterion == criterion.id]
            proofs += [
                f"Interface: {test}"
                for item in draft.interface
                if item.criterion == criterion.id
                for test in item.tests
            ]
            proofs += [
                f"Not automatic: {item.reason}"
                for item in draft.manual
                if item.criterion == criterion.id
            ]
        rows.append((criterion.id, criterion.sentence, "; ".join(proofs) or "Pending"))
    return document(
        "Acceptance tests",
        "API proofs run against the real backend and its database. Interface proofs run with "
        "simulated answers and again in a browser with the real server.",
        table(["Id", "Criterion", "How it is proved"], rows),
    )


def criteria_table(criteria: Sequence[CriterionResult]) -> str:
    return table(
        ["Id", "Criterion", "Result", "Evidence"],
        [
            (
                item.criterion,
                item.sentence,
                _VERDICTS[item.verdict],
                item.reason or ", ".join(f"`{t.rpartition('::')[2]}`" for t in item.tests),
            )
            for item in criteria
        ],
    )


def _revisions(plan: AcceptancePlan) -> str:
    if not plan.revisions:
        return ""
    return (
        "The code never decides what a test expects. These values were wrong in the test, "
        "according to a second calculation made without seeing the first one:\n\n"
        + table(
            ["Test", "Value", "Before", "After"],
            [
                (f"`{r.test.rpartition('::')[2]}`", f"`{r.path}`", r.before, r.after)
                for r in plan.revisions
            ],
        )
    )


def fixes_table(attempts: Sequence[FixAttempt]) -> str:
    if not attempts:
        return ""
    return table(
        ["Round", "File", "Developer", "Problem", "Result"],
        [
            (
                attempt.iteration,
                f"`{attempt.path}`",
                display_name(attempt.agent),
                attempt.failure.partition("\n")[0],
                attempt.result,
            )
            for attempt in attempts
        ],
    )


def audit_report(checks: Sequence[dict[str, str]], findings: Sequence[Finding]) -> str:
    facts = [f for f in findings if f.source != OPINION]
    opinions = [f for f in findings if f.source == OPINION]
    return document(
        "Audit report",
        (
            "Automatic checks are facts. The findings of a language model are opinions: each one "
            "quotes the code it talks about, but nobody has confirmed them, so they do not decide "
            "whether the application is released."
        ),
        section(
            "Checks",
            table(
                ["Check", "Result", "Detail"],
                [(c["name"], c["status"].replace("_", " "), c["detail"] or "-") for c in checks],
            ),
        ),
        section("Findings of the tools", _findings(facts) or "None."),
        section("Opinions of the model", _findings(opinions) or "None."),
    )


def _findings(findings: Sequence[Finding]) -> str:
    ordered = sorted(findings, key=lambda f: _SEVERITIES.index(f.severity))
    return "\n\n".join(
        f"### {f.severity.capitalize()}: {f.title}\n\n"
        + (f"`{f.path}`" + (f", line {f.line}" if f.line else "") + "\n\n" if f.path else "")
        + f.description
        + (f"\n\n```text\n{f.evidence}\n```" if f.evidence else "")
        + (f"\n\nRecommendation: {f.recommendation}" if f.recommendation else "")
        for f in ordered
    )


def execution_log(run: Run, events: Sequence[Event]) -> str:
    rows = [
        (
            _time(event.at),
            display_name(event.agent) if event.agent else "Platform",
            event.kind,
            event.message,
        )
        for event in events
    ]
    return document(
        "Execution log",
        bullets(
            [
                f"Run: `{run.id}`",
                f"Model: {run.model} ({run.provider})",
                f"Started: {_date(run.started_at)}",
                f"{plural(len(events), 'event')}, times in UTC",
            ]
        ),
        table(["Time", "Who", "Kind", "What happened"], rows),
    )


def _time(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).strftime("%H:%M:%S")


def _date(moment: dt.datetime | None) -> str:
    return moment.astimezone(dt.UTC).strftime("%Y-%m-%d %H:%M UTC") if moment else "-"
