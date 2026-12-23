"""Projects: a specification and the runs that worked on it."""

from fastapi import APIRouter, status
from sqlalchemy import select

from ai_factory.api import queries, schemas
from ai_factory.api.deps import PlatformDep, ReaderDep, ServiceDep
from ai_factory.demo import DEMO_NAME, DEMO_SPECIFICATION, DEMO_TECHNOLOGIES
from ai_factory.persistence.models import Project, Run

router = APIRouter(tags=["projects"])


@router.get("/demo")
def read_demo() -> schemas.DemoOut:
    """Text of the main demonstration, to fill in the form with it."""
    return schemas.DemoOut(
        name=DEMO_NAME, specification=DEMO_SPECIFICATION, technologies=DEMO_TECHNOLOGIES
    )


@router.get("/projects")
def list_projects(session: ReaderDep, service: ServiceDep) -> list[schemas.ProjectOut]:
    projects = session.scalars(select(Project).order_by(Project.id.desc())).all()
    runs = queries.run_summaries(session, service, limit=500)
    found = []
    for row in projects:
        project = schemas.ProjectOut.model_validate({**_columns(row), "runs": []})
        project.runs = [run for run in runs if run.project_id == row.id]
        found.append(project)
    return found


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(data: schemas.ProjectIn, platform: PlatformDep) -> schemas.ProjectOut:
    with platform.database.write() as session:
        project = Project(**data.model_dump())
        session.add(project)
    return schemas.ProjectOut.model_validate({**_columns(project), "runs": []})


@router.get("/projects/{project_id}")
def read_project(project_id: str, session: ReaderDep, service: ServiceDep) -> schemas.ProjectOut:
    row = queries.get(session, Project, project_id)
    runs = queries.run_summaries(session, service, Run.project_id == project_id)
    return schemas.ProjectOut.model_validate({**_columns(row), "runs": runs})


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, service: ServiceDep, platform: PlatformDep) -> None:
    """Delete a project with its runs, files, packages and history. It cannot be undone."""
    for application_id in service.delete_project(project_id):
        platform.previews.forget(application_id)


@router.post("/projects/{project_id}/runs", status_code=status.HTTP_201_CREATED)
def start_run(
    project_id: str, data: schemas.RunIn, service: ServiceDep, platform: PlatformDep
) -> schemas.RunSummary:
    run = service.create(
        project_id,
        model=data.model or None,
        review_requirements=data.review_requirements,
        review_architecture=data.review_architecture,
    )
    with platform.database.read() as session:
        return queries.run_summary(session, service, run.id)


def _columns(project: Project) -> dict[str, object]:
    return {column.key: getattr(project, column.key) for column in Project.__table__.columns}
