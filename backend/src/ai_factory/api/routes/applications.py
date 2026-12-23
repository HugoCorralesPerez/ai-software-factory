"""Delivered applications: their files, their documents and a way to try them."""

import re
from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from ai_factory.api import queries, schemas
from ai_factory.api.deps import PlatformDep, ReaderDep, ServiceDep
from ai_factory.domain.errors import NotFoundError
from ai_factory.persistence.models import Application
from ai_factory.platform import Platform
from ai_factory.preferences import ProviderName
from ai_factory.sandbox import select_sandbox
from ai_factory.workspace.files import ProjectFiles

router = APIRouter(tags=["applications"])

_PICTURE = re.compile(r"docs/pictures/[a-z0-9-]+\.png")


@router.get("/applications")
def list_applications(session: ReaderDep, platform: PlatformDep) -> list[schemas.ApplicationOut]:
    rows = session.scalars(select(Application).order_by(Application.id.desc()))
    return [_application(platform, row) for row in rows]


@router.get("/applications/{application_id}")
def read_application(
    application_id: str, session: ReaderDep, platform: PlatformDep
) -> schemas.ApplicationOut:
    return _application(platform, queries.get(session, Application, application_id))


@router.get("/applications/{application_id}/download", response_class=FileResponse)
def download(application_id: str, session: ReaderDep, platform: PlatformDep) -> FileResponse:
    """The package, as it was verified."""
    row = queries.get(session, Application, application_id)
    package = platform.settings.deliveries_dir / row.archive
    if not package.is_file():
        raise NotFoundError("The package of this application is no longer on the disk")
    return FileResponse(
        package, media_type="application/zip", filename=f"{row.slug}-{row.version}.zip"
    )


@router.get("/applications/{application_id}/pictures", response_class=FileResponse)
def picture(
    application_id: str,
    path: Annotated[str, Query(max_length=200)],
    session: ReaderDep,
    platform: PlatformDep,
) -> FileResponse:
    """A screenshot that the browser tests took of the application."""
    row = queries.get(session, Application, application_id)
    if not _PICTURE.fullmatch(path) or not _files(platform, row).exists(path):
        raise NotFoundError(f"The application has no picture '{path}'")
    return FileResponse(_files(platform, row).resolve(path), media_type="image/png")


@router.post("/applications/{application_id}/preview", status_code=status.HTTP_201_CREATED)
def start_preview(
    application_id: str, session: ReaderDep, platform: PlatformDep
) -> schemas.PreviewOut:
    """Unpack the delivery in its own folder and run it in the sandbox."""
    row = queries.get(session, Application, application_id)
    preview = platform.previews.start(row, select_sandbox(), platform.toolchains.current())
    return schemas.PreviewOut(url=preview.url)


@router.delete("/applications/{application_id}/preview", status_code=status.HTTP_204_NO_CONTENT)
def stop_preview(application_id: str, platform: PlatformDep) -> None:
    platform.previews.stop(application_id)


def _application(platform: Platform, row: Application) -> schemas.ApplicationOut:
    found = schemas.ApplicationOut.model_validate(row)
    found.preview_url = platform.previews.url(row.id)
    paths = _files(platform, row).paths()
    found.documents = [p for p in paths if p == "README.md" or p.startswith("docs/")]
    return found


def _files(platform: Platform, row: Application) -> ProjectFiles:
    return ProjectFiles(platform.settings.workspaces_dir / row.run_id / "project")


__all__ = ["ProviderName", "ServiceDep", "router"]
