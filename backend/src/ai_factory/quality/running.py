"""A generated application running on its own, as its future user will run it."""

import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx2

from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.errors import FactoryError
from ai_factory.generator import samples
from ai_factory.sandbox.base import SandboxProcess, StopCheck, never_stop
from ai_factory.workspace.tools import ProjectTools, free_port

_START_SECONDS = 20
_POLL_SECONDS = 0.1
_EMPTY = """\
import sqlite3, sys
database = sqlite3.connect(sys.argv[1], timeout=5)
tables = database.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
for (name,) in tables:
    quoted = name.replace('"', '""')
    database.execute(f'DELETE FROM "{quoted}"')
database.commit()
"""


class DidNotStartError(FactoryError):
    """The application never answered, with whatever it wrote before giving up."""


class RunningApplication:
    def __init__(self, tools: ProjectTools, database: Path) -> None:
        self._tools = tools
        self._database = database
        self._process: SandboxProcess | None = None
        self.base_url = ""
        # One connection per request: a server that fails closes the one it was using, and the
        # next request, which is innocent, would fail with it.
        self.client = httpx2.Client(timeout=10, limits=httpx2.Limits(max_keepalive_connections=0))

    def start(self, check_stop: StopCheck = never_stop) -> None:
        port = free_port()
        self.base_url = f"http://127.0.0.1:{port}"
        self.client.base_url = self.base_url
        self._process = self._tools.serve(port, database=self._database)
        deadline = time.monotonic() + _START_SECONDS
        while time.monotonic() < deadline and self._process.running:
            check_stop()
            try:
                if self.client.get("/api/health").status_code == 200:
                    return
            except httpx2.TransportError:
                time.sleep(_POLL_SECONDS)
        output = self._process.stop().output
        self._process = None
        lines = [line for line in output.splitlines() if line.strip()]
        raise DidNotStartError(" / ".join(lines[-4:]) or "It never answered")

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.running

    def stop(self) -> str:
        """Stop the server and return what it logged."""
        if self._process is None:
            return ""
        output = self._process.stop().output
        self._process = None
        return output

    def restart(self) -> None:
        self.stop()
        self.start()

    def reset(self, check_stop: StopCheck = never_stop) -> None:
        """Forget all the data, and start again if somebody stopped it."""
        if self._process is None or not self._process.running:
            self.start(check_stop)
        # Inside the sandbox too: a database file written by generated code is not to be trusted.
        result = self._tools.python(
            "Empty the database for the next journey",
            ["-c", _EMPTY, self._database],
            writable=[self._database.parent],
        )
        if not result.ok:
            raise DidNotStartError(f"The database could not be emptied: {result.explain()}")

    def close(self) -> None:
        self.stop()
        self.client.close()


@contextmanager
def application(tools: ProjectTools, name: str) -> Iterator[RunningApplication]:
    """The application with an empty database of its own, stopped at the end whatever happens."""
    directory = tools.root / ".sandbox" / f"data-{name}"
    shutil.rmtree(directory, ignore_errors=True)
    app = RunningApplication(tools, directory / "app.db")
    try:
        yield app
    finally:
        app.close()
        shutil.rmtree(directory, ignore_errors=True)


def create_samples(blueprint: Blueprint, client: httpx2.Client) -> dict[str, dict[str, object]]:
    """Store one valid record of each kind through the API. Returns them by resource."""
    created: dict[str, dict[str, object]] = {}
    for entity in blueprint.creation_order:
        payload = dict(samples.sample_record(entity))
        for field in entity.references:
            target = blueprint.entity(field.references or "")
            if target is not None:
                payload[field.name] = created[target.resource]["id"]  # type: ignore[assignment]
        response = client.post(entity.path, json=payload)
        if response.status_code != 201:
            raise AssertionError(f"POST {entity.path} answered {response.status_code}")
        created[entity.resource] = response.json()
    return created
