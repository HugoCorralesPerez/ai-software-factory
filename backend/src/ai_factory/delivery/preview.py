"""Run a delivered application, in the sandbox, for the user to try it."""

import shutil
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path

from ai_factory.config import Settings
from ai_factory.domain.errors import FactoryError, NotFoundError
from ai_factory.persistence.models import Application
from ai_factory.preferences import Limits
from ai_factory.quality.running import DidNotStartError, RunningApplication
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from ai_factory.workspace.tools import ProjectTools

_MAX_FILES = 5_000


@dataclass(frozen=True)
class Preview:
    application_id: str
    url: str


class PreviewManager:
    """What runs is the package that was delivered, not the folder where it was built."""

    def __init__(self, settings: Settings) -> None:
        self._home = settings.home / "previews"
        self._deliveries = settings.deliveries_dir
        self._running: dict[str, RunningApplication] = {}
        self._lock = threading.Lock()

    def start(self, application: Application, sandbox: Sandbox, toolchain: Toolchain) -> Preview:
        with self._lock:
            running = self._running.get(application.id)
            if running is None or not running.running:
                root = self._unpack(application)
                tools = ProjectTools(
                    root=root, sandbox=sandbox, toolchain=toolchain, limits=Limits()
                )
                running = RunningApplication(tools, root / "backend" / "data" / "app.db")
                try:
                    running.start()
                except DidNotStartError as error:
                    raise FactoryError(f"The application did not start: {error}") from error
                self._running[application.id] = running
            return Preview(application.id, running.base_url)

    def stop(self, application_id: str) -> None:
        with self._lock:
            running = self._running.pop(application_id, None)
        if running is not None:
            running.stop()

    def url(self, application_id: str) -> str | None:
        running = self._running.get(application_id)
        return running.base_url if running and running.running else None

    def close(self) -> None:
        for application_id in list(self._running):
            self.stop(application_id)

    def forget(self, application_id: str) -> None:
        """Stop it and delete its copy, with the data somebody entered while trying it."""
        self.stop(application_id)
        shutil.rmtree(self._home / application_id, ignore_errors=True)

    def _unpack(self, application: Application) -> Path:
        """A copy per version of the package. Data entered in a previous session is kept."""
        folder = self._home / application.id / application.sha256[:12]
        root = folder / application.slug
        if root.is_dir():
            return root
        package = self._deliveries / application.archive
        if not package.is_file():
            raise NotFoundError("The package of this application is no longer on the disk")
        shutil.rmtree(folder.parent, ignore_errors=True)
        folder.mkdir(parents=True)
        with zipfile.ZipFile(package) as archive:
            if len(archive.namelist()) > _MAX_FILES:
                raise FactoryError("The package has too many files")
            archive.extractall(folder)
        return root
