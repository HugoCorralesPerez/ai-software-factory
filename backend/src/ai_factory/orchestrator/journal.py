"""The only writer of a run's history.

Engine and agents report *facts* here (an event, a model call, an execution, a file change), each
in its own short transaction. If the process dies, everything reported so far is on disk.
"""

import datetime as dt
import logging
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ai_factory.agents.profiles import PLATFORM
from ai_factory.domain.errors import NotFoundError
from ai_factory.domain.states import RunActivity, RunState, TaskStatus, assert_transition
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import (
    Approval,
    Artifact,
    Event,
    FileChange,
    Finding,
    FixAttempt,
    ModelCall,
    Run,
    SandboxExecution,
    Task,
    TaskDependency,
    TestCase,
    TestRun,
    utcnow,
)
from ai_factory.sandbox.base import Execution
from ai_factory.workspace.files import Change

logger = logging.getLogger(__name__)

MAX_STORED_OUTPUT = 60_000


class RunJournal:
    def __init__(self, database: Database, run_id: str) -> None:
        self._database = database
        self.run_id = run_id

    # Run --------------------------------------------------------------------------------------

    def run(self) -> Run:
        with self._database.read() as session:
            return _get_run(session, self.run_id)

    def move_to(self, target: RunState, message: str, *, error: str | None = None) -> None:
        """Change phase. Illegal transitions raise instead of being recorded."""
        with self._database.write() as session:
            run = _get_run(session, self.run_id)
            current = RunState(run.state)
            assert_transition(current, target)
            run.state = target.value
            if target.is_terminal:
                run.activity = RunActivity.FINISHED.value
                run.finished_at = utcnow()
                run.error = error
                run.resume_state = None if target is RunState.COMPLETED else current.value
            level = {RunState.FAILED: "error", RunState.COMPLETED: "success"}.get(target, "info")
            data = {"from": current.value, "to": target.value}
            session.add(_event(self.run_id, "phase", message, level=level, data=data))
        logger.info("%s: %s -> %s", self.run_id, current, target)

    def set_activity(self, activity: RunActivity, message: str | None = None) -> None:
        with self._database.write() as session:
            run = _get_run(session, self.run_id)
            run.activity = activity.value
            if activity is RunActivity.RUNNING and run.started_at is None:
                run.started_at = utcnow()
            if message:
                session.add(_event(self.run_id, "activity", message, data={"to": activity.value}))

    def add_active_time(self, seconds: float) -> None:
        with self._database.write() as session:
            session.execute(
                update(Run)
                .where(Run.id == self.run_id)
                .values(active_seconds=Run.active_seconds + seconds)
            )

    def next_iteration(self) -> int:
        with self._database.write() as session:
            run = _get_run(session, self.run_id)
            run.iteration += 1
            return run.iteration

    # Events and documents ---------------------------------------------------------------------

    def event(
        self,
        kind: str,
        message: str,
        *,
        level: str = "info",
        agent: str | None = None,
        task_id: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        with self._database.write() as session:
            session.add(
                _event(
                    self.run_id, kind, message, level=level, agent=agent, task_id=task_id, data=data
                )
            )

    def save_artifact(
        self, kind: str, title: str, *, agent: str, data: dict[str, Any], markdown: str
    ) -> int:
        """Store a new version of a document and return its number."""
        with self._database.write() as session:
            latest = session.scalar(
                select(func.max(Artifact.version)).where(
                    Artifact.run_id == self.run_id, Artifact.kind == kind
                )
            )
            version = (latest or 0) + 1
            session.add(
                Artifact(
                    run_id=self.run_id,
                    kind=kind,
                    version=version,
                    title=title,
                    agent=agent,
                    data=data,
                    markdown=markdown,
                )
            )
            message = f"{title} (version {version})" if version > 1 else title
            info = {"kind": kind, "version": version}
            session.add(_event(self.run_id, "artifact", message, agent=agent, data=info))
        return version

    def artifact(self, kind: str) -> Artifact | None:
        with self._database.read() as session:
            return session.scalar(
                select(Artifact)
                .where(Artifact.run_id == self.run_id, Artifact.kind == kind)
                .order_by(Artifact.version.desc())
                .limit(1)
            )

    # Tasks ------------------------------------------------------------------------------------

    def add_tasks(self, tasks: Sequence[Task], dependencies: Iterable[tuple[str, str]]) -> None:
        """Store tasks and ``(task key, key it depends on)`` pairs, all or nothing."""
        with self._database.write() as session:
            existing = session.scalars(select(Task).where(Task.run_id == self.run_id)).all()
            by_key = {task.key: task for task in existing}
            for task in tasks:
                task.run_id = self.run_id
                session.add(task)
                by_key[task.key] = task
            session.flush()
            for key, dependency in dependencies:
                session.add(
                    TaskDependency(task_id=by_key[key].id, depends_on_id=by_key[dependency].id)
                )

    def tasks(self, *, phase: str | None = None) -> list[Task]:
        with self._database.read() as session:
            query = select(Task).where(Task.run_id == self.run_id).order_by(Task.position)
            if phase is not None:
                query = query.where(Task.phase == phase)
            return list(session.scalars(query))

    def dependencies(self) -> dict[str, set[str]]:
        """Ids of the tasks each task waits for."""
        with self._database.read() as session:
            rows = session.execute(
                select(TaskDependency.task_id, TaskDependency.depends_on_id)
                .join(Task, Task.id == TaskDependency.task_id)
                .where(Task.run_id == self.run_id)
            )
            result: dict[str, set[str]] = {}
            for task_id, dependency in rows:
                result.setdefault(task_id, set()).add(dependency)
            return result

    def set_task_status(
        self,
        task_id: str,
        status: TaskStatus,
        *,
        summary: str | None = None,
        error: str | None = None,
        announce: bool = True,
    ) -> None:
        with self._database.write() as session:
            task = session.get(Task, task_id)
            if task is None:
                raise NotFoundError(f"Task {task_id} does not exist")
            if task.status == status.value and summary is None and error is None:
                return
            task.status = status.value
            if status is TaskStatus.RUNNING:
                task.started_at = utcnow()
                task.finished_at = None
                task.attempts += 1
                task.error = None
            elif status.is_settled:
                task.finished_at = task.finished_at or utcnow()
                task.error = error
            if summary is not None:
                task.summary = summary
            if announce:
                session.add(_task_event(self.run_id, task, status, error))

    def reset_tasks(self, statuses: set[TaskStatus], *, reason: str) -> int:
        """Send tasks back to pending, for example after an interruption."""
        with self._database.write() as session:
            tasks = session.scalars(
                select(Task).where(
                    Task.run_id == self.run_id, Task.status.in_([s.value for s in statuses])
                )
            ).all()
            for task in tasks:
                task.status = TaskStatus.PENDING.value
                task.finished_at = None
                task.error = None
            if tasks:
                keys = ", ".join(task.key for task in tasks)
                session.add(_event(self.run_id, "task", f"{keys} back to pending: {reason}"))
            return len(tasks)

    # Evidence ---------------------------------------------------------------------------------

    def model_call(self, call: ModelCall) -> None:
        call.run_id = self.run_id
        self._add(call)

    def model_usage(self) -> tuple[int, int]:
        """Calls and tokens spent so far."""
        with self._database.read() as session:
            calls, tokens = session.execute(
                select(
                    func.count(ModelCall.id),
                    func.coalesce(
                        func.sum(ModelCall.prompt_tokens + ModelCall.completion_tokens), 0
                    ),
                ).where(ModelCall.run_id == self.run_id)
            ).one()
            return calls, tokens

    def execution(
        self, purpose: str, backend: str, result: Execution, *, task_id: str | None
    ) -> None:
        self._add(
            SandboxExecution(
                run_id=self.run_id,
                task_id=task_id,
                purpose=purpose,
                command=" ".join(result.argv),
                backend=backend,
                outcome=result.outcome.value,
                exit_code=result.exit_code,
                duration_ms=result.duration_ms,
                peak_memory_mb=result.peak_memory_mb,
                stdout=_shorten(result.stdout),
                stderr=_shorten(result.stderr),
            )
        )

    def file_change(
        self, change: Change, *, origin: str, reason: str, task_id: str | None = None
    ) -> None:
        self.file_changes([change], origin=origin, reason=reason, task_id=task_id)

    def file_changes(
        self, changes: Sequence[Change], *, origin: str, reason: str, task_id: str | None = None
    ) -> None:
        if not changes:
            return
        with self._database.write() as session:
            session.add_all(
                FileChange(
                    run_id=self.run_id,
                    task_id=task_id,
                    path=change.path,
                    action=change.action,
                    origin=origin,
                    agent=change.author,
                    reason=reason,
                    content_hash=change.content_hash,
                    diff=change.diff,
                    lines_added=change.lines_added,
                    lines_removed=change.lines_removed,
                )
                for change in changes
            )
            author = changes[0].author
            session.add(
                _event(
                    self.run_id,
                    "files",
                    _describe_changes(changes),
                    agent=None if author == PLATFORM else author,
                    task_id=task_id,
                    data={"paths": [c.path for c in changes][:200], "reason": reason},
                )
            )

    def test_run(self, run: TestRun, cases: Sequence[TestCase]) -> str:
        run.run_id = self.run_id
        run.finished_at = utcnow()
        with self._database.write() as session:
            session.add(run)
            session.flush()
            for case in cases:
                case.test_run_id = run.id
            session.add_all(cases)
            level = "error" if run.failed else "success"
            message = f"Tests: {run.passed} passed, {run.failed} failed, {run.skipped} skipped"
            data = {"test_run_id": run.id, "passed": run.passed, "failed": run.failed}
            session.add(_event(self.run_id, "tests", message, level=level, data=data))
            return run.id

    def latest_test_run(self) -> tuple[TestRun, list[TestCase]] | None:
        with self._database.read() as session:
            run = session.scalar(
                select(TestRun)
                .where(TestRun.run_id == self.run_id)
                .order_by(TestRun.id.desc())
                .limit(1)
            )
            if run is None:
                return None
            cases = session.scalars(select(TestCase).where(TestCase.test_run_id == run.id))
            return run, list(cases)

    def fix_attempt(self, attempt: FixAttempt) -> None:
        attempt.run_id = self.run_id
        self._add(attempt)

    def fix_attempts(self) -> list[FixAttempt]:
        with self._database.read() as session:
            return list(
                session.scalars(
                    select(FixAttempt)
                    .where(FixAttempt.run_id == self.run_id)
                    .order_by(FixAttempt.id)
                )
            )

    def replace_findings(self, agent: str, findings: Sequence[Finding]) -> None:
        """Store the findings of an audit. Earlier ones that are gone count as fixed."""
        with self._database.write() as session:
            session.execute(
                update(Finding)
                .where(
                    Finding.run_id == self.run_id, Finding.agent == agent, Finding.status == "open"
                )
                .values(status="fixed")
            )
            for finding in findings:
                finding.run_id = self.run_id
            session.add_all(findings)

    def open_findings(self) -> list[Finding]:
        with self._database.read() as session:
            return list(
                session.scalars(
                    select(Finding)
                    .where(Finding.run_id == self.run_id, Finding.status == "open")
                    .order_by(Finding.id)
                )
            )

    # Approvals --------------------------------------------------------------------------------

    def request_approval(self, subject: str, message: str) -> None:
        with self._database.write() as session:
            session.add(Approval(run_id=self.run_id, subject=subject))
            run = _get_run(session, self.run_id)
            run.activity = RunActivity.WAITING_APPROVAL.value
            session.add(
                _event(self.run_id, "approval", message, level="warning", data={"subject": subject})
            )

    def approval(self, subject: str) -> Approval | None:
        """Latest decision about ``subject``."""
        with self._database.read() as session:
            return session.scalar(
                select(Approval)
                .where(Approval.run_id == self.run_id, Approval.subject == subject)
                .order_by(Approval.id.desc())
                .limit(1)
            )

    def _add(self, row: Any) -> None:
        with self._database.write() as session:
            session.add(row)


def _get_run(session: Session, run_id: str) -> Run:
    run = session.get(Run, run_id)
    if run is None:
        raise NotFoundError(f"Run {run_id} does not exist")
    return run


def _event(
    run_id: str,
    kind: str,
    message: str,
    *,
    level: str = "info",
    agent: str | None = None,
    task_id: str | None = None,
    data: dict[str, Any] | None = None,
) -> Event:
    return Event(
        run_id=run_id,
        kind=kind,
        level=level,
        agent=agent,
        task_id=task_id,
        message=message,
        data=data or {},
        at=dt.datetime.now(dt.UTC),
    )


_TASK_LEVELS = {
    TaskStatus.COMPLETED: "success",
    TaskStatus.FAILED: "error",
    TaskStatus.BLOCKED: "warning",
}
_TASK_VERBS = {
    TaskStatus.RUNNING: "started",
    TaskStatus.UNVERIFIED: "finished, waiting for verification",
    TaskStatus.COMPLETED: "completed and verified",
    TaskStatus.FAILED: "failed",
    TaskStatus.BLOCKED: "blocked",
    TaskStatus.PENDING: "pending",
    TaskStatus.CANCELLED: "cancelled",
}


def _task_event(run_id: str, task: Task, status: TaskStatus, error: str | None) -> Event:
    reason = f": {error}" if error else ""
    return _event(
        run_id,
        "task",
        f"{task.key} {task.title} {_TASK_VERBS[status]}{reason}",
        level=_TASK_LEVELS.get(status, "info"),
        agent=task.agent,
        task_id=task.id,
        data={"key": task.key, "status": status.value},
    )


def _describe_changes(changes: Sequence[Change]) -> str:
    if len(changes) == 1:
        change = changes[0]
        return f"{change.path} {change.action} (+{change.lines_added} -{change.lines_removed})"
    created = sum(change.action == "created" for change in changes)
    return f"{created} files created, {len(changes) - created} modified"


def _shorten(text: str) -> str:
    if len(text) <= MAX_STORED_OUTPUT:
        return text
    half = MAX_STORED_OUTPUT // 2
    omitted = len(text) - MAX_STORED_OUTPUT
    return f"{text[:half]}\n[... {omitted} characters omitted ...]\n{text[-half:]}"
