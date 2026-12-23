"""Owns the runs of this process: their queue, their threads and what can be asked of them."""

import logging
import queue
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import func, select

from ai_factory.config import Settings
from ai_factory.domain.errors import ConflictError, FactoryError, NotFoundError
from ai_factory.domain.states import RunActivity, RunState, TaskStatus
from ai_factory.llm.base import LLMProvider
from ai_factory.llm.registry import create_provider
from ai_factory.orchestrator.engine import RunEngine, build_context, granted_options, pause
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.orchestrator.stop import StopSignal
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Application, Project, Run
from ai_factory.preferences import ProviderName, RunOptions, load_preferences
from ai_factory.sandbox import select_sandbox
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain, ToolchainManager

logger = logging.getLogger(__name__)

_GOODBYE_SECONDS = 20


@dataclass(frozen=True)
class Progress:
    """What a model is writing at this moment. It changes too often to be worth storing."""

    agent: str
    purpose: str
    chunks: int
    started: float

    @property
    def seconds(self) -> float:
        return time.monotonic() - self.started


@dataclass
class ActiveRun:
    stop: StopSignal
    progress: dict[str, Progress] = field(default_factory=dict)

    def report(self, agent: str, purpose: str, chunks: int) -> None:
        known = self.progress.get(agent)
        same = known is not None and known.purpose == purpose and known.chunks <= chunks
        started = known.started if known and same else time.monotonic()
        self.progress = {agent: Progress(agent, purpose, chunks, started)}


@dataclass(frozen=True)
class Means:
    """What must be in place before a run starts, and what is missing if it is not."""

    model: LLMProvider
    sandbox: Sandbox
    toolchain: Toolchain


class RunService:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        *,
        provider: Callable[[ProviderName, Settings], LLMProvider] = create_provider,
        sandbox: Callable[[], Sandbox] = select_sandbox,
        toolchain: Callable[[], Toolchain] | None = None,
    ) -> None:
        self._database = database
        self._settings = settings
        self._provider = provider
        self._sandbox = sandbox
        self._toolchain = toolchain or ToolchainManager(settings.home).current
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._active: dict[str, ActiveRun] = {}
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []

    # Life of the process ----------------------------------------------------------------------

    def open(self) -> None:
        """Pick up what the last process left and start to work."""
        self._recover()
        for number in range(self._settings.concurrent_runs):
            thread = threading.Thread(target=self._work, name=f"run-worker-{number}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def close(self) -> None:
        """Interrupt the runs in progress. They continue the next time."""
        with self._lock:
            for active in self._active.values():
                active.stop.interrupt()
        for _ in self._threads:
            self._queue.put(None)
        for thread in self._threads:
            thread.join(timeout=_GOODBYE_SECONDS)
        self._threads.clear()

    def _recover(self) -> None:
        resume = load_preferences(self._database).permissions.resume_on_start
        with self._database.read() as session:
            runs = list(session.scalars(select(Run).order_by(Run.id)))
        for run in runs:
            journal = RunJournal(self._database, run.id)
            if run.activity == RunActivity.RUNNING.value:
                pause(journal, "the platform was closed without warning")
            if run.activity in {RunActivity.RUNNING.value, RunActivity.INTERRUPTED.value}:
                if not resume:
                    continue
                journal.event("run", "Continuing after a restart of the platform")
                journal.queue()
            elif run.activity != RunActivity.QUEUED.value:
                continue
            self._queue.put(run.id)

    # What the user can ask --------------------------------------------------------------------

    def create(
        self,
        project_id: str,
        *,
        model: str | None = None,
        review_requirements: bool = False,
        review_architecture: bool = False,
    ) -> Run:
        """Start a run with the current preferences, or explain why it cannot start."""
        preferences = load_preferences(self._database)
        name = model or preferences.model.model
        if not name:
            raise ConflictError("No model is chosen yet. Choose one in Settings")
        self.check(preferences.model.provider)
        options = RunOptions(
            limits=preferences.limits,
            temperature=preferences.model.temperature,
            context_window=preferences.model.context_window,
            reasoning=preferences.model.reasoning,
            review_requirements=review_requirements,
            review_architecture=review_architecture,
        )
        with self._database.write() as session:
            if session.get(Project, project_id) is None:
                raise NotFoundError(f"Project {project_id} does not exist")
            last = session.scalar(select(func.max(Run.number)).where(Run.project_id == project_id))
            run = Run(
                project_id=project_id,
                number=(last or 0) + 1,
                state=RunState.CREATED.value,
                activity=RunActivity.QUEUED.value,
                provider=preferences.model.provider,
                model=name,
                options=options.model_dump(mode="json"),
            )
            session.add(run)
        self._queue.put(run.id)
        return run

    def cancel(self, run_id: str) -> None:
        journal = RunJournal(self._database, run_id)
        with self._lock:
            active = self._active.get(run_id)
            if active is not None:
                active.stop.cancel()
                return
            journal.move_to(RunState.CANCELLED, "Cancelled by the user")
            journal.change_tasks(
                {TaskStatus.PENDING}, TaskStatus.CANCELLED, reason="the run was cancelled"
            )

    def resume(self, run_id: str) -> None:
        journal = RunJournal(self._database, run_id)
        run = journal.run()
        self.check(run.provider)  # type: ignore[arg-type]
        if run.activity == RunActivity.INTERRUPTED.value:
            journal.queue()
        elif run.activity == RunActivity.FINISHED.value:
            journal.reopen()
        else:
            raise ConflictError("The run has not stopped")
        self._queue.put(run_id)

    def decide(self, run_id: str, *, approved: bool, comment: str = "") -> None:
        RunJournal(self._database, run_id).decide(approved=approved, comment=comment)
        self._queue.put(run_id)

    def delete_project(self, project_id: str) -> list[str]:
        """Delete a project and everything it left on the disk. Returns its applications."""
        with self._lock, self._database.write() as session:
            project = session.get(Project, project_id)
            if project is None:
                raise NotFoundError(f"Project {project_id} does not exist")
            runs = session.scalars(select(Run).where(Run.project_id == project_id)).all()
            if any(run.activity != RunActivity.FINISHED.value for run in runs):
                raise ConflictError("Cancel its runs before deleting a project")
            applications = session.scalars(
                select(Application).where(Application.project_id == project_id)
            ).all()
            folders = [self._settings.workspaces_dir / run.id for run in runs]
            packages = [self._settings.deliveries_dir / a.archive for a in applications]
            session.delete(project)
        for folder in folders:
            shutil.rmtree(folder, ignore_errors=True)
        for package in packages:
            package.unlink(missing_ok=True)
        return [application.id for application in applications]

    def progress(self, run_id: str) -> Progress | None:
        active = self._active.get(run_id)
        return next(iter(active.progress.values()), None) if active else None

    def active_seconds(self, run_id: str) -> float | None:
        """Time used by a run that is working now. The database only knows it phase by phase."""
        active = self._active.get(run_id)
        return active.stop.active_seconds if active else None

    def is_active(self, run_id: str) -> bool:
        return run_id in self._active

    def check(self, provider: ProviderName) -> Means:
        """Everything a run needs from outside. Each missing piece has its own explanation."""
        model = self._provider(provider, self._settings)
        allowed = load_preferences(self._database).permissions.external_providers
        if model.is_external and not allowed:
            raise ConflictError(
                f"'{model.name}' would send the project outside this machine. "
                "Allow external providers in Settings first"
            )
        status = model.status()
        if not status.available:
            raise ConflictError(status.detail)
        return Means(model, self._sandbox(), self._toolchain())

    # Workers ----------------------------------------------------------------------------------

    def _work(self) -> None:
        while (run_id := self._queue.get()) is not None:
            try:
                self._execute(run_id)
            except Exception:
                logger.exception("The worker could not finish run %s", run_id)

    def _execute(self, run_id: str) -> None:
        journal = RunJournal(self._database, run_id)
        with self._lock:
            run = journal.run()
            if run.activity != RunActivity.QUEUED.value:
                return  # cancelled while it was waiting
            minutes = granted_options(run).limits.run_minutes
            stop = StopSignal(limit_minutes=minutes, used_seconds=run.active_seconds)
            active = self._active[run_id] = ActiveRun(stop)
        try:
            means = self.check(run.provider)  # type: ignore[arg-type]
            ctx = build_context(
                self._database,
                self._settings,
                journal,
                provider=means.model,
                external_allowed=means.model.is_external,
                sandbox=means.sandbox,
                toolchain=means.toolchain,
                stop=stop,
                on_progress=active.report,
            )
        except FactoryError as error:
            journal.move_to(RunState.FAILED, "The run could not start", error=str(error))
        else:
            RunEngine(ctx).execute()
        finally:
            with self._lock:
                self._active.pop(run_id, None)
