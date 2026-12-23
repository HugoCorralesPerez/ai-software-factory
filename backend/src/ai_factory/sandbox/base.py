"""What the platform asks from an isolation backend, whatever the technology behind it."""

import shlex
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Protocol

StopCheck = Callable[[], None]
"""Raises when the run was cancelled or interrupted; called often while a process runs."""


def never_stop() -> None:
    return None


@dataclass(frozen=True)
class Limits:
    """Ceilings for one process tree. Going over any of them kills the whole tree."""

    seconds: float = 120
    cpu_seconds: int = 300
    memory_mb: int = 2048
    processes: int = 64
    file_mb: int = 128
    output_kb: int = 1024


@dataclass(frozen=True)
class SandboxSpec:
    """One program to run and everything it is allowed to touch.

    Anything not listed is denied: other files, the network, other programs.
    """

    argv: Sequence[str]
    cwd: Path
    workspace: Path
    """Directory of the project. Readable; writable only where ``writable`` says so."""
    writable: Sequence[Path] = ()
    readable: Sequence[Path] = ()
    """Additional read-only directories, such as the pinned toolchain."""
    executable: Sequence[Path] = ()
    """Programs, or directories of programs, that may be started."""
    env: Mapping[str, str] = field(default_factory=dict)
    port: int | None = None
    """Local TCP port the program may listen on. ``None`` means no network at all."""
    limits: Limits = field(default_factory=Limits)

    @property
    def command_line(self) -> str:
        return shlex.join(self.argv)


class Outcome(StrEnum):
    EXITED = "exited"
    TIMEOUT = "timeout"
    MEMORY = "memory_limit"
    PROCESSES = "process_limit"
    STOPPED = "stopped"


@dataclass(frozen=True)
class Execution:
    """What happened, as measured from the outside."""

    argv: tuple[str, ...]
    outcome: Outcome
    exit_code: int | None
    stdout: str
    stderr: str
    duration_ms: int
    peak_memory_mb: int
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.outcome is Outcome.EXITED and self.exit_code == 0

    @property
    def output(self) -> str:
        return "\n".join(part for part in (self.stdout.strip(), self.stderr.strip()) if part)

    def explain(self) -> str:
        """Short description for logs and agents."""
        reasons = {
            Outcome.TIMEOUT: "killed: it exceeded the time limit",
            Outcome.MEMORY: "killed: it exceeded the memory limit",
            Outcome.PROCESSES: "killed: it started too many processes",
            Outcome.STOPPED: "stopped",
        }
        return reasons.get(self.outcome, f"exit code {self.exit_code}")

    def last_words(self) -> str:
        """The same with the end of what the program printed, for failures that nobody expected."""
        lines = [line.strip() for line in self.output.splitlines() if line.strip()]
        tail = " / ".join(lines[-3:])[:400]
        return f"{self.explain()}. {tail}" if tail else self.explain()


@dataclass(frozen=True)
class SandboxCapabilities:
    """Honest description of what a backend enforces, shown to the user as is."""

    backend: str
    filesystem: str
    network: str
    resources: str
    limitations: tuple[str, ...]

    @property
    def summary(self) -> str:
        """One paragraph for a person."""
        return f"{self.backend.capitalize()}. Files: {self.filesystem}. Network: {self.network}."


class SandboxProcess(Protocol):
    """A program left running, such as the server of a generated application."""

    @property
    def running(self) -> bool: ...

    def stop(self) -> Execution: ...


class Sandbox(Protocol):
    @property
    def capabilities(self) -> SandboxCapabilities: ...

    def run(self, spec: SandboxSpec, *, check_stop: StopCheck = never_stop) -> Execution:
        """Run to completion. Raises whatever ``check_stop`` raises, after killing the tree."""
        ...

    def start(self, spec: SandboxSpec) -> SandboxProcess: ...
