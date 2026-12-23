"""Drives one run through its phases until it ends, somebody has to decide, or it is stopped.

The engine is ordinary synchronous code that lives in a worker thread. It keeps nothing to itself:
before a phase starts, the result of the previous one is already in the database.
"""

import logging
from collections.abc import Callable

from ai_factory.agents.gateway import ModelGateway, ProgressListener
from ai_factory.agents.workbench import ProjectBrief, Workbench
from ai_factory.config import Settings
from ai_factory.domain.errors import (
    FactoryError,
    LimitExceededError,
    NotFoundError,
    RunCancelledError,
    RunInterruptedError,
)
from ai_factory.domain.states import RunActivity, RunState, TaskStatus
from ai_factory.llm.base import LLMProvider
from ai_factory.orchestrator import analysis, development, handover, verification
from ai_factory.orchestrator.context import RunContext, Step
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.orchestrator.stop import StopSignal
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Project, Run
from ai_factory.preferences import RunOptions
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools

logger = logging.getLogger(__name__)

type Phase = Callable[[RunContext], Step | None]

PHASES: dict[RunState, Phase] = {
    RunState.CREATED: analysis.prepare,
    RunState.ANALYZING: analysis.analyse,
    RunState.REQUIREMENTS_READY: analysis.review_requirements,
    RunState.DESIGNING: analysis.design_application,
    RunState.ARCHITECTURE_READY: analysis.review_architecture,
    RunState.PLANNING: analysis.plan,
    RunState.DEVELOPING: development.develop,
    RunState.TESTING: verification.test,
    RunState.FIXING: verification.fix,
    RunState.AUDITING: verification.audit,
    RunState.DOCUMENTING: handover.document,
    RunState.RELEASING: handover.release,
}


def build_context(
    database: Database,
    settings: Settings,
    journal: RunJournal,
    *,
    provider: LLMProvider,
    external_allowed: bool,
    sandbox: Sandbox,
    toolchain: Toolchain,
    stop: StopSignal,
    on_progress: ProgressListener | None = None,
) -> RunContext:
    """Everything a run needs, from its record."""
    run = journal.run()
    options = granted_options(run)
    with database.read() as session:
        project = session.get(Project, run.project_id)
    if project is None:
        raise NotFoundError(f"Project {run.project_id} does not exist")
    journal.clock = lambda: stop.active_seconds
    root = settings.workspaces_dir / run.id / "project"
    root.mkdir(parents=True, exist_ok=True)
    gateway = ModelGateway(
        provider,
        run.model,
        options,
        journal,
        check_stop=stop.check,
        external_allowed=external_allowed,
        on_progress=on_progress,
    )
    tools = ProjectTools(
        root=root,
        sandbox=sandbox,
        toolchain=toolchain,
        limits=options.limits,
        journal=journal,
        check_stop=stop.check,
    )
    return RunContext(
        bench=Workbench(gateway, journal, ProjectFiles(root), tools),
        options=options,
        brief=ProjectBrief(
            name=project.name,
            specification=project.specification,
            technologies=tuple(project.technologies),
            constraints=project.constraints,
            acceptance_criteria=project.acceptance_criteria,
        ),
        settings=settings,
        stop=stop,
    )


def granted_options(run: Run) -> RunOptions:
    options = RunOptions.model_validate(run.options)
    return options.model_copy(update={"limits": options.limits.times(run.grants)})


class RunEngine:
    def __init__(self, ctx: RunContext) -> None:
        self._ctx = ctx
        self._journal = ctx.journal

    def execute(self) -> None:
        """Work on the run. Whatever happens, its record explains how it ended."""
        try:
            self._journal.set_activity(RunActivity.RUNNING)
            self._advance()
        except Exception as error:
            self._journal.set_active_time(self._ctx.stop.active_seconds)
            self._stop(error)

    def _advance(self) -> None:
        while True:
            state = RunState(self._journal.run().state)
            if state.is_terminal:
                return
            step = PHASES[state](self._ctx)
            self._journal.set_active_time(self._ctx.stop.active_seconds)
            if step is None:
                return
            self._ctx.stop.check()
            self._journal.move_to(
                step.state, step.message, error=step.error, resume_state=step.resume_state
            )

    def _stop(self, cause: Exception) -> None:
        match cause:
            case RunCancelledError():
                unfinished = {TaskStatus.RUNNING, TaskStatus.PENDING}
                self._journal.change_tasks(unfinished, TaskStatus.CANCELLED, reason=str(cause))
                self._journal.move_to(RunState.CANCELLED, str(cause))
            case RunInterruptedError():
                pause(self._journal, str(cause))
            case LimitExceededError():
                self._fail(f"{cause}. The run stops here to keep its promise of ending")
            case FactoryError():
                self._fail(str(cause))
            case _:
                logger.error("Run %s failed", self._journal.run_id, exc_info=cause)
                self._fail(f"Unexpected error in the platform: {type(cause).__name__}: {cause}")

    def _fail(self, reason: str) -> None:
        self._journal.change_tasks(
            {TaskStatus.RUNNING}, TaskStatus.FAILED, reason="the run failed", error=reason
        )
        self._journal.move_to(RunState.FAILED, "The run failed", error=reason)


def pause(journal: RunJournal, reason: str) -> None:
    """Leave a run ready to continue: what was half done will be done again."""
    journal.change_tasks({TaskStatus.RUNNING}, TaskStatus.PENDING, reason="it was interrupted")
    journal.set_activity(RunActivity.INTERRUPTED, f"Interrupted: {reason}")
