"""What routes can ask for."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ai_factory.orchestrator.service import RunService
from ai_factory.platform import Platform


def get_platform(request: Request) -> Platform:
    platform: Platform = request.app.state.platform
    return platform


PlatformDep = Annotated[Platform, Depends(get_platform)]


def get_service(platform: PlatformDep) -> RunService:
    return platform.service


def get_reader(platform: PlatformDep) -> Iterator[Session]:
    """A session to read. Whatever changes something goes through a service."""
    with platform.database.read() as session:
        yield session


ServiceDep = Annotated[RunService, Depends(get_service)]
ReaderDep = Annotated[Session, Depends(get_reader)]
