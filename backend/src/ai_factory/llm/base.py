"""Provider-neutral vocabulary for talking to a language model."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from ai_factory.domain.errors import LLMError

StopCheck = Callable[[], None]
"""Called between chunks; raises to abandon the request (cancellation, shutdown, time limit)."""

ProgressCallback = Callable[[int], None]
"""Receives the number of chunks produced so far, for live progress."""


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True, slots=True)
class CompletionRequest:
    model: str
    system: str
    messages: tuple[ChatMessage, ...]
    schema: dict[str, Any] | None = None
    """JSON schema the answer must follow. ``None`` asks for free text."""
    temperature: float = 0.2
    max_output_tokens: int = 4096
    context_window: int = 16384
    reasoning: bool = False
    seed: int | None = None


@dataclass(frozen=True, slots=True)
class Completion:
    text: str
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int
    reasoning: str = ""
    truncated: bool = False
    """The answer was cut off by the output limit, so it must not be trusted as complete."""


@dataclass(frozen=True, slots=True)
class ModelInfo:
    name: str
    size_bytes: int | None = None
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ProviderStatus:
    available: bool
    detail: str
    models: list[ModelInfo] = field(default_factory=list)

    @classmethod
    def serving(cls, models: list[ModelInfo]) -> "ProviderStatus":
        """The provider answers. Without a single model it is of no use."""
        amount = f"{len(models)} model{'' if len(models) == 1 else 's'}"
        return cls(available=bool(models), detail=amount, models=models)


class LLMProvider(Protocol):
    """What every model backend implements."""

    @property
    def name(self) -> str: ...

    @property
    def is_external(self) -> bool:
        """Whether using this provider sends project data outside this machine."""
        ...

    def complete(
        self,
        request: CompletionRequest,
        *,
        check_stop: StopCheck,
        on_progress: ProgressCallback | None = None,
    ) -> Completion: ...

    def status(self) -> ProviderStatus: ...


def read_chunk(raw: str) -> dict[str, Any]:
    """One piece of a streamed answer."""
    try:
        chunk = json.loads(raw)
    except ValueError as error:
        raise LLMError(
            "The model server sent something that is not JSON", retryable=True
        ) from error
    if not isinstance(chunk, dict):
        raise LLMError("The model server sent an unexpected answer", retryable=True)
    return chunk


def portable_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Reduce a Pydantic schema to the subset every constrained decoder understands.

    Length limits explode the grammar local runtimes compile and are rejected by some hosted APIs.
    They are not lost: the answer is validated against the full Pydantic model afterwards.
    """
    dropped = {"title", "default", "minLength", "maxLength", "minimum", "maximum", "pattern"}

    def clean(node: Any, *, is_property_map: bool = False) -> Any:
        if isinstance(node, dict):
            return {
                key: clean(value, is_property_map=key in {"properties", "$defs"})
                for key, value in node.items()
                # Inside "properties" the keys are field names, which may well be "title".
                if is_property_map or key not in dropped
            }
        if isinstance(node, list):
            return [clean(item) for item in node]
        return node

    result: dict[str, Any] = clean(schema)
    return result
