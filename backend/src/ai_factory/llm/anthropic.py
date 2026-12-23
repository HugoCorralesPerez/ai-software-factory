"""Claude through the official Anthropic SDK.

Optional and external: it needs the ``anthropic`` extra, an API key in the environment and the
explicit "allow external providers" permission, because it sends project data to a paid service.
"""

import time
from typing import TYPE_CHECKING

from ai_factory.domain.errors import LLMError
from ai_factory.llm.base import (
    Completion,
    CompletionRequest,
    ModelInfo,
    ProgressCallback,
    ProviderStatus,
    StopCheck,
    portable_schema,
)

if TYPE_CHECKING:
    from anthropic import Anthropic
    from anthropic.types.beta import BetaMessageParam, BetaOutputConfigParam

_USABLE_STOP_REASONS = frozenset({"end_turn", "max_tokens", "stop_sequence"})
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
"""If a safety filter declines a request by mistake, the service repeats it with another model."""


class AnthropicProvider:
    name = "anthropic"
    is_external = True

    def __init__(self, *, client: "Anthropic | None" = None) -> None:
        self._injected = client

    def _client(self) -> "Anthropic":
        if self._injected is not None:
            return self._injected
        try:
            import anthropic  # noqa: PLC0415 - optional dependency
        except ImportError as error:
            raise LLMError(
                "The Anthropic SDK is not installed. Run 'uv sync --extra anthropic'."
            ) from error
        self._injected = anthropic.Anthropic()
        return self._injected

    def complete(
        self,
        request: CompletionRequest,
        *,
        check_stop: StopCheck,
        on_progress: ProgressCallback | None = None,
    ) -> Completion:
        client = self._client()
        import anthropic  # noqa: PLC0415 - present once a client exists

        started = time.monotonic()
        # Temperature is not sent: current Claude models reject sampling parameters.
        output_config: BetaOutputConfigParam = {"effort": "high" if request.reasoning else "medium"}
        if request.schema is not None:
            output_config["format"] = {
                "type": "json_schema",
                "schema": portable_schema(request.schema),
            }
        messages: list[BetaMessageParam] = [
            {"role": "user", "content": m.content}
            if m.role == "user"
            else {"role": "assistant", "content": m.content}
            for m in request.messages
        ]
        try:
            with client.beta.messages.stream(
                model=request.model,
                # Thinking tokens count towards the limit, so leave room for them.
                max_tokens=request.max_output_tokens + 16_000,
                system=request.system,
                messages=messages,
                output_config=output_config,
                betas=[_FALLBACK_BETA],
                fallbacks="default",
            ) as stream:
                for count, _ in enumerate(stream, start=1):
                    check_stop()
                    if on_progress is not None:
                        on_progress(count)
                message = stream.get_final_message()
        except (anthropic.APIConnectionError, anthropic.RateLimitError) as error:
            raise LLMError(f"Claude is not reachable: {error}", retryable=True) from error
        except anthropic.APIStatusError as error:
            raise LLMError(
                f"Claude answered {error.status_code}: {error.message}",
                retryable=error.status_code >= 500,
            ) from error
        if message.stop_reason not in _USABLE_STOP_REASONS:
            raise LLMError(
                f"Claude stopped without a usable answer ({message.stop_reason})",
                retryable=message.stop_reason == "schema_enforcement_failed",
            )
        return Completion(
            text="".join(block.text for block in message.content if block.type == "text"),
            model=message.model,
            provider=self.name,
            prompt_tokens=message.usage.input_tokens,
            completion_tokens=message.usage.output_tokens,
            duration_ms=int((time.monotonic() - started) * 1000),
            truncated=message.stop_reason == "max_tokens",
        )

    def status(self) -> ProviderStatus:
        """Report configuration only. Listing models would already be an external request."""
        try:
            self._client()
        except Exception as error:
            return ProviderStatus(available=False, detail=str(error))
        return ProviderStatus(
            available=True,
            detail="Configured. Not contacted until a run uses it.",
            models=[
                ModelInfo(name=name)
                for name in ("claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5")
            ],
        )
