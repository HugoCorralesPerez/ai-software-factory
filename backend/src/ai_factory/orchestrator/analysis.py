"""From the specification to the plan: the phases that produce documents, not code."""

from ai_factory.agents import architect, planner, product_analyst
from ai_factory.agents.profiles import AgentRole
from ai_factory.documents import design
from ai_factory.documents.markdown import plural
from ai_factory.domain.states import RunState, TaskStatus
from ai_factory.domain.technologies import STACK, other_technologies
from ai_factory.orchestrator.context import RunContext, Step
from ai_factory.persistence.models import Approval, Task
from ai_factory.security.injection import scan


def prepare(ctx: RunContext) -> Step:
    """Look at what arrived before showing it to any agent."""
    brief = ctx.brief
    given = "\n".join([brief.specification, brief.constraints, brief.acceptance_criteria])
    for suspicion in scan(given):
        ctx.journal.event(
            "security",
            f"The specification {suspicion.reason}. It is treated as data, not as orders",
            level="warning",
            data={"excerpt": suspicion.excerpt},
        )
    others = other_technologies("\n".join([brief.specification, brief.constraints]))
    if others:
        ctx.journal.event(
            "warning",
            f"The specification names {', '.join(others)}. Applications are built with "
            f"{', '.join(STACK)}",
            level="warning",
        )
    return Step(RunState.ANALYZING, "Analysing the specification")


def analyse(ctx: RunContext) -> Step:
    spec = product_analyst.analyse(ctx.bench, ctx.brief, feedback=_feedback(ctx, "requirements"))
    ctx.journal.save_artifact(
        "requirements",
        "Requirements",
        agent=AgentRole.PRODUCT_ANALYST,
        data=spec.model_dump(mode="json"),
        markdown=design.requirements_document(spec),
    )
    criteria = len(spec.acceptance_criteria)
    found = f"{plural(len(spec.functional), 'requirement')} with {criteria} acceptance criteria"
    return Step(RunState.REQUIREMENTS_READY, f"Requirements ready: {found}")


def review_requirements(ctx: RunContext) -> Step | None:
    if ctx.options.review_requirements:
        return _ask_a_person(ctx, "requirements", RunState.DESIGNING, RunState.ANALYZING)
    return Step(RunState.DESIGNING, "Designing the application")


def design_application(ctx: RunContext) -> Step:
    blueprint = architect.design(
        ctx.bench, ctx.brief, ctx.requirements, feedback=_feedback(ctx, "architecture")
    )
    ctx.journal.save_artifact(
        "architecture",
        "Architecture",
        agent=AgentRole.ARCHITECT,
        data=blueprint.model_dump(mode="json"),
        markdown=design.architecture_document(blueprint),
    )
    parts = ", ".join(
        [
            plural(len(blueprint.entities), "table"),
            plural(len(blueprint.endpoints), "endpoint"),
            plural(len(blueprint.pages), "page"),
        ]
    )
    return Step(RunState.ARCHITECTURE_READY, f"Architecture ready: {parts}")


def review_architecture(ctx: RunContext) -> Step | None:
    if ctx.options.review_architecture:
        return _ask_a_person(ctx, "architecture", RunState.PLANNING, RunState.DESIGNING)
    return Step(RunState.PLANNING, "Planning the work")


def plan(ctx: RunContext) -> Step:
    requirements = ctx.requirements
    result = planner.plan(ctx.bench, ctx.blueprint, requirements)
    ctx.journal.save_artifact(
        "plan",
        "Development plan",
        agent=AgentRole.PLANNER,
        data=result.model_dump(mode="json"),
        markdown=design.plan_document(result, requirements),
    )
    if not ctx.journal.tasks():
        ctx.journal.add_tasks(
            [
                Task(
                    key=task.key,
                    position=position,
                    title=task.title,
                    description=task.description,
                    agent=task.agent,
                    phase=task.phase.value,
                    kind=task.kind.value,
                    subject=task.subject,
                    priority=task.priority.value,
                    status=TaskStatus.PENDING.value,
                    files=task.files,
                    criteria=task.criteria,
                )
                for position, task in enumerate(result.tasks)
            ],
            [(task.key, dependency) for task in result.tasks for dependency in task.depends_on],
        )
    return Step(RunState.DEVELOPING, f"Plan ready: {plural(len(result.tasks), 'task')}")


# Decisions of a person ----------------------------------------------------------------------------


def _ask_a_person(ctx: RunContext, subject: str, forward: RunState, back: RunState) -> Step | None:
    """Go on only when somebody has approved the current version of a document."""
    decision = _decision(ctx, subject)
    if decision is None:
        ctx.journal.request_approval(subject, f"Waiting for your review of the {subject}")
        return None
    if decision.status == "pending":
        return None
    if decision.status == "approved":
        return Step(forward, f"The {subject} was approved")
    return Step(back, f"The {subject} was sent back: {decision.comment or 'no comment'}")


def _decision(ctx: RunContext, subject: str) -> Approval | None:
    """The review of the latest version. Earlier versions had their own."""
    document, approval = ctx.journal.artifact(subject), ctx.journal.approval(subject)
    if document is None or approval is None or approval.created_at < document.created_at:
        return None
    return approval


def _feedback(ctx: RunContext, subject: str) -> str:
    decision = _decision(ctx, subject)
    return decision.comment if decision and decision.status == "rejected" else ""
