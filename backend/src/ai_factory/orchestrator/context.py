"""What every phase of a run needs.

Nothing here is precious: all of it can be rebuilt from the database and the project folder, which
is what makes it possible to continue a run after the process that was working on it is gone.
"""

from dataclasses import dataclass, field

from pydantic import BaseModel

from ai_factory.agents.workbench import ProjectBrief, Workbench
from ai_factory.config import Settings
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.errors import NotFoundError
from ai_factory.domain.plan import Plan
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.domain.states import RunState
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.orchestrator.project import Project
from ai_factory.orchestrator.stop import StopSignal
from ai_factory.preferences import RunOptions
from ai_factory.quality.acceptance import AcceptancePlan
from ai_factory.quality.results import Report


@dataclass(frozen=True)
class Step:
    """How a phase ended: where the run goes next, and why."""

    state: RunState
    message: str
    error: str | None = None
    resume_state: RunState | None = None


@dataclass
class RunContext:
    bench: Workbench
    options: RunOptions
    brief: ProjectBrief
    settings: Settings
    stop: StopSignal
    report: Report | None = None
    """Last test results. ``None`` after a restart: they are obtained again, not remembered."""
    _project: Project | None = field(default=None, repr=False)

    @property
    def journal(self) -> RunJournal:
        return self.bench.journal

    @property
    def requirements(self) -> RequirementsSpec:
        return self._document("requirements", RequirementsSpec)

    @property
    def blueprint(self) -> Blueprint:
        return self._document("architecture", Blueprint)

    @property
    def project(self) -> Project:
        """The application being built. Available once it has been planned."""
        if self._project is None:
            saved = self.journal.artifact("acceptance")
            self._project = Project(
                requirements=self.requirements,
                blueprint=self.blueprint,
                plan=self._document("plan", Plan),
                task_ids={task.key: task.id for task in self.journal.tasks()},
                acceptance=AcceptancePlan.model_validate(saved.data) if saved else AcceptancePlan(),
            )
            self._lock_known_files()
        return self._project

    def _lock_known_files(self) -> None:
        """Trust the digests of the history, not whatever is on the disk now."""
        self.bench.files.lock_as(
            {
                path: digest
                for path, (origin, digest) in self.journal.latest_hashes().items()
                if is_protected(path, origin)
            }
        )

    def _document[T: BaseModel](self, kind: str, model: type[T]) -> T:
        artifact = self.journal.artifact(kind)
        if artifact is None:
            raise NotFoundError(f"The run has no document '{kind}'")
        return model.model_validate(artifact.data)


def is_protected(path: str, origin: str) -> bool:
    """Template, contract and tests: files that no developer agent may adapt to its code."""
    generated = origin in {"template", "derived"} and not path.startswith(("docs/", "README"))
    return generated or path.startswith("backend/tests/acceptance/")
