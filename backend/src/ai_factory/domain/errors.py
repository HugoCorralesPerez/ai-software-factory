"""Exceptions shared across the platform.

Each one maps to a distinct reaction: some stop a run, some are retried, some become an HTTP error.
"""


class FactoryError(Exception):
    """Base class for every expected error raised by the platform."""


class NotFoundError(FactoryError):
    """A referenced record does not exist."""


class ConflictError(FactoryError):
    """The operation is not valid for the current state of a record."""


class InvalidTransitionError(ConflictError):
    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"A run in state '{current}' cannot move to '{target}'")
        self.current = current
        self.target = target


class PermissionDeniedError(FactoryError):
    """An agent or a sandboxed process tried something outside its authorised scope."""


class LLMError(FactoryError):
    """The model provider could not produce an answer."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class AgentOutputError(FactoryError):
    """An agent did not produce an acceptable result within its attempts."""

    def __init__(
        self, message: str, issues: list[str] | None = None, last_answer: object = None
    ) -> None:
        super().__init__(message)
        self.issues = issues or []
        self.last_answer = last_answer
        """What the agent answered last, when it at least had the right shape."""


class SandboxUnavailableError(FactoryError):
    """No isolation backend can run untrusted code on this machine."""


class ToolchainMissingError(FactoryError):
    """The pinned dependencies of generated applications have not been installed yet."""


class RunCancelledError(FactoryError):
    """Raised inside a run to unwind it after a cancellation request."""


class RunInterruptedError(FactoryError):
    """Raised inside a run to unwind it when the platform shuts down."""


class LimitExceededError(FactoryError):
    """A run used up one of its budgets (time, tokens, model calls)."""

    def __init__(self, limit: str, message: str) -> None:
        super().__init__(message)
        self.limit = limit
