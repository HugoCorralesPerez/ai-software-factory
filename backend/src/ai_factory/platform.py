"""The parts of a running platform, put together once for the server and the command line."""

import fcntl
from typing import IO

from ai_factory.config import Settings
from ai_factory.delivery.preview import PreviewManager
from ai_factory.domain.errors import ConflictError
from ai_factory.orchestrator.service import RunService
from ai_factory.persistence.database import Database
from ai_factory.sandbox.toolchain import ToolchainManager


class Platform:
    def __init__(self, settings: Settings, *, service: RunService | None = None) -> None:
        settings.prepare()
        self.settings = settings
        self.database = Database(settings.database_url)
        self.toolchains = ToolchainManager(settings.home)
        self.service = service or RunService(self.database, settings)
        self.previews = PreviewManager(settings)
        self._lock: IO[str] | None = None

    def open(self) -> None:
        """Take ownership of the data directory, update the database and continue the work."""
        self._take_ownership()
        self.database.migrate()
        self.service.open()

    def close(self) -> None:
        self.previews.close()
        self.service.close()
        self.database.close()
        if self._lock is not None:
            self._lock.close()
            self._lock = None

    def _take_ownership(self) -> None:
        """Two processes with the same data would work on the same runs at the same time."""
        lock = (self.settings.home / "platform.lock").open("w", encoding="utf-8")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            lock.close()
            raise ConflictError(
                f"Another AI Software Factory is already using {self.settings.home}"
            ) from error
        self._lock = lock
