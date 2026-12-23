"""Who the agents are and, above all, what each one is allowed to touch.

A profile is configuration for people *and* a security boundary: ``write_scopes`` is enforced by the
workspace on every write, whatever a model answers.
"""

from dataclasses import dataclass
from enum import StrEnum
from fnmatch import fnmatchcase
from pathlib import Path

_INSTRUCTIONS = Path(__file__).parent / "instructions"


class AgentRole(StrEnum):
    PRODUCT_ANALYST = "product_analyst"
    ARCHITECT = "architect"
    PLANNER = "planner"
    BACKEND_DEVELOPER = "backend_developer"
    FRONTEND_DEVELOPER = "frontend_developer"
    QA_ENGINEER = "qa_engineer"
    CODE_REVIEWER = "code_reviewer"
    SECURITY_AUDITOR = "security_auditor"
    DOCUMENTATION_ENGINEER = "documentation_engineer"
    RELEASE_MANAGER = "release_manager"


PLATFORM = "platform"
"""Author of everything deterministic: templates, derived files and packaging."""


class AgentKind(StrEnum):
    MODEL = "model"
    """The result comes from a language model and is checked by the platform."""
    HYBRID = "hybrid"
    """Rules or tools produce the result; a model adds judgement to it."""
    DETERMINISTIC = "deterministic"
    """No model involved: the task has one right answer."""


@dataclass(frozen=True)
class AgentProfile:
    role: AgentRole
    name: str
    kind: AgentKind
    mission: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    tools: tuple[str, ...]
    success_criteria: tuple[str, ...]
    write_scopes: tuple[str, ...] = ()

    @property
    def instructions(self) -> str:
        """System prompt: the standing orders of the agent, the same in every task."""
        return (_INSTRUCTIONS / f"{self.role}.md").read_text(encoding="utf-8").strip()

    def may_write(self, path: str) -> bool:
        return any(fnmatchcase(path, scope) for scope in self.write_scopes)


_MODEL = "Language model"
_SANDBOX = "Sandboxed execution"

PROFILES: dict[AgentRole, AgentProfile] = {
    profile.role: profile
    for profile in (
        AgentProfile(
            role=AgentRole.PRODUCT_ANALYST,
            name="Product Analyst",
            kind=AgentKind.MODEL,
            mission="Turn a free-form specification into requirements that can be tested.",
            inputs=("Original specification", "Constraints and acceptance criteria of the user"),
            outputs=("Requirements document", "Acceptance criteria", "Ambiguities and assumptions"),
            tools=(_MODEL,),
            success_criteria=(
                "Every capability in the specification maps to a functional requirement",
                "Every requirement has at least one observable acceptance criterion",
                "Unclear points are written down together with the assumption taken",
            ),
        ),
        AgentProfile(
            role=AgentRole.ARCHITECT,
            name="Software Architect",
            kind=AgentKind.MODEL,
            mission="Design the data, the reports and the pages that satisfy the requirements.",
            inputs=("Requirements document",),
            outputs=("Application blueprint", "Architecture document", "Diagrams"),
            tools=(_MODEL, "Blueprint validator"),
            success_criteria=(
                "The blueprint is valid: references, names, filters and pages are coherent",
                "Every resource can be managed from a page and every report is displayed",
            ),
        ),
        AgentProfile(
            role=AgentRole.PLANNER,
            name="Project Planner",
            kind=AgentKind.HYBRID,
            mission="Split the blueprint into tasks with owners, priorities and dependencies.",
            inputs=("Requirements document", "Application blueprint"),
            outputs=(
                "Task graph",
                "Traceability from criteria to tasks",
                "Notes for the developers",
            ),
            tools=(_MODEL, "Dependency graph"),
            success_criteria=(
                "Every file of the blueprint belongs to exactly one task",
                "The dependency graph has no cycles",
                "Every acceptance criterion is covered by at least one task",
            ),
        ),
        AgentProfile(
            role=AgentRole.BACKEND_DEVELOPER,
            name="Backend Developer",
            kind=AgentKind.MODEL,
            mission="Write the database models, the validation and the business logic.",
            inputs=("Task", "Application blueprint", "Files of its dependencies"),
            outputs=("SQLAlchemy models", "Pydantic schemas", "Services and report calculations"),
            tools=(_MODEL, "Contract probe", "Ruff", _SANDBOX),
            success_criteria=(
                "Each module passes the linter and the contract probe before it is accepted",
                "The tests that cover the task pass",
            ),
            write_scopes=(
                "backend/app/models/*.py",
                "backend/app/schemas/*.py",
                "backend/app/services/*.py",
            ),
        ),
        AgentProfile(
            role=AgentRole.FRONTEND_DEVELOPER,
            name="Frontend Developer",
            kind=AgentKind.MODEL,
            mission="Write the forms and pages people use, on top of the shared UI kit.",
            inputs=("Task", "Application blueprint", "Typed API client"),
            outputs=("React forms", "React pages"),
            tools=(_MODEL, "TypeScript compiler", "Oxlint", _SANDBOX),
            success_criteria=(
                "Each component type-checks and passes the linter before it is accepted",
                "The tests that cover the task pass",
            ),
            write_scopes=(
                "frontend/src/components/*/*Form.tsx",
                "frontend/src/pages/*Page.tsx",
            ),
        ),
        AgentProfile(
            role=AgentRole.QA_ENGINEER,
            name="QA Engineer",
            kind=AgentKind.HYBRID,
            mission="Prove, with real executions, which acceptance criteria are met.",
            inputs=("Acceptance criteria", "Application blueprint", "Generated application"),
            outputs=("Acceptance scenarios", "Test results", "Failure reports"),
            tools=(_MODEL, "Pytest", "Vitest", "Playwright", _SANDBOX),
            success_criteria=(
                "Every executed test reports its real outcome",
                "Criteria without a passing test are reported as unverified",
            ),
            write_scopes=("backend/tests/acceptance/*.py",),
        ),
        AgentProfile(
            role=AgentRole.CODE_REVIEWER,
            name="Code Reviewer",
            kind=AgentKind.HYBRID,
            mission="Review the code for correctness, consistency and maintainability.",
            inputs=("Files written by agents", "Requirements document"),
            outputs=("Review findings with quoted evidence",),
            tools=(_MODEL, "Ruff metrics"),
            success_criteria=("Every finding quotes code that exists in the reviewed file",),
        ),
        AgentProfile(
            role=AgentRole.SECURITY_AUDITOR,
            name="Security Auditor",
            kind=AgentKind.HYBRID,
            mission="Look for secrets, unsafe code, vulnerable packages and exposed data.",
            inputs=("Generated application", "Dependency advisories"),
            outputs=("Security findings", "Audit report"),
            tools=("Ruff security rules", "Pattern scanner", "Runtime probes", _MODEL, _SANDBOX),
            success_criteria=(
                "All automatic checks ran, or the report says which ones did not",
                "No open finding of high or critical severity",
            ),
        ),
        AgentProfile(
            role=AgentRole.DOCUMENTATION_ENGINEER,
            name="Documentation Engineer",
            kind=AgentKind.HYBRID,
            mission="Explain how to install, use and maintain the application as it really is.",
            inputs=("Requirements document", "Application blueprint", "Test results"),
            outputs=("README", "User guide", "Technical documentation"),
            tools=(_MODEL, "Contract documentation generator"),
            success_criteria=(
                "Commands, endpoints and files mentioned in the documents exist",
                "Known limitations are included",
            ),
            write_scopes=("README.md", "docs/*.md", "docs/pictures/*.png"),
        ),
        AgentProfile(
            role=AgentRole.RELEASE_MANAGER,
            name="Release Manager",
            kind=AgentKind.DETERMINISTIC,
            mission="Decide whether the result can be released, and package it.",
            inputs=("Task results", "Test results", "Audit findings", "Documentation"),
            outputs=("Release gates", "Packaged application", "Delivery report"),
            tools=("Release gates", "Packager", _SANDBOX),
            success_criteria=(
                "The packaged application starts from an empty folder, without the platform",
                "A run is only completed when every gate passes",
            ),
        ),
    )
}


def profile_of(role: str) -> AgentProfile:
    return PROFILES[AgentRole(role)]


def display_name(author: str) -> str:
    return "Platform" if author == PLATFORM else profile_of(author).name
