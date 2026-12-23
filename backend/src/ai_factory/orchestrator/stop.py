"""The one place that decides whether a run may go on."""

import threading
import time

from ai_factory.domain.errors import LimitExceededError, RunCancelledError, RunInterruptedError


class StopSignal:
    """Asked very often, from every thread that works for a run: between tokens, polls and tasks."""

    def __init__(self, *, limit_minutes: float, used_seconds: float = 0) -> None:
        self._limit_minutes = limit_minutes
        self._used = used_seconds
        self._started = time.monotonic()
        self._cancelled = threading.Event()
        self._interrupted = threading.Event()

    def cancel(self) -> None:
        """The user does not want the run any more."""
        self._cancelled.set()

    def interrupt(self) -> None:
        """The platform is closing. The run can continue another day."""
        self._interrupted.set()

    @property
    def active_seconds(self) -> float:
        return self._used + time.monotonic() - self._started

    def check(self) -> None:
        if self._cancelled.is_set():
            raise RunCancelledError("Cancelled by the user")
        if self._interrupted.is_set():
            raise RunInterruptedError("The platform was closed")
        if self.active_seconds > self._limit_minutes * 60:
            raise LimitExceededError(
                "run_minutes", f"The run used all its {self._limit_minutes:g} minutes"
            )
