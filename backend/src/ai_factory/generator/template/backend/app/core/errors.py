"""Business errors and how they are reported to API clients.

Services raise these exceptions; they never deal with HTTP themselves.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class of expected errors."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    """The requested record does not exist."""

    status_code = status.HTTP_404_NOT_FOUND


class ConflictError(AppError):
    """The operation clashes with existing data."""

    status_code = status.HTTP_409_CONFLICT


class InvalidDataError(AppError):
    """The data is well formed but breaks a business rule."""

    status_code = 422


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, error: AppError) -> JSONResponse:
        return JSONResponse(status_code=error.status_code, content={"detail": error.message})

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_request: Request, error: IntegrityError) -> JSONResponse:
        # A unique or foreign key constraint did its job. The driver message can contain data, so
        # it goes to the log and not to the client.
        logger.warning("Integrity error: %s", error.orig)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "This change conflicts with existing data."},
        )

    @app.exception_handler(OverflowError)
    async def handle_huge_number(_request: Request, _error: OverflowError) -> JSONResponse:
        # Python integers have no limit, the ones of the database do.
        return JSONResponse(
            status_code=422, content={"detail": "A number in the request is too large."}
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, _error: Exception) -> JSONResponse:
        # The server logs the traceback; the client only learns that it was not its fault.
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Something went wrong on the server."},
        )
