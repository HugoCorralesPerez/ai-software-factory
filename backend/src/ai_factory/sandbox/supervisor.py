"""Supervision of a process tree from the outside: time, memory, process count and output.

Shared by the isolation backends that run on the host. The operating system enforces what it can
(CPU time, file size, open files); macOS does not enforce memory limits, so memory is watched here.
"""

import contextlib
import os
import signal
import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO

import psutil

from ai_factory.sandbox.base import Execution, Limits, Outcome, StopCheck, never_stop

POLL_SECONDS = 0.1
MARKER = "AI_FACTORY_EXECUTION"
"""Environment variable that identifies every process born from one execution."""

# Limits are set by a shell that then replaces itself with the real program. Doing it in Python
# between fork and exec is not safe in a process with threads, and this server has many.
_LIMITER = (
    'ulimit -t "$1"; ulimit -f "$2"; ulimit -n "$3"; ulimit -u "$4"; ulimit -c 0; '
    'shift 4; exec "$@"'
)
_OPEN_FILES = 4096


class _Reader(threading.Thread):
    """Drain a pipe, keeping only the beginning and the end once it exceeds its budget."""

    def __init__(self, stream: IO[bytes], budget: int) -> None:
        super().__init__(daemon=True)
        self._stream = stream
        self._half = max(budget // 2, 1)
        self._head = bytearray()
        self._tail = bytearray()
        self.dropped = 0
        self.start()

    def run(self) -> None:
        with contextlib.suppress(ValueError, OSError):
            while chunk := self._stream.read1(65536):  # type: ignore[attr-defined]
                room = self._half - len(self._head)
                self._head += chunk[:room]
                self._tail += chunk[room:] if room > 0 else chunk
                excess = len(self._tail) - self._half
                if excess > 0:
                    del self._tail[:excess]
                    self.dropped += excess

    def text(self) -> str:
        head = self._head.decode("utf-8", errors="replace")
        tail = self._tail.decode("utf-8", errors="replace")
        if self.dropped:
            return f"{head}\n[... {self.dropped} bytes omitted ...]\n{tail}"
        return head + tail


class SupervisedProcess:
    """A process tree with limits. Killing it leaves nothing behind."""

    def __init__(
        self,
        argv: Sequence[str],
        *,
        shown_argv: Sequence[str],
        cwd: Path,
        env: Mapping[str, str],
        limits: Limits,
        marker: str,
    ) -> None:
        self._shown_argv = tuple(shown_argv)
        self._limits = limits
        self._marker = marker
        self._started = time.monotonic()
        self._born = time.time()
        self._seen: dict[int, psutil.Process] = {}
        self._peak = 0
        self._outcome: Outcome | None = None
        ceilings = (
            limits.cpu_seconds,
            limits.file_mb * 2048,  # ulimit counts blocks of 512 bytes
            _OPEN_FILES,
            _user_process_ceiling(limits),
        )
        limiter = ["/bin/sh", "-c", _LIMITER, "sh", *map(str, ceilings)]
        self._process = subprocess.Popen(
            [*limiter, *argv],
            cwd=cwd,
            env={**env, MARKER: marker},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        if self._process.stdout is None or self._process.stderr is None:
            msg = "The process has no output pipes"
            raise RuntimeError(msg)
        budget = limits.output_kb * 1024
        self._stdout = _Reader(self._process.stdout, budget)
        self._stderr = _Reader(self._process.stderr, budget)

    @property
    def running(self) -> bool:
        return self._process.poll() is None

    def wait(self, check_stop: StopCheck = never_stop) -> Execution:
        try:
            while self.running:
                check_stop()
                exceeded = self.check_limits()
                if exceeded is not None:
                    self._outcome = exceeded
                    break
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self._process.wait(POLL_SECONDS)
        finally:
            # Also after a normal exit: children in the background must not outlive the program.
            self._kill_tree()
        return self._execution(self._outcome or Outcome.EXITED)

    def stop(self) -> Execution:
        outcome = Outcome.STOPPED if self.running else Outcome.EXITED
        self._kill_tree()
        return self._execution(self._outcome or outcome)

    def check_limits(self) -> Outcome | None:
        if time.monotonic() - self._started > self._limits.seconds:
            return Outcome.TIMEOUT
        tree = self._tree()
        memory = 0
        for process in tree:
            with contextlib.suppress(psutil.Error):
                memory += process.memory_info().rss
        self._peak = max(self._peak, memory)
        if memory > self._limits.memory_mb * 1024 * 1024:
            return Outcome.MEMORY
        if len(tree) > self._limits.processes:
            return Outcome.PROCESSES
        return None

    def _tree(self) -> list[psutil.Process]:
        try:
            root = psutil.Process(self._process.pid)
            tree = [root, *root.children(recursive=True)]
        except psutil.Error:
            return []
        self._seen.update({process.pid: process for process in tree})
        return tree

    def _kill_tree(self) -> None:
        self._tree()
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self._process.pid, signal.SIGKILL)
        for process in [*self._seen.values(), *self._strays()]:
            # psutil compares creation times, so a recycled pid is never killed by mistake.
            with contextlib.suppress(psutil.Error):
                process.kill()
        self._process.wait()
        self._stdout.join(timeout=2)
        self._stderr.join(timeout=2)

    def _strays(self) -> list[psutil.Process]:
        """Processes that detached themselves from the tree, recognised by the inherited marker."""
        strays: list[psutil.Process] = []
        for process in psutil.process_iter():
            with contextlib.suppress(psutil.Error, OSError):
                if (
                    process.create_time() >= self._born - 1
                    and process.environ().get(MARKER) == self._marker
                ):
                    strays.append(process)
        return strays

    def _execution(self, outcome: Outcome) -> Execution:
        return Execution(
            argv=self._shown_argv,
            outcome=outcome,
            exit_code=self._process.returncode if outcome is Outcome.EXITED else None,
            stdout=self._stdout.text(),
            stderr=self._stderr.text(),
            duration_ms=int((time.monotonic() - self._started) * 1000),
            peak_memory_mb=self._peak // (1024 * 1024),
            truncated=bool(self._stdout.dropped or self._stderr.dropped),
        )


def _user_process_ceiling(limits: Limits) -> int:
    """The system counts processes per user, so the ceiling starts from the current number."""
    uid = os.getuid()
    count = 0
    for process in psutil.process_iter():
        with contextlib.suppress(psutil.Error):
            count += process.uids().real == uid
    # Threads do not count. The margin covers whatever the user opens in the meantime.
    return count + limits.processes + 100
