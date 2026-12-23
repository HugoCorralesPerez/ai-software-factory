"""The only writer of a run's history.

Engine and agents report *facts* here (an event, a model call, an execution, a file change), each
in its own short transaction. If the process dies, everything reported so far is on disk.
"""

import datetime as dt
import logging
from collections.abc import Callable, Collection, Iterable, Sequence
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ai_factory.agents.profiles import PLATFORM
from ai_factory.domain.errors import ConflictError, NotFoundError
from ai_factory.domain.states import (
    RunActivity,
    RunState,
    TaskStatus,
    assert_resumable,
    assert_transition,
)
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import (
    Application,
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
        self.clock: Callable[[], float] | None = None
        """Seconds of work so far. They are saved with each record, so that a power cut does not
        erase the time of a whole phase."""

    # Run --------------------------------------------------------------------------------------

    def run(self) -> Run:
        with self._database.read() as session:
            return _get_run(session, self.run_id)

    def move_to(
        self,
        target: RunState,
        message: str,
        *,
        error: str | None = None,
        resume_state: RunState | None = None,
    ) -> None:
        """Change phase. Illegal transitions raise instead of being recorded.

        A run that ends without completing goes back, if resumed, to the phase where it stopped,
        or to ``resume_state`` when the cause was in an earlier one.
        """
        with self._database.write() as session:
            run = _get_run(session, self.run_id)
            current = RunState(run.state)
            assert_transition(current, target)
            run.state = target.value
            if target.is_terminal:
                run.activity = RunActivity.FINISHED.value
                run.finished_at = utcnow()
                run.error = error
                resumed = (resume_state or current).value
                run.resume_state = None if target is RunState.COMPLETED else resumed
            level = {RunState.FAILED: "error", RunState.COMPLETED: "success"}.get(target, "info")
            session.add(_change_of_phase(run, current, message, level=level))
        logger.info("%s: %s -> %s", self.run_id, current, target)

    def set_activity(self, activity: RunActivity, message: str | None = None) -> None:
        with self._database.write() as session:
            run = _get_run(session, self.run_id)
            run.activity = activity.value
            if activity is RunActivity.RUNNING and run.started_at is None:
                run.started_at = utcnow()
            if message:
                session.add(_event(self.run_id, "activity", message, data={"to": activity.value}))

    def set_active_time(self, seconds: float) -> None:
        with self._database.write() as session:
            _get_run(session, self.run_id).active_seconds = seconds

    def next_iteration(self) -> int:
        with self._database.write() as session:
            run = _get_run(session, self.run_id)
            run.iteration += 1
            return run.iteration

    # Events and documents ---------------------------------------------------------------------

    def events(self) -> list[Event]:
        with self._database.read() as session:
            mine = select(Event).where(Event.run_id == self.run_id)
            return list(session.scalars(mine.order_by(Event.seq)))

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
        self,
        kind: str,
        title: str,
        *,
        agent: str,
        data: dict[str, Any],
        markdown: str,
        unfinished: bool = False,
    ) -> int:
        """Store a new version of a document and return its number.

        An ``unfinished`` document is version 0: it is stored to survive an interruption, it is
        rewritten as it grows and it becomes version 1 when it is complete.
        """
        with self._database.write() as session:
            of_this_kind = (Artifact.run_id == self.run_id, Artifact.kind == kind)
            latest = session.scalar(select(func.max(Artifact.version)).where(*of_this_kind))
            version = 0 if unfinished else (latest or 0) + 1
            session.execute(delete(Artifact).where(*of_this_kind, Artifact.version == 0))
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
            if not unfinished:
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

    def change_tasks(
        self,
        statuses: set[TaskStatus],
        target: TaskStatus,
        *,
        reason: str,
        error: str = "",
        phase: RunState | None = None,
    ) -> int:
        """Move every task in some statuses to another one, for example after an interruption."""
        query = select(Task).where(
            Task.run_id == self.run_id, Task.status.in_([s.value for s in statuses])
        )
        if phase is not None:
            query = query.where(Task.phase == phase.value)
        with self._database.write() as session:
            tasks = session.scalars(query.order_by(Task.position)).all()
            for task in tasks:
                task.status = target.value
                task.finished_at = utcnow() if target.is_settled else None
                task.error = error or None
            if tasks:
                keys = ", ".join(task.key for task in tasks)
                message = f"{keys} {target.value}: {reason}"
                session.add(_event(self.run_id, "task", message))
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

    def latest_hashes(self) -> dict[str, tuple[str, str]]:
        """Origin and digest of the last known content of every file of the project."""
        with self._database.read() as session:
            rows = session.execute(
                select(FileChange.path, FileChange.origin, FileChange.content_hash)
                .where(FileChange.run_id == self.run_id)
                .order_by(FileChange.id)
            )
            return {path: (origin, content_hash) for path, origin, content_hash in rows}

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

    def replace_findings(
        self, agent: str, findings: Sequence[Finding], *, keep: Collection[str] = ()
    ) -> None:
        """Compare an audit with the previous one of the same agent.

        A finding that persists stays open, one that is gone counts as fixed and the rest are new.
        Findings whose source is in ``keep`` were not checked this time and stay as they were.
        """
        with self._database.write() as session:
            earlier = session.scalars(
                select(Finding).where(
                    Finding.run_id == self.run_id,
                    Finding.agent == agent,
                    Finding.status == "open",
                    Finding.source.not_in(keep),
                )
            )
            known = {(f.source, f.title, f.path): f for f in earlier}
            for finding in findings:
                persistent = known.pop((finding.source, finding.title, finding.path), None)
                if persistent is None:
                    finding.run_id = self.run_id
                    session.add(finding)
                else:
                    persistent.line, persistent.evidence = finding.line, finding.evidence or ""
            for finding in known.values():
                finding.status = "fixed"

    def close_findings(self, is_gone: Callable[[Finding], bool]) -> None:
        with self._database.write() as session:
            query = select(Finding).where(Finding.run_id == self.run_id, Finding.status == "open")
            for finding in session.scalars(query):
                if is_gone(finding):
                    finding.status = "fixed"

    def open_findings(self) -> list[Finding]:
        with self._database.read() as session:
            return list(
                session.scalars(
                    select(Finding)
                    .where(Finding.run_id == self.run_id, Finding.status == "open")
                    .order_by(Finding.id)
                )
            )

    def application(self, application: Application) -> None:
        """Store the package of the run. A later release of the same run replaces it."""
        with self._database.write() as session:
            session.execute(delete(Application).where(Application.run_id == self.run_id))
            application.run_id = self.run_id
            session.add(application)

    def queue(self) -> None:
        """Wait for a free worker."""
        self.set_activity(RunActivity.QUEUED)

    def reopen(self) -> RunState:
        """Take a run that failed or was cancelled back to the phase where it stopped.

        A person asked for it, so its limits are granted again and what failed gets another try.
        """
        with self._database.write() as session:
            run = _get_run(session, self.run_id)
            current = RunState(run.state)
            resumed = RunState(run.resume_state) if run.resume_state else None
            target = assert_resumable(current, resumed)
            run.state, run.activity = target.value, RunActivity.QUEUED.value
            run.error = run.finished_at = run.resume_state = None
            run.grants += 1
            message = f"Resumed by the user. Back to {target.value.replace('_', ' ')}"
            session.add(_change_of_phase(run, current, message))
        lost = {TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED}
        reason = "the run was resumed"
        if target.follows(RunState.DEVELOPING):
            # The code exists. What it needs is to be tested again, not to be written again.
            written = RunState.DEVELOPING
            self.change_tasks(lost, TaskStatus.UNVERIFIED, reason=reason, phase=written)
        self.change_tasks(lost, TaskStatus.PENDING, reason=reason)
        return target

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

    def decide(self, *, approved: bool, comment: str = "") -> None:
        """Record what a person decided about the document that was waiting for them."""
        with self._database.write() as session:
            approval = session.scalar(
                select(Approval)
                .where(Approval.run_id == self.run_id, Approval.status == "pending")
                .order_by(Approval.id.desc())
                .limit(1)
            )
            run = _get_run(session, self.run_id)
            if approval is None or run.activity != RunActivity.WAITING_APPROVAL.value:
                raise ConflictError("The run is not waiting for a decision")
            approval.status = "approved" if approved else "rejected"
            approval.comment = comment
            approval.decided_at = utcnow()
            run.activity = RunActivity.QUEUED.value
            decision = f"The {approval.subject} was {approval.status} by the user"
            session.add(
                _event(
                    self.run_id,
                    "approval",
                    f"{decision}: {comment}" if comment else decision,
                    data={"subject": approval.subject, "decision": approval.status},
                )
            )

    def _add(self, row: Any) -> None:
        with self._database.write() as session:
            session.add(row)
            if self.clock:
                _get_run(session, self.run_id).active_seconds = self.clock()


def _get_run(session: Session, run_id: str) -> Run:
    run = session.get(Run, run_id)
    if run is None:
        raise NotFoundError(f"Run {run_id} does not exist")
    return run


def _change_of_phase(run: Run, left: RunState, message: str, *, level: str = "info") -> Event:
    """It carries the time worked until now: the waits are not part of any phase."""
    data = {"from": left.value, "to": run.state, "worked": run.active_seconds}
    return _event(run.id, "phase", message, level=level, data=data)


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
