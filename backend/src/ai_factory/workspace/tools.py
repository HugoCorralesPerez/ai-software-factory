"""Tools that act on a generated project. All of them run inside the sandbox.

Even formatters do: they parse files written by a model, and nothing here is important enough to
deserve an exception to "generated content is only touched in isolation".
"""

import socket
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ai_factory.orchestrator.journal import RunJournal
from ai_factory.preferences import Limits as RunLimits
from ai_factory.sandbox.base import (
    Execution,
    Limits,
    Sandbox,
    SandboxProcess,
    SandboxSpec,
    StopCheck,
    never_stop,
)
from ai_factory.sandbox.toolchain import Toolchain

PROBE = Path(__file__).parents[1] / "quality" / "probe.py"


@dataclass
class ProjectTools:
    root: Path
    sandbox: Sandbox
    toolchain: Toolchain
    limits: RunLimits
    journal: RunJournal | None = None
    check_stop: StopCheck = never_stop
    task_id: str | None = None

    def __post_init__(self) -> None:
        self.root = self.root.resolve()

    @property
    def backend(self) -> Path:
        return self.root / "backend"

    @property
    def frontend(self) -> Path:
        return self.root / "frontend"

    def for_task(self, task_id: str | None) -> "ProjectTools":
        """The same tools, with their executions attributed to a task."""
        return ProjectTools(
            root=self.root,
            sandbox=self.sandbox,
            toolchain=self.toolchain,
            limits=self.limits,
            journal=self.journal,
            check_stop=self.check_stop,
            task_id=task_id,
        )

    def link_dependencies(self) -> None:
        """Make the pinned packages visible to the project without copying them."""
        link = self.frontend / "node_modules"
        if link.is_symlink() and link.readlink() != self.toolchain.node_modules:
            link.unlink()
        if not link.exists():
            link.symlink_to(self.toolchain.node_modules)

    # Programs ---------------------------------------------------------------------------------

    def python(
        self,
        purpose: str,
        arguments: Sequence[str | Path],
        *,
        writable: Sequence[Path] = (),
        readable: Sequence[Path] = (),
        env: dict[str, str] | None = None,
    ) -> Execution:
        return self._run(
            purpose,
            # -B: do not litter the project with compiled files.
            [self.toolchain.python, "-B", *arguments],
            self.backend,
            writable=writable,
            readable=readable,
            env=env,
        )

    def node(
        self,
        purpose: str,
        tool: str,
        arguments: Sequence[str],
        *,
        writable: Sequence[Path] = (),
    ) -> Execution:
        self.link_dependencies()
        program = self.toolchain.node_modules / ".bin" / tool
        return self._run(
            purpose,
            [self.toolchain.node, program, *arguments],
            self.frontend,
            writable=writable,
            env={"NO_COLOR": "1", "CI": "1", "DEBUG_PRINT_LIMIT": "0"},
        )

    def ruff(self, purpose: str, *arguments: str) -> Execution:
        return self._run(
            purpose,
            [self.toolchain.ruff, *arguments],
            self.backend,
            writable=[self.backend],
            env={"RUFF_NO_CACHE": "true", "NO_COLOR": "1"},
        )

    def serve(self, port: int, *, database: Path | None = None) -> SandboxProcess:
        """Start the application, with its compiled frontend, on a local port."""
        data = database.parent if database else self.backend / "data"
        data.mkdir(parents=True, exist_ok=True)
        location = database or data / "app.db"
        return self.sandbox.start(
            SandboxSpec(
                argv=[
                    str(self.toolchain.python), "-B", "-m", "uvicorn", "app.main:app",
                    "--host", "127.0.0.1", "--port", str(port), "--no-access-log",
                ],
                cwd=self.backend,
                workspace=self.root,
                writable=[data],
                readable=self.toolchain.readable,
                executable=self.toolchain.executable,
                env={"DATABASE_URL": f"sqlite:///{location}"},
                port=port,
                limits=Limits(
                    seconds=86_400, cpu_seconds=86_400, memory_mb=self.limits.sandbox_memory_mb
                ),
            )
        )  # fmt: skip

    def _run(
        self,
        purpose: str,
        argv: Sequence[str | Path],
        cwd: Path,
        *,
        writable: Sequence[Path],
        readable: Sequence[Path] = (),
        env: dict[str, str] | None = None,
    ) -> Execution:
        for directory in writable:
            if not directory.suffix:
                directory.mkdir(parents=True, exist_ok=True)
        result = self.sandbox.run(
            SandboxSpec(
                argv=[str(argument) for argument in argv],
                cwd=cwd,
                workspace=self.root,
                writable=writable,
                readable=[*self.toolchain.readable, *readable],
                executable=self.toolchain.executable,
                env=env or {},
                limits=Limits(
                    seconds=self.limits.sandbox_seconds,
                    cpu_seconds=self.limits.sandbox_seconds * 4,
                    memory_mb=self.limits.sandbox_memory_mb,
                ),
            ),
            check_stop=self.check_stop,
        )
        if self.journal is not None:
            backend = self.sandbox.capabilities.backend
            self.journal.execution(purpose, backend, result, task_id=self.task_id)
        return result


def free_port() -> int:
    """A local port nobody is using right now."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        port: int = server.getsockname()[1]
    return port
