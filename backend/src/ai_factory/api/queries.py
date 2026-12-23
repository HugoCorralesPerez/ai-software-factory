"""Questions the interface asks to the database. Each function answers one screen or panel."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from itertools import zip_longest
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from ai_factory.agents.profiles import AgentRole
from ai_factory.api import schemas
from ai_factory.domain.errors import NotFoundError
from ai_factory.domain.states import TERMINAL_STATES, RunActivity, RunState, TaskStatus
from ai_factory.orchestrator.service import RunService
from ai_factory.persistence.models import (
    Application,
    Approval,
    Artifact,
    Base,
    Event,
    FileChange,
    Finding,
    FixAttempt,
    ModelCall,
    Project,
    Run,
    SandboxExecution,
    Task,
    TaskDependency,
    TestCase,
    TestRun,
)
from ai_factory.preferences import RunOptions

_ACTIVE = (RunActivity.QUEUED.value, RunActivity.RUNNING.value, RunActivity.WAITING_APPROVAL.value)


def get[T: Base](session: Session, model: type[T], identifier: str) -> T:
    row = session.get(model, identifier)
    if row is None:
        raise NotFoundError(f"{model.__name__} {identifier} does not exist")
    return row


# Runs ---------------------------------------------------------------------------------------------


def run_summaries(
    session: Session, service: RunService, *conditions: ColumnElement[bool], limit: int = 50
) -> list[schemas.RunSummary]:
    """Runs, newest first, with the figures shown next to each one."""
    query = select(Run, Project.name).join(Project, Project.id == Run.project_id)
    rows = session.execute(query.where(*conditions).order_by(Run.id.desc()).limit(limit)).all()
    return _summarise(session, service, [(run, name) for run, name in rows])


def run_summary(session: Session, service: RunService, run_id: str) -> schemas.RunSummary:
    found = run_summaries(session, service, Run.id == run_id)
    if not found:
        raise NotFoundError(f"Run {run_id} does not exist")
    return found[0]


def _summarise(
    session: Session, service: RunService, rows: Sequence[tuple[Run, str]]
) -> list[schemas.RunSummary]:
    ids = [run.id for run, _ in rows]
    delivered = select(Application.run_id, Application.id).where(Application.run_id.in_(ids))
    applications = {row.run_id: row.id for row in session.execute(delivered)}
    counts = _counts(session, ids)
    summaries = []
    for run, project_name in rows:
        summary = schemas.RunSummary.model_validate(run)
        summary.project_name = project_name
        summary.active_seconds = _worked(service, run)
        summary.application_id = applications.get(run.id)
        summary.counts = counts[run.id]
        summaries.append(summary)
    return summaries


def _counts(session: Session, ids: list[str]) -> defaultdict[str, schemas.RunCounts]:
    counts: defaultdict[str, schemas.RunCounts] = defaultdict(schemas.RunCounts)
    by_status = (
        select(Task.run_id, Task.status, func.count())
        .where(Task.run_id.in_(ids))
        .group_by(Task.run_id, Task.status)
    )
    for run_id, status, number in session.execute(by_status):
        counts[run_id] = counts[run_id].model_copy(
            update={"tasks": {**counts[run_id].tasks, TaskStatus(status): number}}
        )
    latest = select(func.max(TestRun.id)).where(TestRun.run_id.in_(ids)).group_by(TestRun.run_id)
    for test_run in session.scalars(select(TestRun).where(TestRun.id.in_(latest))):
        counts[test_run.run_id].tests_passed = test_run.passed
        counts[test_run.run_id].tests_failed = test_run.failed
    open_findings = (
        select(Finding.run_id, func.count())
        .where(Finding.run_id.in_(ids), Finding.status == "open")
        .group_by(Finding.run_id)
    )
    for run_id, number in session.execute(open_findings):
        counts[run_id].open_findings = number
    files = (
        select(FileChange.run_id, func.count(FileChange.path.distinct()))
        .where(FileChange.run_id.in_(ids))
        .group_by(FileChange.run_id)
    )
    for run_id, number in session.execute(files):
        counts[run_id].files = number
    return counts


def run_detail(session: Session, service: RunService, run_id: str) -> schemas.RunDetail:
    summary = run_summary(session, service, run_id)
    run = get(session, Run, run_id)
    project = get(session, Project, run.project_id)
    pending = session.scalar(
        select(Approval.subject)
        .where(Approval.run_id == run_id, Approval.status == "pending")
        .order_by(Approval.id.desc())
        .limit(1)
    )
    waiting = run.activity == RunActivity.WAITING_APPROVAL.value
    return schemas.RunDetail(
        **summary.model_dump(),
        specification=project.specification,
        technologies=project.technologies,
        constraints=project.constraints,
        acceptance_criteria=project.acceptance_criteria,
        options=RunOptions.model_validate(run.options),
        grants=run.grants,
        usage=_usage(session, run_id),
        phases=_phases(session, run),
        pending_approval=pending if waiting else None,
        progress=_progress(service, run_id),
    )


def run_live(session: Session, service: RunService, run_id: str) -> schemas.RunLive:
    run = get(session, Run, run_id)
    return schemas.RunLive(
        id=run.id,
        state=RunState(run.state),
        activity=RunActivity(run.activity),
        iteration=run.iteration,
        active_seconds=_worked(service, run),
        progress=_progress(service, run_id),
    )


def _worked(service: RunService, run: Run) -> float:
    """Time of work until this moment. The record of a run that is working is a bit behind."""
    return service.active_seconds(run.id) or run.active_seconds


def _progress(service: RunService, run_id: str) -> schemas.ProgressOut | None:
    progress = service.progress(run_id)
    return schemas.ProgressOut.model_validate(progress) if progress else None


def _usage(session: Session, run_id: str) -> schemas.Usage:
    calls = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(ModelCall.prompt_tokens), 0),
            func.coalesce(func.sum(ModelCall.completion_tokens), 0),
            func.coalesce(func.sum(ModelCall.duration_ms), 0),
        ).where(ModelCall.run_id == run_id)
    ).one()
    executions = session.execute(
        select(func.count(), func.coalesce(func.sum(SandboxExecution.duration_ms), 0)).where(
            SandboxExecution.run_id == run_id
        )
    ).one()
    return schemas.Usage(
        model_calls=calls[0],
        prompt_tokens=calls[1],
        completion_tokens=calls[2],
        model_seconds=calls[3] / 1000,
        sandbox_executions=executions[0],
        sandbox_seconds=executions[1] / 1000,
    )


def _phases(session: Session, run: Run) -> list[schemas.PhaseOut]:
    """When the run entered and left each phase, according to its own log."""
    changes = session.scalars(
        select(Event).where(Event.run_id == run.id, Event.kind == "phase").order_by(Event.seq)
    ).all()
    entered = [(RunState.CREATED, run.created_at, 0.0)]
    entered += [(RunState(c.data["to"]), c.at, c.data["worked"]) for c in changes]
    return [
        schemas.PhaseOut(
            state=state,
            started_at=at,
            finished_at=following[1] if following else None,
            worked_from=worked,
            worked_to=following[2] if following else None,
        )
        for (state, at, worked), following in zip_longest(entered, entered[1:])
        if state not in TERMINAL_STATES
    ]


def tasks(session: Session, run_id: str) -> list[schemas.TaskOut]:
    rows = session.scalars(select(Task).where(Task.run_id == run_id).order_by(Task.position)).all()
    keys = {task.id: task.key for task in rows}
    needs: defaultdict[str, list[str]] = defaultdict(list)
    for link in session.scalars(
        select(TaskDependency).where(TaskDependency.task_id.in_(list(keys)))
    ):
        needs[link.task_id].append(keys[link.depends_on_id])
    found = []
    for row in rows:
        task = schemas.TaskOut.model_validate(row)
        task.depends_on = sorted(needs[row.id])
        found.append(task)
    return found


def events(
    session: Session,
    *,
    after: int = 0,
    run_id: str | None = None,
    kinds: Iterable[str] = (),
    limit: int = 500,
) -> list[Event]:
    """The log in order, from a position on."""
    query = select(Event).where(Event.seq > after)
    if run_id is not None:
        query = query.where(Event.run_id == run_id)
    if wanted := list(kinds):
        query = query.where(Event.kind.in_(wanted))
    return list(session.scalars(query.order_by(Event.seq).limit(limit)))


def latest_events(session: Session, *, limit: int) -> list[Event]:
    return list(session.scalars(select(Event).order_by(Event.seq.desc()).limit(limit)))


# Agents -------------------------------------------------------------------------------------------


def agent_stats(session: Session) -> defaultdict[str, schemas.AgentStats]:
    stats: defaultdict[str, schemas.AgentStats] = defaultdict(schemas.AgentStats)
    done = (
        select(Task.agent, Task.status, func.count())
        .where(Task.status.in_([TaskStatus.COMPLETED.value, TaskStatus.FAILED.value]))
        .group_by(Task.agent, Task.status)
    )
    for agent, status, number in session.execute(done):
        if status == TaskStatus.COMPLETED.value:
            stats[agent].tasks_completed = number
        else:
            stats[agent].tasks_failed = number
    written = select(Artifact.agent, func.count()).group_by(Artifact.agent)
    for agent, number in session.execute(written):
        stats[agent].documents = number
    calls = select(
        ModelCall.agent,
        func.count(),
        func.sum(ModelCall.prompt_tokens + ModelCall.completion_tokens),
        func.sum(ModelCall.duration_ms),
        func.count().filter(ModelCall.status == "rejected"),
    ).group_by(ModelCall.agent)
    for agent, number, tokens, duration, rejected in session.execute(calls):
        found = stats[agent]
        found.model_calls, found.tokens = number, tokens or 0
        found.model_seconds, found.rejected_answers = (duration or 0) / 1000, rejected
    return stats


def agent_tasks(session: Session, *conditions: ColumnElement[bool], limit: int) -> list[Any]:
    """Tasks with their run and project, the most recent first."""
    query = (
        select(Task, Project.name)
        .join(Run, Run.id == Task.run_id)
        .join(Project, Project.id == Run.project_id)
        .where(*conditions)
        .order_by(Task.started_at.desc())
        .limit(limit)
    )
    return [
        (
            task.agent,
            schemas.AgentTask(
                run_id=task.run_id,
                project_name=name,
                key=task.key,
                title=task.title,
                status=TaskStatus(task.status),
                summary=task.summary,
                error=task.error,
                started_at=task.started_at,
                finished_at=task.finished_at,
            ),
        )
        for task, name in session.execute(query)
    ]


# Overviews ----------------------------------------------------------------------------------------


def dashboard(session: Session, service: RunService) -> schemas.DashboardOut:
    active = run_summaries(session, service, Run.activity.in_(_ACTIVE))
    writing = {p.agent for run in active if (p := service.progress(run.id))}
    busy = session.scalars(
        select(Task.agent).where(Task.status == TaskStatus.RUNNING.value).distinct()
    )
    return schemas.DashboardOut(
        totals=_totals(session, active),
        active=active,
        recent=run_summaries(session, service, Run.activity.not_in(_ACTIVE), limit=6),
        events=[schemas.EventOut.model_validate(e) for e in latest_events(session, limit=30)],
        # The platform prepares files and runs tools by itself. It is not one of the agents.
        working_agents=sorted({AgentRole(name) for name in {*writing, *busy} if name in AgentRole}),
    )


def _totals(session: Session, active: list[schemas.RunSummary]) -> schemas.Totals:
    states = Counter(dict(_grouped(session, Run.state)))
    applications = Counter(dict(_grouped(session, Application.status)))
    outcomes = Counter(dict(_grouped(session, FixAttempt.outcome)))
    executed, failed = session.execute(
        select(
            func.coalesce(func.sum(TestRun.passed + TestRun.failed), 0),
            func.coalesce(func.sum(TestRun.failed), 0),
        )
    ).one()
    calls, tokens = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(ModelCall.prompt_tokens + ModelCall.completion_tokens), 0),
        )
    ).one()
    return schemas.Totals(
        projects=session.scalar(select(func.count()).select_from(Project)) or 0,
        runs=states.total(),
        active_runs=len(active),
        completed_runs=states[RunState.COMPLETED.value],
        failed_runs=states[RunState.FAILED.value],
        verified_applications=applications["verified"],
        partial_applications=applications["partial"],
        tests_executed=executed,
        tests_failed=failed,
        corrections=outcomes.total(),
        corrections_fixed=outcomes["fixed"],
        model_calls=calls,
        tokens=tokens,
        active_seconds=(
            session.scalar(
                select(func.coalesce(func.sum(Run.active_seconds), 0)).where(
                    Run.activity.not_in(_ACTIVE)
                )
            )
            or 0
        )
        + sum(run.active_seconds for run in active),
    )


def _grouped(session: Session, column: Any) -> list[tuple[str, int]]:
    rows = session.execute(select(column, func.count()).group_by(column))
    return [(str(value), number) for value, number in rows]


def overview_of_tests(session: Session, *, limit: int = 40) -> schemas.TestingOut:
    query = (
        select(TestRun, Project.name, Run.number)
        .join(Run, Run.id == TestRun.run_id)
        .join(Project, Project.id == Run.project_id)
        .order_by(TestRun.id.desc())
    )
    rows = session.execute(query).all()
    suites: dict[str, schemas.SuiteTotals] = {}
    for test_run, _, _ in rows:
        for suite in test_run.suites:
            total = suites.setdefault(
                suite["name"],
                schemas.SuiteTotals(
                    name=suite["name"], title=suite["title"], passed=0, failed=0, skipped=0
                ),
            )
            total.passed += suite["passed"]
            total.failed += suite["failed"]
            total.skipped += suite["skipped"]
    recent = [
        schemas.TestRunContext(
            **schemas.TestRunOut.model_validate(test_run).model_dump(),
            project_name=name,
            run_number=number,
        )
        for test_run, name, number in rows[:limit]
    ]
    passed = sum(test_run.passed for test_run, _, _ in rows)
    failed = sum(test_run.failed for test_run, _, _ in rows)
    return schemas.TestingOut(
        executed=passed + failed,
        passed=passed,
        failed=failed,
        skipped=sum(test_run.skipped for test_run, _, _ in rows),
        suites=list(suites.values()),
        test_runs=recent,
    )


def detail_of_tests(session: Session, test_run_id: str) -> schemas.TestRunDetail:
    row = get(session, TestRun, test_run_id)
    cases = session.scalars(
        select(TestCase).where(TestCase.test_run_id == test_run_id).order_by(TestCase.id)
    )
    return schemas.TestRunDetail(
        **schemas.TestRunOut.model_validate(row).model_dump(),
        cases=[schemas.TestCaseOut.model_validate(case) for case in cases],
    )
