"""Every request to a language model passes through here.

The gateway adds what no provider knows about: the budget of the run, permission to leave the
machine, live progress, immediate cancellation and a complete record of the conversation.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ai_factory.domain.errors import LimitExceededError, LLMError, PermissionDeniedError
from ai_factory.llm.base import (
    ChatMessage,
    Completion,
    CompletionRequest,
    LLMProvider,
    StopCheck,
)
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.persistence.models import ModelCall
from ai_factory.preferences import RunOptions

_POLL_SECONDS = 0.2
_PROGRESS_SECONDS = 2.0
_PROVIDER_RETRIES = 3
_RETRY_PAUSE_SECONDS = 2.0

# A local model serves one request at a time; queueing here keeps timings and cancellation honest.
_local_model = threading.Lock()

ProgressListener = Callable[[str, str, int], None]
"""Receives agent, purpose and number of chunks while an answer is being written."""


@dataclass(frozen=True)
class Prompt:
    agent: str
    purpose: str
    system: str
    messages: tuple[ChatMessage, ...]
    schema: dict[str, Any] | None = None
    max_output_tokens: int = 4096
    attempt: int = 1
    task_id: str | None = None


class ModelGateway:
    def __init__(
        self,
        provider: LLMProvider,
        model: str,
        options: RunOptions,
        journal: RunJournal,
        *,
        check_stop: StopCheck,
        external_allowed: bool,
        on_progress: ProgressListener | None = None,
    ) -> None:
        if provider.is_external and not external_allowed:
            raise PermissionDeniedError(
                f"'{provider.name}' would send the project outside this machine. "
                "Allow external providers in Settings first."
            )
        self._provider = provider
        self._model = model
        self._options = options
        self._journal = journal
        self._check_stop = check_stop
        self._on_progress = on_progress

    @property
    def options(self) -> RunOptions:
        return self._options

    def ask(self, prompt: Prompt) -> tuple[Completion, ModelCall]:
        """Get an answer and its record. The caller stores the record once it has judged it."""
        asked = self._check_budget()
        request = CompletionRequest(
            model=self._model,
            system=prompt.system,
            messages=prompt.messages,
            schema=prompt.schema,
            # A rejected answer is retried with more variety, or the model repeats its mistake.
            temperature=min(self._options.temperature + 0.15 * (prompt.attempt - 1), 1.0),
            max_output_tokens=prompt.max_output_tokens,
            context_window=self._options.context_window,
            reasoning=self._options.reasoning,
            # Always a new one: when a task starts again, the same question needs another answer.
            seed=asked + 1,
        )
        completion = self._complete(request, prompt)
        call = self._record(prompt, status="ok")
        call.model = completion.model  # a hosted service may answer with another one
        call.response = completion.text
        call.prompt_tokens = completion.prompt_tokens
        call.completion_tokens = completion.completion_tokens
        call.duration_ms = completion.duration_ms
        return completion, call

    def store(self, call: ModelCall, issues: list[str]) -> None:
        call.status = "rejected" if issues else "ok"
        call.issues = issues
        self._journal.model_call(call)

    def _complete(self, request: CompletionRequest, prompt: Prompt) -> Completion:
        for remaining in reversed(range(_PROVIDER_RETRIES)):
            try:
                return self._complete_once(request, prompt)
            except LLMError as error:
                call = self._record(prompt, status="error")
                call.issues = [str(error)]
                self._journal.model_call(call)
                if not error.retryable or remaining == 0:
                    raise
                self._journal.event(
                    "model", f"{error}. Trying again", level="warning", agent=prompt.agent
                )
                self._pause()
        raise AssertionError  # the loop always returns or raises

    def _complete_once(self, request: CompletionRequest, prompt: Prompt) -> Completion:
        """Run the request in its own thread, so that a stop does not wait for the next token."""
        if self._provider.is_external:
            return self._supervise(request, prompt)
        while not _local_model.acquire(timeout=_POLL_SECONDS):
            self._check_stop()
        try:
            return self._supervise(request, prompt)
        finally:
            _local_model.release()

    def _supervise(self, request: CompletionRequest, prompt: Prompt) -> Completion:
        result: list[Completion] = []
        failure: list[BaseException] = []
        abandoned = threading.Event()
        finished = threading.Event()
        chunks = 0

        def check() -> None:
            if abandoned.is_set():
                raise LLMError("The request was abandoned")

        def count(number: int) -> None:
            nonlocal chunks
            chunks = number

        def work() -> None:
            try:
                result.append(self._provider.complete(request, check_stop=check, on_progress=count))
            except BaseException as error:
                failure.append(error)
            finally:
                finished.set()

        threading.Thread(target=work, daemon=True, name=f"model-{prompt.agent}").start()
        reported = time.monotonic()
        try:
            while not finished.wait(_POLL_SECONDS):
                self._check_stop()
                if self._on_progress and time.monotonic() - reported >= _PROGRESS_SECONDS:
                    reported = time.monotonic()
                    self._on_progress(prompt.agent, prompt.purpose, chunks)
        except BaseException:
            abandoned.set()
            raise
        if failure:
            raise failure[0]
        return result[0]

    def _pause(self) -> None:
        deadline = time.monotonic() + _RETRY_PAUSE_SECONDS
        while time.monotonic() < deadline:
            self._check_stop()
            time.sleep(_POLL_SECONDS)

    def _check_budget(self) -> int:
        """Stop if the run cannot afford another question. Return how many it has asked."""
        self._check_stop()
        calls, tokens = self._journal.model_usage()
        limits = self._options.limits
        if calls >= limits.model_calls:
            raise LimitExceededError(
                "model_calls", f"The run used all its {limits.model_calls} model calls"
            )
        if tokens >= limits.tokens:
            raise LimitExceededError("tokens", f"The run used all its {limits.tokens} tokens")
        return calls

    def _record(self, prompt: Prompt, *, status: str) -> ModelCall:
        return ModelCall(
            task_id=prompt.task_id,
            agent=prompt.agent,
            purpose=prompt.purpose,
            provider=self._provider.name,
            model=self._model,
            attempt=prompt.attempt,
            system=prompt.system,
            messages=[{"role": m.role, "content": m.content} for m in prompt.messages],
            status=status,
        )
