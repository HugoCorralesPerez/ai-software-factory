"""Everything a run leaves behind: documents, files, tests, corrections and conversations."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from ai_factory.api import queries, schemas
from ai_factory.api.deps import PlatformDep, ReaderDep
from ai_factory.domain.errors import NotFoundError
from ai_factory.orchestrator.context import is_protected
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.persistence.models import (
    Artifact,
    FileChange,
    Finding,
    FixAttempt,
    ModelCall,
    Run,
    SandboxExecution,
    TestRun,
)
from ai_factory.platform import Platform
from ai_factory.workspace.files import ProjectFiles

router = APIRouter(tags=["evidence"])

_MAX_SHOWN = 200_000


# Documents ----------------------------------------------------------------------------------------


@router.get("/runs/{run_id}/artifacts")
def list_artifacts(run_id: str, session: ReaderDep) -> list[schemas.ArtifactInfo]:
    """The latest version of every document, in the order they were written."""
    queries.get(session, Run, run_id)
    rows = session.scalars(select(Artifact).where(Artifact.run_id == run_id).order_by(Artifact.id))
    latest = {row.kind: row for row in rows}
    return [schemas.ArtifactInfo.model_validate(row) for row in latest.values()]


@router.get("/runs/{run_id}/artifacts/{kind}")
def read_artifact(
    run_id: str,
    kind: str,
    session: ReaderDep,
    version: Annotated[int | None, Query(ge=0)] = None,
) -> schemas.ArtifactOut:
    rows = session.scalars(
        select(Artifact)
        .where(Artifact.run_id == run_id, Artifact.kind == kind)
        .order_by(Artifact.version)
    ).all()
    chosen = [row for row in rows if version is None or row.version == version]
    if not chosen:
        raise NotFoundError(f"The run has no document '{kind}' yet")
    found = schemas.ArtifactOut.model_validate(chosen[-1])
    found.versions = [row.version for row in rows]
    return found


# Files --------------------------------------------------------------------------------------------


@router.get("/runs/{run_id}/files")
def list_files(run_id: str, session: ReaderDep, platform: PlatformDep) -> list[schemas.FileEntry]:
    queries.get(session, Run, run_id)
    origins = RunJournal(platform.database, run_id).latest_hashes()
    files = _files(platform, run_id)
    entries = []
    for path in files.paths():
        origin, _ = origins.get(path, ("", ""))
        entries.append(
            schemas.FileEntry(
                path=path,
                size=files.resolve(path).stat().st_size,
                origin=origin,
                protected=is_protected(path, origin),
            )
        )
    return entries


@router.get("/runs/{run_id}/files/content")
def read_file(
    run_id: str,
    path: Annotated[str, Query(max_length=300)],
    session: ReaderDep,
    platform: PlatformDep,
) -> schemas.FileContent:
    queries.get(session, Run, run_id)
    files = _files(platform, run_id)
    if path not in files.paths():
        raise NotFoundError(f"The project has no file '{path}'")
    if files.resolve(path).suffix == ".png":
        return schemas.FileContent(path=path, content="", truncated=False)
    content = files.read(path)
    return schemas.FileContent(
        path=path, content=content[:_MAX_SHOWN], truncated=len(content) > _MAX_SHOWN
    )


def _files(platform: Platform, run_id: str) -> ProjectFiles:
    return ProjectFiles(platform.settings.workspaces_dir / run_id / "project")


@router.get("/runs/{run_id}/changes")
def list_changes(run_id: str, session: ReaderDep) -> list[schemas.FileChangeOut]:
    rows = session.scalars(
        select(FileChange).where(FileChange.run_id == run_id).order_by(FileChange.id)
    )
    return [schemas.FileChangeOut.model_validate(row) for row in rows]


@router.get("/changes/{change_id}")
def read_change(change_id: str, session: ReaderDep) -> schemas.FileChangeDetail:
    return schemas.FileChangeDetail.model_validate(queries.get(session, FileChange, change_id))


# Tests, corrections and audit ---------------------------------------------------------------------


@router.get("/runs/{run_id}/tests")
def list_test_runs(run_id: str, session: ReaderDep) -> list[schemas.TestRunOut]:
    rows = session.scalars(select(TestRun).where(TestRun.run_id == run_id).order_by(TestRun.id))
    return [schemas.TestRunOut.model_validate(row) for row in rows]


@router.get("/tests/{test_run_id}")
def read_test_run(test_run_id: str, session: ReaderDep) -> schemas.TestRunDetail:
    return queries.detail_of_tests(session, test_run_id)


@router.get("/testing")
def read_testing(session: ReaderDep) -> schemas.TestingOut:
    """Every test executed for every project."""
    return queries.overview_of_tests(session)


@router.get("/runs/{run_id}/fixes")
def list_fixes(run_id: str, session: ReaderDep) -> list[schemas.FixAttemptOut]:
    rows = session.scalars(
        select(FixAttempt).where(FixAttempt.run_id == run_id).order_by(FixAttempt.id)
    )
    return [schemas.FixAttemptOut.model_validate(row) for row in rows]


@router.get("/runs/{run_id}/findings")
def list_findings(run_id: str, session: ReaderDep) -> list[schemas.FindingOut]:
    rows = session.scalars(select(Finding).where(Finding.run_id == run_id).order_by(Finding.id))
    return [schemas.FindingOut.model_validate(row) for row in rows]


# Conversations and processes ----------------------------------------------------------------------


@router.get("/runs/{run_id}/model-calls")
def list_model_calls(run_id: str, session: ReaderDep) -> list[schemas.ModelCallOut]:
    rows = session.scalars(
        select(ModelCall).where(ModelCall.run_id == run_id).order_by(ModelCall.id)
    )
    return [schemas.ModelCallOut.model_validate(row) for row in rows]


@router.get("/model-calls/{call_id}")
def read_model_call(call_id: str, session: ReaderDep) -> schemas.ModelCallDetail:
    """The whole conversation: orders, question and answer."""
    return schemas.ModelCallDetail.model_validate(queries.get(session, ModelCall, call_id))


@router.get("/runs/{run_id}/executions")
def list_executions(run_id: str, session: ReaderDep) -> list[schemas.ExecutionOut]:
    rows = session.scalars(
        select(SandboxExecution)
        .where(SandboxExecution.run_id == run_id)
        .order_by(SandboxExecution.id)
    )
    return [schemas.ExecutionOut.model_validate(row) for row in rows]


@router.get("/executions/{execution_id}")
def read_execution(execution_id: str, session: ReaderDep) -> schemas.ExecutionDetail:
    return schemas.ExecutionDetail.model_validate(
        queries.get(session, SandboxExecution, execution_id)
    )
