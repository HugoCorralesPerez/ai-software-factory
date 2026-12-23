"""Shortcuts to put records in the database of a test."""

from ai_factory.domain.states import RunActivity, RunState, TaskStatus
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Project, Run, Task
from ai_factory.preferences import RunOptions


def add_run(
    database: Database,
    *,
    state: RunState = RunState.CREATED,
    activity: RunActivity = RunActivity.IDLE,
    options: RunOptions | None = None,
) -> RunJournal:
    with database.write() as session:
        project = Project(name="Library Desk", specification="Build a library application.")
        session.add(project)
        session.flush()
        run = Run(
            project_id=project.id,
            number=1,
            state=state.value,
            activity=activity.value,
            provider="scripted",
            model="scripted-model",
            options=(options or RunOptions()).model_dump(mode="json"),
        )
        session.add(run)
        session.flush()
        run_id = run.id
    return RunJournal(database, run_id)


def task(key: str, position: int = 1, *, phase: RunState = RunState.DEVELOPING) -> Task:
    return Task(
        key=key, position=position, title=f"Task {key}", agent="backend_developer",
        phase=phase.value, kind="resource", status=TaskStatus.PENDING.value,
    )  # fmt: skip
