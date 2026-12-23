"""Runs: how they go, what they decide and what can be asked of them."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import StreamingResponse

from ai_factory.api import queries, schemas
from ai_factory.api.deps import PlatformDep, ReaderDep, ServiceDep
from ai_factory.api.stream import follow
from ai_factory.persistence.models import Run

router = APIRouter(tags=["runs"])


@router.get("/runs")
def list_runs(
    session: ReaderDep,
    service: ServiceDep,
    project_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[schemas.RunSummary]:
    conditions = [Run.project_id == project_id] if project_id else []
    return queries.run_summaries(session, service, *conditions, limit=limit)


@router.get("/runs/{run_id}")
def read_run(run_id: str, session: ReaderDep, service: ServiceDep) -> schemas.RunDetail:
    return queries.run_detail(session, service, run_id)


@router.get("/runs/{run_id}/live")
def read_run_live(run_id: str, session: ReaderDep, service: ServiceDep) -> schemas.RunLive:
    return queries.run_live(session, service, run_id)


@router.post("/runs/{run_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel_run(run_id: str, service: ServiceDep) -> None:
    """Stop the run. What it wrote is kept, and it can be resumed."""
    service.cancel(run_id)


@router.post("/runs/{run_id}/resume", status_code=status.HTTP_202_ACCEPTED)
def resume_run(run_id: str, service: ServiceDep) -> None:
    """Continue an interrupted run, or give a failed or cancelled one another chance."""
    service.resume(run_id)


@router.post("/runs/{run_id}/decision", status_code=status.HTTP_202_ACCEPTED)
def decide(run_id: str, data: schemas.DecisionIn, service: ServiceDep) -> None:
    """Approve the document that waits for a review, or send it back with a comment."""
    service.decide(run_id, approved=data.approved, comment=data.comment)


@router.get("/runs/{run_id}/tasks")
def list_tasks(run_id: str, session: ReaderDep) -> list[schemas.TaskOut]:
    queries.get(session, Run, run_id)
    return queries.tasks(session, run_id)


@router.get("/runs/{run_id}/events")
def list_events(
    run_id: str,
    session: ReaderDep,
    after: Annotated[int, Query(ge=0)] = 0,
    kind: Annotated[list[str] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 1000,
) -> list[schemas.EventOut]:
    queries.get(session, Run, run_id)
    rows = queries.events(session, after=after, run_id=run_id, kinds=kind or (), limit=limit)
    return [schemas.EventOut.model_validate(row) for row in rows]


@router.get("/runs/{run_id}/stream", response_class=StreamingResponse)
def stream_run(
    run_id: str,
    request: Request,
    platform: PlatformDep,
    after: Annotated[int, Query(ge=0)] = 0,
) -> StreamingResponse:
    """Server-sent events of a run: ``log`` for each new event and ``live`` for its state."""
    with platform.database.read() as session:
        queries.get(session, Run, run_id)
    return follow(request, platform, run_id=run_id, after=after)


@router.get("/stream", response_class=StreamingResponse)
def stream_everything(
    request: Request, platform: PlatformDep, after: Annotated[int, Query(ge=0)] = 0
) -> StreamingResponse:
    """Server-sent events of every run."""
    return follow(request, platform, run_id=None, after=after)
