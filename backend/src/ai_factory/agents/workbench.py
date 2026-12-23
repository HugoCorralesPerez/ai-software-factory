"""What an agent has at hand while it works on a run."""

from dataclasses import dataclass

from ai_factory.agents.answers import Question
from ai_factory.agents.gateway import ModelGateway
from ai_factory.agents.profiles import AgentRole, profile_of
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools


@dataclass(frozen=True)
class ProjectBrief:
    """What the customer asked for, in their own words."""

    name: str
    specification: str
    technologies: tuple[str, ...] = ()
    constraints: str = ""
    acceptance_criteria: str = ""


@dataclass(frozen=True)
class Workbench:
    gateway: ModelGateway
    journal: RunJournal
    files: ProjectFiles
    tools: ProjectTools


def question(
    role: AgentRole,
    purpose: str,
    prompt: str,
    *,
    task_id: str | None = None,
    max_output_tokens: int = 4096,
) -> Question:
    return Question(
        agent=role,
        purpose=purpose,
        system=profile_of(role).instructions,
        prompt=prompt,
        max_output_tokens=max_output_tokens,
        task_id=task_id,
    )
