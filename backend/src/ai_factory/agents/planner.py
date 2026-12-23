"""Blueprint -> plan.

Which tasks exist, what each one waits for, how important it is and which criteria concern it follow
from the design, so no model is asked: an invented or forgotten task would cost a whole run. The
agent adds what needs judgement: what whoever develops each task has to watch out for.
"""

import re
from typing import Annotated, Any

from pydantic import BeforeValidator, Field

from ai_factory.agents.answers import ask_structured
from ai_factory.agents.architect import describe_entities, describe_reports
from ai_factory.agents.profiles import PLATFORM, AgentRole
from ai_factory.agents.wording import shared_words
from ai_factory.agents.workbench import Workbench, question
from ai_factory.domain.blueprint import Blueprint, Entity, Page, Report
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.plan import Plan, PlannedTask, TaskKind
from ai_factory.domain.requirements import (
    Draft,
    Priority,
    RequirementsSpec,
    ShortText,
    shorten_to,
)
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

_KEY = re.compile(r"(?:BE|FE)-\d+")


def _only_the_key(value: Any) -> Any:
    """``BE-1 Database models. Define the tables...`` names the task as well as ``BE-1``."""
    match = _KEY.match(value.strip()) if isinstance(value, str) else None
    return match[0] if match else value


def _without_the_key(value: Any) -> Any:
    return re.sub(rf"^\s*{_KEY.pattern}\s*[:.-]\s*", "", value) if isinstance(value, str) else value


class TaskNotesDraft(Draft):
    task: Annotated[ShortText, BeforeValidator(_only_the_key)]
    notes: Annotated[str, Field(max_length=500), shorten_to(500), BeforeValidator(_without_the_key)]


class PlanDraft(Draft):
    tasks: Annotated[list[TaskNotesDraft], Field(max_length=60)]


def plan(
    bench: Workbench,
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    *,
    task_id: str | None = None,
) -> Plan:
    skeleton = trace(outline_plan(blueprint), blueprint, requirements)
    work = [task for task in skeleton.tasks if task.kind.is_development]
    try:
        draft = ask_structured(
            bench.gateway,
            question(
                ROLE,
                "Notes for the developers",
                _question(blueprint, requirements, work),
                task_id=task_id,
                max_output_tokens=4000,
            ),
            PlanDraft,
            lambda answer: review_notes(answer, work),
        )
    except AgentOutputError as error:
        bench.journal.event(
            "plan",
            "The planner gave no usable notes. The developers will work without them",
            level="warning",
            agent=ROLE,
            task_id=task_id,
            data={"issues": error.issues[:10]},
        )
        return skeleton
    notes = {item.task: item.notes.strip() for item in reversed(draft.tasks)}
    return Plan(
        tasks=[
            task.model_copy(update={"notes": notes.get(task.key, "")}) for task in skeleton.tasks
        ]
    )


def _question(blueprint: Blueprint, requirements: RequirementsSpec, work: list[PlannedTask]) -> str:
    listed = []
    for task in work:
        listed.append(f"{task.key} {task.title}. {task.description}")
        listed += [
            f"    {criterion.sentence}"
            for identifier in task.criteria
            if (criterion := requirements.criterion(identifier)) is not None
        ]
    cases = [f"- {c.situation}: {c.expected_behavior}" for c in requirements.edge_cases]
    return "\n\n".join(
        [
            f"{requirements.product_name}: {requirements.summary}",
            f"The application stores:\n{describe_entities(blueprint.entities)}",
            f"It calculates:\n{describe_reports(blueprint.reports)}",
            "Tasks, with the behaviour that the user will check:\n" + "\n".join(listed),
            "Special cases:\n" + "\n".join(cases),
            NOTES_GUIDE,
        ]
    )


NOTES_GUIDE = """\
Write the notes of every task: in one or two sentences, what is easy to get wrong in it. Name the \
exact fields and values above. The design is closed: notes never add fields, reports or pages."""


def review_notes(draft: PlanDraft, work: list[PlannedTask]) -> list[str]:
    """Notes for tasks that do not exist do no harm: they are left out."""
    described = {item.task for item in draft.tasks if item.notes.strip()}
    return [f"Task {task.key} has no notes." for task in work if task.key not in described]


# Criteria and priorities --------------------------------------------------------------------------

_IMPORTANCE = (Priority.MUST, Priority.SHOULD, Priority.COULD)


def trace(skeleton: Plan, blueprint: Blueprint, requirements: RequirementsSpec) -> Plan:
    """Give each criterion to the page and to the part of the backend that deal most with it."""
    criteria: dict[str, list[str]] = {}
    priorities: dict[str, list[Priority]] = {}
    pages = [t for t in skeleton.tasks if t.kind is TaskKind.PAGE]
    logic = [t for t in skeleton.tasks if t.kind in {TaskKind.RESOURCE, TaskKind.REPORT}]
    for item in requirements.functional:
        for criterion in requirements.criteria_for(item.id):
            wanted = _Wanted(blueprint, item.title, criterion.sentence)
            owners = [max(pages, key=wanted.closeness), max(logic, key=wanted.closeness)]
            for owner in owners:
                # Some criteria are only about the screen: no part of the backend deals with them.
                if owner.kind is TaskKind.PAGE or wanted.is_about(owner):
                    criteria.setdefault(owner.key, []).append(criterion.id)
                    priorities.setdefault(owner.key, []).append(item.priority)
    return Plan(
        tasks=[
            task.model_copy(
                update={
                    "criteria": criteria.get(task.key, []),
                    # What serves no criterion is there because the design needs it.
                    "priority": min(
                        priorities.get(task.key, [Priority.MUST]), key=_IMPORTANCE.index
                    ),
                }
            )
            for task in skeleton.tasks
        ]
    )


class _Wanted:
    """What a criterion talks about, to be compared with what each task is called."""

    def __init__(self, blueprint: Blueprint, title: str, sentence: str) -> None:
        self._blueprint = blueprint
        self._title = title
        self._sentence = sentence
        # "Filter transactions by category" is about transactions: the first thing that it names.
        entities = [entity.label_plural for entity in blueprint.entities]
        self._subject = next(
            (name for word in title.split() for name in entities if shared_words(word, name)), ""
        )

    def is_about(self, task: PlannedTask) -> bool:
        """The requirement names it, or the criterion says two of its words."""
        return self._mentions(self._names(task)[0]) >= 4

    def closeness(self, task: PlannedTask) -> int:
        name, details = self._names(task)
        same_subject = bool(self._subject) and shared_words(self._subject, name) > 0
        return (
            self._mentions(name)
            + (4 if same_subject else 0)
            + shared_words(f"{self._title} {self._sentence}", details)
        )

    def _mentions(self, name: str) -> int:
        return 4 * shared_words(self._title, name) + 2 * shared_words(self._sentence, name)

    def _names(self, task: PlannedTask) -> tuple[str, str]:
        """What a person calls it, and the rest of what is known about it."""
        if task.kind is not TaskKind.PAGE:
            return task.subject.replace("_", " "), task.description
        page = next(page for page in self._blueprint.pages if page.name == task.subject)
        widgets = " ".join(widget.title for widget in page.widgets)
        return f"{page.title} {page.managed_resource or ''}", f"{task.description} {widgets}"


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
