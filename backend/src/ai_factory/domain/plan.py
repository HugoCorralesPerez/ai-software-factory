"""The plan of a run: who does what, in which order, and which criteria each task satisfies."""

from enum import StrEnum

from pydantic import BaseModel

from ai_factory.domain.requirements import Priority
from ai_factory.domain.states import RunState


class TaskKind(StrEnum):
    FOUNDATION = "foundation"
    MODELS = "models"
    RESOURCE = "resource"
    REPORT = "report"
    PAGE = "page"
    SCENARIOS = "scenarios"
    TESTS = "tests"
    REVIEW = "review"
    SECURITY = "security"
    DOCUMENTATION = "documentation"
    RELEASE = "release"

    @property
    def is_development(self) -> bool:
        """Work whose result is code written by an agent."""
        return self in {TaskKind.MODELS, TaskKind.RESOURCE, TaskKind.REPORT, TaskKind.PAGE}


class PlannedTask(BaseModel):
    key: str
    title: str
    description: str
    agent: str
    phase: RunState
    kind: TaskKind
    subject: str = ""
    """Resource, report or page the work is about."""
    priority: Priority = Priority.MUST
    notes: str = ""
    files: list[str] = []
    criteria: list[str] = []
    depends_on: list[str] = []


class Plan(BaseModel):
    tasks: list[PlannedTask]

    def task(self, key: str) -> PlannedTask | None:
        return next((task for task in self.tasks if task.key == key), None)

    def owner_of(self, path: str) -> PlannedTask | None:
        """Development task responsible for a file."""
        return next((t for t in self.tasks if t.kind.is_development and path in t.files), None)

    def stages(self) -> list[list[str]]:
        """Tasks grouped so that each group only waits for the previous ones."""
        done: set[str] = set()
        groups: list[list[str]] = []
        while len(done) < len(self.tasks):
            ready = [t.key for t in self.tasks if t.key not in done and set(t.depends_on) <= done]
            if not ready:
                waiting = sorted(t.key for t in self.tasks if t.key not in done)
                raise ValueError(f"These tasks wait for each other: {', '.join(waiting)}")
            groups.append(ready)
            done.update(ready)
        return groups
