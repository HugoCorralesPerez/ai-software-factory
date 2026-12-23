"""Testing, correction and audit: the part of a run that is not allowed to be optimistic."""

from collections import Counter

from ai_factory.agents import qa_engineer
from ai_factory.agents.code_reviewer import review_code
from ai_factory.agents.developers import Repair, author_of, repair_file
from ai_factory.agents.opinions import find_line
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.security_auditor import audit_security
from ai_factory.documents import evidence
from ai_factory.documents.markdown import plural
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.plan import PlannedTask, TaskKind
from ai_factory.domain.states import RunState, TaskStatus
from ai_factory.orchestrator.context import RunContext, Step
from ai_factory.orchestrator.project import Project
from ai_factory.orchestrator.repair import can_repair, repair_round, still_passes
from ai_factory.persistence.models import Finding, FixAttempt, TestCase, TestRun
from ai_factory.quality.acceptance import Verdict, verify_criteria
from ai_factory.quality.audit import OPINION, Audit, as_data, is_blocking
from ai_factory.quality.failures import analyse
from ai_factory.quality.pipeline import run_everything
from ai_factory.quality.rehearsal import needs_scenario
from ai_factory.quality.results import (
    SUITE_TITLES,
    Case,
    CaseStatus,
    Report,
    SuiteName,
    SuiteStatus,
)
from ai_factory.quality.scenario_code import acceptance_path
from ai_factory.quality.scenarios import AcceptanceDraft
from ai_factory.workspace.files import digest

# Testing ------------------------------------------------------------------------------------------


def test(ctx: RunContext) -> Step:
    prepare_acceptance(ctx)
    report = run_every_suite(ctx, trigger="regression" if ctx.journal.run().iteration else "first")
    if report.ok:
        return Step(RunState.AUDITING, f"All {len(report.cases)} checks and tests pass")
    return correction(ctx, report) or Step(
        RunState.AUDITING, f"{_describe(report)}, and no correction is left to try"
    )


def correction(ctx: RunContext, report: Report) -> Step | None:
    """The next step, if something fails and there is still something to try.

    Later phases ask too: after a pause, a newer platform may see what the previous one did not.
    """
    if report.ok or not _may_correct(ctx):
        return None
    allowed = ctx.options.limits.attempts_per_failure
    if not can_repair(ctx.bench, ctx.project, report, attempts_allowed=allowed):
        return None
    return Step(RunState.FIXING, f"{_describe(report)}. Looking for the cause")


def _describe(report: Report) -> str:
    failed = len(report.failures)
    parts = [f"{plural(failed, 'test')} {'fails' if failed == 1 else 'fail'}"] if failed else []
    parts += [f"{SUITE_TITLES[s.name]}: {s.reason}" for s in report.unfinished]
    return "; ".join(parts)


def _may_correct(ctx: RunContext) -> bool:
    return ctx.journal.run().iteration < ctx.options.limits.fix_iterations


def prepare_acceptance(ctx: RunContext) -> None:
    """Decide how to prove each criterion, only the first time, and write those tests.

    The tests come out of the scenarios, so they are the same every time, unless the platform is a
    newer version that writes them better.
    """
    project, journal = ctx.project, ctx.journal
    task_id = project.task_id("QA-1")
    written = all(
        ctx.bench.files.exists(acceptance_path(requirement))
        for requirement, draft in project.acceptance.drafts.items()
        if draft.scenarios
    )
    outdated = {} if written else _outdated_proofs(ctx)
    missing = [r for r in project.requirements.functional if r.id not in project.acceptance.drafts]
    settled = written and not missing
    if task_id and not settled:
        journal.set_task_status(task_id, TaskStatus.RUNNING)
    for requirement in missing:
        ctx.stop.check()
        project.acceptance.drafts[requirement.id] = qa_engineer.write_scenarios(
            ctx.bench,
            project.blueprint,
            project.requirements,
            requirement,
            known=outdated.get(requirement.id),
            task_id=task_id,
        )
        _save_acceptance(ctx, unfinished=requirement is not missing[-1])
    changes = qa_engineer.write_tests(
        ctx.bench, project.blueprint, project.requirements, project.acceptance
    )
    journal.file_changes(
        changes, origin="agent", reason="Acceptance tests of the requirements", task_id=task_id
    )
    if task_id and not settled:
        journal.set_task_status(task_id, TaskStatus.COMPLETED, summary=_acceptance_summary(project))


def _outdated_proofs(ctx: RunContext) -> dict[str, AcceptanceDraft]:
    """After a pause the platform may be a newer version, with better rules than yesterday.

    What was given up is tried again too. Nothing changes once the tests are written. The drafts
    leave the plan and are returned, because some of their proofs may still be good.
    """
    project = ctx.project
    outdated: dict[str, AcceptanceDraft] = {}
    for requirement, draft in list(project.acceptance.drafts.items()):
        criteria = project.requirements.criteria_for(requirement)
        issues = qa_engineer.review_proofs(project.blueprint, draft, criteria)
        issues += [
            f"{item.criterion} had no valid test."
            for criterion in criteria
            for item in draft.manual
            if item.criterion == criterion.id
            and (item.reason == qa_engineer.NO_VALID_TEST or needs_scenario(criterion))
        ]
        if issues:
            outdated[requirement] = project.acceptance.drafts.pop(requirement)
            ctx.journal.event(
                "tests",
                f"The proofs of {requirement} are written again: {issues[0]}",
                level="warning",
                agent=AgentRole.QA_ENGINEER,
                task_id=project.task_id("QA-1"),
            )
    return outdated


def _save_acceptance(ctx: RunContext, *, unfinished: bool = False) -> None:
    project = ctx.project
    ctx.journal.save_artifact(
        "acceptance",
        "Acceptance tests",
        agent=AgentRole.QA_ENGINEER,
        data=project.acceptance.model_dump(mode="json"),
        markdown=evidence.acceptance_document(project.acceptance, project.requirements),
        unfinished=unfinished,
    )


def _acceptance_summary(project: Project) -> str:
    drafts = project.acceptance.drafts.values()
    api = {s.criterion for draft in drafts for s in draft.scenarios}
    screen = {i.criterion for draft in drafts for i in draft.interface} - api
    total = len(project.requirements.acceptance_criteria)
    unproved = total - len(api | screen)
    text = f"{len(api)} criteria proved through the API and {len(screen)} through the interface"
    return f"{text}; {unproved} of {total} without an automatic proof"


def run_after_a_pause(ctx: RunContext) -> Report:
    """The results of before are not trusted: the platform and the tests may be newer."""
    prepare_acceptance(ctx)
    return run_every_suite(ctx, trigger="resumed")


def run_every_suite(ctx: RunContext, *, trigger: str) -> Report:
    """All the tests, with their results recorded and the tasks they cover settled."""
    project, journal = ctx.project, ctx.journal
    task_id = project.task_id("QA-2")
    tools = ctx.bench.tools.for_task(task_id)
    if task_id:
        journal.set_task_status(task_id, TaskStatus.RUNNING)
    report = run_everything(tools, ctx.bench.files, project.blueprint)
    report = report.with_criteria(project.acceptance.evidence(project.blueprint))
    ctx.report = report
    _record(ctx, report, trigger)
    _judge_tasks(ctx, report)
    if task_id:
        status = TaskStatus.COMPLETED if report.ok else TaskStatus.FAILED
        summary = f"{len(report.cases) - len(report.failures)} of {len(report.cases)} passed"
        error = None if report.ok else _describe(report)
        journal.set_task_status(task_id, status, summary=summary, error=error)
    return report


def _record(ctx: RunContext, report: Report, trigger: str) -> None:
    project = ctx.project
    counts = Counter(case.status for case in report.cases)
    backend, frontend = report.suite(SuiteName.BACKEND), report.suite(SuiteName.FRONTEND)
    ctx.journal.test_run(
        TestRun(
            iteration=ctx.journal.run().iteration,
            trigger=trigger,
            passed=counts[CaseStatus.PASSED],
            failed=counts[CaseStatus.FAILED],
            skipped=counts[CaseStatus.SKIPPED],
            backend_coverage=backend.coverage if backend else None,
            frontend_coverage=frontend.coverage if frontend else None,
            suites=[evidence.suite_data(suite) for suite in report.suites],
        ),
        [
            TestCase(
                suite=case.suite.value,
                name=case.name,
                file=case.file,
                status=case.status.value,
                duration_ms=case.duration_ms,
                message=case.message,
                details=case.details,
                criteria=list(case.criteria),
            )
            for case in report.cases
        ],
    )
    criteria = verify_criteria(project.requirements, project.acceptance, report)
    ctx.journal.save_artifact(
        "test_report",
        "Test report",
        agent=AgentRole.QA_ENGINEER,
        data={"criteria": [item.model_dump(mode="json") for item in criteria]},
        markdown=evidence.test_report(
            report, criteria, project.acceptance, ctx.journal.fix_attempts()
        ),
    )
    verified = sum(item.verdict is Verdict.VERIFIED for item in criteria)
    ctx.journal.event(
        "criteria",
        f"{verified} of {len(criteria)} acceptance criteria are proved by a test",
        agent=AgentRole.QA_ENGINEER,
    )


def _judge_tasks(ctx: RunContext, report: Report) -> None:
    """Settle the development tasks with facts: which of their tests ran, and how they ended."""
    project = ctx.project
    guilty: dict[str, Case] = {}
    for failure in analyse(project.blueprint, ctx.bench.files, report.failures):
        owner = project.plan.owner_of(failure.suspects[0]) if failure.suspects else None
        if owner is not None:
            guilty.setdefault(owner.key, failure.case)
    status = {task.key: task.status for task in ctx.journal.tasks()}
    for task in project.plan.tasks:
        task_id = project.task_id(task.key)
        if not task.kind.is_development or task_id is None:
            continue
        own = [case for case in report.cases if _covers(case, task)]
        broken = guilty.get(task.key) or next(
            (case for case in own if case.status is CaseStatus.FAILED), None
        )
        if broken is not None:
            error = f"{broken.name}: {broken.message.partition(chr(10))[0]}"
            ctx.journal.set_task_status(task_id, TaskStatus.FAILED, error=error)
            continue
        passed = sum(case.status is CaseStatus.PASSED for case in own)
        if passed and status[task.key] != TaskStatus.COMPLETED.value:
            summary = f"Confirmed by {plural(passed, 'test')}"
            ctx.journal.set_task_status(task_id, TaskStatus.COMPLETED, summary=summary)


def _covers(case: Case, task: PlannedTask) -> bool:
    """Whether a test exists to check this task."""
    if case.file in task.files:
        return case.suite is SuiteName.E2E
    if task.kind is TaskKind.MODELS:
        resources = {path.rpartition("/")[2] for path in task.files}
        return any(case.file == f"backend/tests/api/test_{name}" for name in resources)
    if task.kind is TaskKind.RESOURCE:
        return case.file in {
            f"backend/tests/api/test_{task.subject}.py",
            f"backend/tests/unit/test_{task.subject}_schemas.py",
        }
    if task.kind is TaskKind.REPORT:
        in_reports = case.file == "backend/tests/api/test_reports.py"
        return in_reports and case.name.startswith(f"test_{task.subject}_")
    pages = [path.removesuffix(".tsx") for path in task.files if "/pages/" in path]
    return any(case.file == f"{page}.test.tsx" for page in pages)


# Correction ---------------------------------------------------------------------------------------


def fix(ctx: RunContext) -> Step:
    """Rounds of corrections until one changes something or there is nothing left to try."""
    limits = ctx.options.limits
    report = ctx.report or run_after_a_pause(ctx)
    changed, revisions = False, len(ctx.project.acceptance.revisions)
    while not changed and _may_correct(ctx):
        ctx.stop.check()
        iteration = ctx.journal.next_iteration()
        if can_repair(ctx.bench, ctx.project, report, attempts_allowed=limits.attempts_per_failure):
            result = repair_round(
                ctx.bench,
                ctx.project,
                report,
                iteration=iteration,
                attempts_allowed=limits.attempts_per_failure,
            )
            report, changed = result.report, result.changed
        elif _repairable_findings(ctx):
            changed = _repair_findings(ctx, report, iteration)
        else:
            break
    if len(ctx.project.acceptance.revisions) > revisions:
        _save_acceptance(ctx)
    message = "Running every test again" if changed else "No correction helped"
    return Step(RunState.TESTING, message)


def _is_outdated(ctx: RunContext, finding: Finding) -> bool:
    """Whether a correction removed the line that a remark of the model was about."""
    files, quote = ctx.bench.files, finding.evidence or ""
    if finding.source != OPINION:
        return False
    return not files.exists(finding.path) or find_line(files.read(finding.path), quote) is None


def _repairable_findings(ctx: RunContext) -> list[Finding]:
    """Serious facts found by the audit in files that an agent can still correct."""
    attempts = Counter(attempt.signature for attempt in ctx.journal.fix_attempts())
    allowed = ctx.options.limits.attempts_per_failure
    return [
        finding
        for finding in ctx.journal.open_findings()
        if is_blocking(finding)
        and ctx.project.plan.owner_of(finding.path) is not None
        and attempts[_finding_signature(finding)] < allowed
    ]


def _finding_signature(finding: Finding) -> str:
    return digest(f"{finding.source}|{finding.title}|{finding.path}")


def _repair_findings(ctx: RunContext, report: Report, iteration: int) -> bool:
    changed = False
    for finding in _repairable_findings(ctx):
        ctx.stop.check()
        changed = _repair_finding(ctx, report, finding, iteration) or changed
    return changed


def _repair_finding(ctx: RunContext, report: Report, finding: Finding, iteration: int) -> bool:
    bench, project, path = ctx.bench, ctx.project, finding.path
    unit = project.unit(path)
    where = f", line {finding.line}" if finding.line else ""
    problem = f"{finding.title} ({path}{where})\n{finding.description}\n{finding.evidence}".strip()
    original = bench.files.read(path)
    try:
        repair = Repair(failures=problem, diagnosis=finding.recommendation)
        change = repair_file(bench, project.order(unit), repair)
    except AgentOutputError as error:
        bench.files.restore(path, original)
        change, outcome, result = None, "rejected", str(error)
    else:
        outcome, result = "unchanged", "The file came back identical"
    if change is not None:
        if still_passes(bench, project, report, path):
            outcome, result = "fixed", "Kept: the tests still pass. The next audit will confirm it"
            bench.journal.file_change(
                change,
                origin="agent",
                reason=f"Correction {iteration}: {finding.title}",
                task_id=project.owner_id(path),
            )
        else:
            bench.files.restore(path, original)
            change, outcome, result = None, "reverted", "Undone: it broke tests that passed"
    bench.journal.fix_attempt(
        FixAttempt(
            task_id=project.owner_id(path),
            iteration=iteration,
            signature=_finding_signature(finding),
            agent=author_of(unit),
            path=path,
            failure=problem,
            diagnosis=finding.recommendation,
            outcome=outcome,
            result=result,
        )
    )
    return change is not None


# Audit --------------------------------------------------------------------------------------------


def audit(ctx: RunContext) -> Step:
    """Tools look at everything every time; the model reads the code once."""
    project, journal = ctx.project, ctx.journal
    report = ctx.report or run_after_a_pause(ctx)
    if step := correction(ctx, report):
        return step
    first = journal.artifact("audit") is None
    keep = () if first else (OPINION,)
    build = report.suite(SuiteName.BUILD)
    built = build is not None and build.status is SuiteStatus.PASSED

    def review(task_id: str | None) -> Audit:
        return review_code(
            ctx.bench,
            project.blueprint,
            project.requirements,
            project.plan,
            read=first,
            task_id=task_id,
        )

    def secure(task_id: str | None) -> Audit:
        return audit_security(
            ctx.bench,
            project.blueprint,
            project.requirements,
            built=built,
            read=first,
            task_id=task_id,
        )

    checks = []
    for key, role, work in (
        ("REV-1", AgentRole.CODE_REVIEWER, review),
        ("SEC-1", AgentRole.SECURITY_AUDITOR, secure),
    ):
        ctx.stop.check()
        task_id = project.task_id(key)
        if task_id:
            journal.set_task_status(task_id, TaskStatus.RUNNING)
        result = work(task_id)
        journal.replace_findings(role, result.findings, keep=keep)
        checks += result.checks
        if task_id:
            summary = f"{len(result.checks)} checks, {plural(len(result.findings), 'finding')}"
            journal.set_task_status(task_id, TaskStatus.COMPLETED, summary=summary)
    journal.close_findings(lambda finding: _is_outdated(ctx, finding))
    findings = journal.open_findings()
    earlier = journal.artifact("audit")
    data = as_data(Audit(checks))
    if earlier is not None:
        # Readings by the model are not repeated: their result still stands.
        names = {check["name"] for check in data["checks"]}
        data["checks"] += [c for c in earlier.data["checks"] if c["name"] not in names]
    journal.save_artifact(
        "audit",
        "Audit report",
        agent=AgentRole.SECURITY_AUDITOR,
        data=data,
        markdown=evidence.audit_report(data["checks"], findings),
    )
    serious = [finding for finding in findings if is_blocking(finding)]
    if serious and _may_correct(ctx) and _repairable_findings(ctx):
        return Step(RunState.FIXING, f"{plural(len(serious), 'serious finding')} to correct")
    found = f"{plural(len(findings), 'open finding')}, {len(serious)} of them serious"
    return Step(RunState.DOCUMENTING, f"Audit finished: {found}")
