"""Blueprint -> plan.

Which tasks exist and how they depend on each other follows from the blueprint, so no model is
asked: an invented or forgotten task would cost a whole run. The agent adds what needs judgement:
priorities, warnings for the developers and which tasks satisfy each criterion.
"""

from collections import Counter
from typing import Annotated

from pydantic import Field

from ai_factory.agents.answers import ask_structured
from ai_factory.agents.profiles import PLATFORM, AgentRole
from ai_factory.agents.wording import shared_words
from ai_factory.agents.workbench import Workbench, question
from ai_factory.domain.blueprint import Blueprint, Entity, Page, Report
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.plan import Plan, PlannedTask, TaskKind
from ai_factory.domain.requirements import Draft, Priority, RequirementsSpec, ShortText
from ai_factory.domain.states import RunState
from ai_factory.generator.units import (
    FileUnit,
    model_unit,
    page_units,
    report_unit,
    schemas_unit,
    service_unit,
)

ROLE = AgentRole.PLANNER


class TaskNotesDraft(Draft):
    task: ShortText
    priority: Priority
    notes: Annotated[str, Field(max_length=500)]


class CoverageDraft(Draft):
    criterion: ShortText
    tasks: Annotated[list[ShortText], Field(min_length=1, max_length=5)]


class PlanDraft(Draft):
    tasks: Annotated[list[TaskNotesDraft], Field(max_length=40)]
    coverage: Annotated[list[CoverageDraft], Field(max_length=60)]


def plan(
    bench: Workbench,
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    *,
    task_id: str | None = None,
) -> Plan:
    skeleton = outline_plan(blueprint)
    work = [task for task in skeleton.tasks if task.kind.is_development]
    listed = "\n".join(f"{t.key} ({t.agent}) {t.title}: {t.description}" for t in work)
    criteria = "\n".join(f"{c.id} {c.sentence}" for c in requirements.acceptance_criteria)
    edge_cases = "\n".join(
        f"- {item.situation}: {item.expected_behavior}" for item in requirements.edge_cases
    )
    prompt = (
        f"{requirements.product_name}: {requirements.summary}\n\nTasks:\n{listed}\n\n"
        f"Acceptance criteria:\n{criteria}\n\nSpecial cases:\n{edge_cases}\n\n"
        'Fill "tasks" with every task of the list, its priority and one or two sentences of notes. '
        'Fill "coverage" with every criterion and the keys of the tasks that satisfy it.'
    )
    try:
        draft = ask_structured(
            bench.gateway,
            question(
                ROLE, "Priorities and coverage", prompt, task_id=task_id, max_output_tokens=6000
            ),
            PlanDraft,
            lambda answer: review_plan(answer, work, requirements),
        )
    except AgentOutputError as error:
        bench.journal.event(
            "plan",
            "The planner gave no usable notes: priorities are the default ones and criteria were "
            "assigned to tasks by their wording",
            level="warning",
            agent=ROLE,
            task_id=task_id,
            data={"issues": error.issues[:10]},
        )
        return assign_by_wording(skeleton, requirements)
    return _apply(skeleton, draft)


def review_plan(
    draft: PlanDraft, work: list[PlannedTask], requirements: RequirementsSpec
) -> list[str]:
    keys = {task.key for task in work}
    criteria = [criterion.id for criterion in requirements.acceptance_criteria]
    described = Counter(item.task for item in draft.tasks)
    covered = Counter(item.criterion for item in draft.coverage)
    issues = [f"Task {key} has no notes." for key in sorted(keys - described.keys())]
    issues += [f"There is no task {key}." for key in sorted(described.keys() - keys)]
    issues += [f"Task {key} appears {n} times." for key, n in described.items() if n > 1]
    issues += [f"Criterion {c} is not covered by any task." for c in criteria if c not in covered]
    issues += [f"There is no criterion {c}." for c in covered if c not in criteria]
    issues += [
        f"{item.criterion}: there is no task {key}."
        for item in draft.coverage
        for key in item.tasks
        if key not in keys
    ]
    return issues


def _apply(skeleton: Plan, draft: PlanDraft) -> Plan:
    notes = {item.task: item for item in draft.tasks}
    criteria: dict[str, list[str]] = {}
    for item in draft.coverage:
        for key in item.tasks:
            criteria.setdefault(key, []).append(item.criterion)
    return Plan(
        tasks=[
            task.model_copy(
                update={
                    "notes": notes[task.key].notes.strip(),
                    "priority": notes[task.key].priority,
                    "criteria": sorted(set(criteria.get(task.key, [])), key=_natural),
                }
            )
            if task.key in notes
            else task
            for task in skeleton.tasks
        ]
    )


def _natural(criterion: str) -> tuple[int, ...]:
    """``AC-2.1`` goes before ``AC-10.1``."""
    return tuple(int(part) for part in criterion.removeprefix("AC-").split(".") if part.isdigit())


def assign_by_wording(skeleton: Plan, requirements: RequirementsSpec) -> Plan:
    """Give each criterion to the backend and frontend tasks that share most words with it."""
    chosen: dict[str, list[str]] = {}
    work = [t for t in skeleton.tasks if t.kind.is_development and t.kind is not TaskKind.MODELS]
    for criterion in requirements.acceptance_criteria:
        for agent in (AgentRole.BACKEND_DEVELOPER, AgentRole.FRONTEND_DEVELOPER):
            candidates = [task for task in work if task.agent == agent]
            if candidates:
                best = max(
                    candidates,
                    key=lambda t: shared_words(criterion.sentence, f"{t.title} {t.description}"),
                )
                chosen.setdefault(best.key, []).append(criterion.id)
    return Plan(
        tasks=[
            task.model_copy(update={"criteria": chosen.get(task.key, [])})
            for task in skeleton.tasks
        ]
    )


# The tasks themselves -----------------------------------------------------------------------------


def outline_plan(blueprint: Blueprint) -> Plan:
    """Every task a blueprint needs. The first one is always the foundation."""
    foundation = PlannedTask(
        key="FND-1",
        title="Prepare the project",
        description=(
            "Create the project from the template and derive the HTTP layer, the typed API client, "
            "the navigation and the contract tests from the blueprint."
        ),
        agent=PLATFORM,
        phase=RunState.DEVELOPING,
        kind=TaskKind.FOUNDATION,
    )
    backend = _backend_tasks(blueprint)
    frontend = [
        _page_task(blueprint, page, number) for number, page in enumerate(blueprint.pages, start=1)
    ]
    work = [task.key for task in backend + frontend]
    return Plan(tasks=[foundation, *backend, *frontend, *_closing_tasks(work)])


def _backend_tasks(blueprint: Blueprint) -> list[PlannedTask]:
    entities = blueprint.creation_order
    models = _development(
        "BE-1",
        "Database models",
        f"Define the tables of {_listed([e.label_plural.lower() for e in entities])}.",
        TaskKind.MODELS,
        [model_unit(entity) for entity in entities],
        depends_on=["FND-1"],
    )
    tasks = [models]
    keys: dict[str, str] = {}
    for number, entity in enumerate(entities, start=2):
        keys[entity.name] = f"BE-{number}"
        targets = {field.references for field in entity.references}
        tasks.append(
            _resource_task(
                entity,
                key=keys[entity.name],
                depends_on=["BE-1", *(keys[t] for t in keys if t in targets)],
            )
        )
    tasks += [
        _report_task(report, key=f"BE-{number}", depends_on=list(keys.values()))
        for number, report in enumerate(blueprint.reports, start=len(entities) + 2)
    ]
    return tasks


def _resource_task(entity: Entity, *, key: str, depends_on: list[str]) -> PlannedTask:
    actions = ["list", *(operation.value for operation in entity.operations)]
    description = (
        f"Validate, {_listed(actions)} {entity.label_plural.lower()}. {entity.description}."
    )
    if entity.filters:
        description += f" Filters: {', '.join(item.param for item in entity.filters)}."
    return _development(
        key,
        f"{entity.label_plural}: validation and business logic",
        description.replace("..", "."),
        TaskKind.RESOURCE,
        [schemas_unit(entity), service_unit(entity)],
        subject=entity.resource,
        depends_on=depends_on,
    )


def _report_task(report: Report, *, key: str, depends_on: list[str]) -> PlannedTask:
    return _development(
        key,
        f"Report: {report.label.lower()}",
        report.description,
        TaskKind.REPORT,
        [report_unit(report)],
        subject=report.name,
        depends_on=depends_on,
    )


def _page_task(blueprint: Blueprint, page: Page, number: int) -> PlannedTask:
    return _development(
        f"FE-{number}",
        f"Page: {page.title}",
        page.purpose,
        TaskKind.PAGE,
        page_units(blueprint, page),
        subject=page.name,
        depends_on=["FND-1"],
    )


def _development(
    key: str,
    title: str,
    description: str,
    kind: TaskKind,
    units: list[FileUnit],
    *,
    depends_on: list[str],
    subject: str = "",
) -> PlannedTask:
    is_page = kind is TaskKind.PAGE
    return PlannedTask(
        key=key,
        title=title,
        description=description,
        agent=AgentRole.FRONTEND_DEVELOPER if is_page else AgentRole.BACKEND_DEVELOPER,
        phase=RunState.DEVELOPING,
        kind=kind,
        subject=subject,
        files=[unit.path for unit in units],
        depends_on=depends_on,
    )


_CLOSING = (
    (
        "QA-1",
        "Write the acceptance scenarios",
        (
            "Turn each acceptance criterion into a test of the real API, or link it to the "
            "interface tests that prove it."
        ),
        AgentRole.QA_ENGINEER,
        RunState.TESTING,
        TaskKind.SCENARIOS,
    ),
    (
        "QA-2",
        "Run every test suite",
        (
            "Run static checks, backend, acceptance, frontend, build and end-to-end tests. Report "
            "failures until they are fixed or the limits are reached."
        ),
        AgentRole.QA_ENGINEER,
        RunState.TESTING,
        TaskKind.TESTS,
    ),
    (
        "REV-1",
        "Review the code",
        "Look for wrong logic, unhandled cases and code that is hard to maintain.",
        AgentRole.CODE_REVIEWER,
        RunState.AUDITING,
        TaskKind.REVIEW,
    ),
    (
        "SEC-1",
        "Audit the security",
        "Look for secrets, unsafe code, vulnerable packages and exposed data.",
        AgentRole.SECURITY_AUDITOR,
        RunState.AUDITING,
        TaskKind.SECURITY,
    ),
    (
        "DOC-1",
        "Write the documentation",
        "README, user guide and technical documentation of the application.",
        AgentRole.DOCUMENTATION_ENGINEER,
        RunState.DOCUMENTING,
        TaskKind.DOCUMENTATION,
    ),
    (
        "REL-1",
        "Release the application",
        (
            "Check every release gate, package the application and prove that the package starts "
            "on its own."
        ),
        AgentRole.RELEASE_MANAGER,
        RunState.RELEASING,
        TaskKind.RELEASE,
    ),
)


def _closing_tasks(work: list[str]) -> list[PlannedTask]:
    """What every run does after development, each task after the one before."""
    waits_for = {
        "QA-1": ["FND-1"],
        "QA-2": [*work, "QA-1"],
        "REV-1": ["QA-2"],
        "SEC-1": ["QA-2"],
        "DOC-1": ["REV-1", "SEC-1"],
        "REL-1": ["DOC-1"],
    }
    return [
        PlannedTask(
            key=key,
            title=title,
            description=description,
            agent=agent,
            phase=phase,
            kind=kind,
            depends_on=waits_for[key],
        )
        for key, title, description, agent, phase, kind in _CLOSING
    ]


def _listed(items: list[str]) -> str:
    """``a, b and c``."""
    return " and ".join([", ".join(items[:-1]), items[-1]] if len(items) > 1 else items)
