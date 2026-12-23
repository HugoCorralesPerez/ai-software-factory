"""The HTTP server of the platform: a local application, for the person at this machine.

It listens on the loopback interface and has no accounts. What it must resist is a web page opened
in the same browser, so it only answers to its own names and only takes orders from its own pages.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ai_factory import __version__
from ai_factory.api.routes import agents, applications, evidence, projects, runs, system
from ai_factory.api.schemas import Problem
from ai_factory.config import Settings
from ai_factory.domain.errors import (
    ConflictError,
    FactoryError,
    NotFoundError,
    PermissionDeniedError,
    SandboxUnavailableError,
    ToolchainMissingError,
)
from ai_factory.platform import Platform

logger = logging.getLogger(__name__)

PREFIX = "/api/v1"
FRONTEND = Path(__file__).resolve().parents[4] / "frontend" / "dist"
_MAX_BODY = 200_000
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_HOSTS = ["127.0.0.1", "localhost"]
_STATUS: dict[type[FactoryError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    SandboxUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    ToolchainMissingError: status.HTTP_503_SERVICE_UNAVAILABLE,
}
_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    ),
}


def create_app(platform: Platform | None = None, *, frontend: Path = FRONTEND) -> FastAPI:
    platform = platform or Platform(Settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.closing = asyncio.Event()
        await run_in_threadpool(platform.open)
        yield
        app.state.closing.set()
        await run_in_threadpool(platform.close)

    app = FastAPI(
        title="AI Software Factory",
        version=__version__,
        description="Follow and control the runs that turn a specification into an application.",
        lifespan=lifespan,
        openapi_url=f"{PREFIX}/openapi.json",
        docs_url=None,
        redoc_url=None,
        responses={"default": {"model": Problem}},
    )
    app.state.platform = platform
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_HOSTS)
    app.middleware("http")(_only_from_our_pages(platform.settings))
    for error, code in _STATUS.items():
        app.add_exception_handler(error, _explain(code))
    app.add_exception_handler(FactoryError, _explain(status.HTTP_400_BAD_REQUEST))
    app.add_exception_handler(RequestValidationError, _explain_fields)
    for module in (system, projects, runs, evidence, agents, applications):
        app.include_router(module.router, prefix=PREFIX)
    app.add_api_route(PREFIX + "/{path:path}", _unknown, include_in_schema=False)
    if (frontend / "index.html").is_file():
        _serve_frontend(app, frontend)
    return app


type _Next = Callable[[Request], Awaitable[Response]]


def _only_from_our_pages(settings: Settings) -> Callable[[Request, _Next], Awaitable[Response]]:
    own = {f"http://{host}:{settings.port}" for host in _HOSTS}
    allowed = own | set(settings.allowed_origins)

    async def check(request: Request, call_next: _Next) -> Response:
        origin = request.headers.get("origin")
        if request.method not in _SAFE_METHODS:
            if origin is not None and origin not in allowed:
                return _problem(status.HTTP_403_FORBIDDEN, "This page cannot give orders here")
            if int(request.headers.get("content-length") or 0) > _MAX_BODY:
                return _problem(status.HTTP_413_CONTENT_TOO_LARGE, "The request is too large")
        response = await call_next(request)
        for name, value in _HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    return check


def _problem(code: int, detail: str, errors: list[str] | None = None) -> JSONResponse:
    return JSONResponse(Problem(detail=detail, errors=errors or []).model_dump(), code)


def _explain(code: int) -> Callable[[Request, Exception], Response]:
    return lambda _, error: _problem(code, str(error))


def _explain_fields(_: Request, error: Exception) -> Response:
    """One line for each invalid field, with the name the interface knows it by."""
    assert isinstance(error, RequestValidationError)  # noqa: S101 - registered only for it
    lines = []
    for item in error.errors():
        where = ".".join(str(part) for part in item["loc"][1:])
        lines.append(f"{where}: {item['msg']}" if where else str(item["msg"]))
    return _problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "Some data is not valid", lines)


def _unknown(path: str) -> Response:
    return _problem(status.HTTP_404_NOT_FOUND, f"There is no '{path}' in this API")


def _serve_frontend(app: FastAPI, frontend: Path) -> None:
    """The compiled interface. Any other address is one of its pages."""
    app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> FileResponse:
        file = (frontend / path).resolve()
        if path and file.is_relative_to(frontend) and file.is_file():
            return FileResponse(file)
        return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})
