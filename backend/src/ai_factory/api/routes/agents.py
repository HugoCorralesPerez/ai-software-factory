"""The team: who they are, what they may touch and what they have done."""

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_factory.agents.profiles import PROFILES, AgentProfile, AgentRole
from ai_factory.api import queries, schemas
from ai_factory.api.deps import ReaderDep, ServiceDep
from ai_factory.domain.states import RunActivity, TaskStatus
from ai_factory.orchestrator.service import RunService
from ai_factory.persistence.models import ModelCall, Run, Task

router = APIRouter(tags=["agents"])


@router.get("/agents")
def list_agents(session: ReaderDep, service: ServiceDep) -> list[schemas.AgentOut]:
    working = _working(session, service)
    stats = queries.agent_stats(session)
    return [_agent(profile, stats[role], working) for role, profile in PROFILES.items()]


@router.get("/agents/{role}")
def read_agent(role: AgentRole, session: ReaderDep, service: ServiceDep) -> schemas.AgentDetail:
    profile = PROFILES[role]
    agent = _agent(profile, queries.agent_stats(session)[role], _working(session, service))
    history = queries.agent_tasks(
        session, Task.agent == role.value, Task.started_at.is_not(None), limit=30
    )
    calls = session.scalars(
        select(ModelCall)
        .where(ModelCall.agent == role.value)
        .order_by(ModelCall.id.desc())
        .limit(30)
    )
    return schemas.AgentDetail(
        **agent.model_dump(),
        instructions=profile.instructions,
        history=[task for _, task in history],
        calls=[schemas.ModelCallOut.model_validate(call) for call in calls],
    )


type _Work = dict[str, tuple[schemas.AgentTask | None, schemas.ProgressOut | None]]


def _working(session: Session, service: RunService) -> _Work:
    """Agents with a task in progress or in the middle of a conversation with the model."""
    running = queries.agent_tasks(session, Task.status == TaskStatus.RUNNING.value, limit=50)
    work: _Work = {agent: (task, None) for agent, task in running}
    active = session.scalars(select(Run.id).where(Run.activity == RunActivity.RUNNING.value))
    for run_id in active:
        progress = service.progress(run_id)
        if progress is not None:
            task, _ = work.get(progress.agent, (None, None))
            work[progress.agent] = (task, schemas.ProgressOut.model_validate(progress))
    return work


def _agent(profile: AgentProfile, stats: schemas.AgentStats, working: _Work) -> schemas.AgentOut:
    task, progress = working.get(profile.role.value, (None, None))
    return schemas.AgentOut(
        role=profile.role,
        name=profile.name,
        kind=profile.kind,
        mission=profile.mission,
        inputs=list(profile.inputs),
        outputs=list(profile.outputs),
        tools=list(profile.tools),
        success_criteria=list(profile.success_criteria),
        write_scopes=list(profile.write_scopes),
        state="working" if profile.role.value in working else "idle",
        current=task,
        progress=progress,
        stats=stats,
    )
