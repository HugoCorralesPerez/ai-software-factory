"""Stand-ins for the slow or external parts of the platform."""

from collections.abc import Callable, Iterable

from ai_factory.llm.base import (
    Completion,
    CompletionRequest,
    ModelInfo,
    ProgressCallback,
    ProviderStatus,
    StopCheck,
)

type Reply = str | Exception | Callable[[CompletionRequest], str]


class ScriptedProvider:
    """A model whose answers are written in the test. It records what it was asked."""

    def __init__(
        self,
        replies: Iterable[Reply] | Callable[[CompletionRequest], str],
        *,
        external: bool = False,
    ) -> None:
        self._always = replies if callable(replies) else None
        self._replies = [] if callable(replies) else list(replies)
        self._external = external
        self.requests: list[CompletionRequest] = []

    def will_answer(self, *replies: Reply) -> None:
        """Add answers to the script."""
        self._replies += replies

    @property
    def name(self) -> str:
        return "scripted"

    @property
    def is_external(self) -> bool:
        return self._external

    def complete(
        self,
        request: CompletionRequest,
        *,
        check_stop: StopCheck,
        on_progress: ProgressCallback | None = None,
    ) -> Completion:
        check_stop()
        self.requests.append(request)
        reply: Reply = self._always or self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text = reply(request) if callable(reply) else reply
        return Completion(
            text=text,
            model=request.model,
            provider=self.name,
            prompt_tokens=100,
            completion_tokens=20,
            duration_ms=5,
            truncated=text.endswith("[cut]"),
        )

    def status(self) -> ProviderStatus:
        return ProviderStatus(available=True, detail="", models=[ModelInfo("scripted-model")])
