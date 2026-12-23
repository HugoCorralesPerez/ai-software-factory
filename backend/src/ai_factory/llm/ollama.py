"""Local models served by Ollama (https://ollama.com). The default provider: nothing leaves the Mac.

Uses the native ``/api/chat`` endpoint instead of the OpenAI-compatible one because it exposes the
context window, the reasoning switch, grammar-constrained output and real token counts.
"""

import re
import time
from string import ascii_lowercase
from typing import Any

import httpx2

from ai_factory.domain.errors import LLMError
from ai_factory.llm.base import (
    Completion,
    CompletionRequest,
    ModelInfo,
    ProgressCallback,
    ProviderStatus,
    StopCheck,
    portable_schema,
    read_chunk,
)


class OllamaProvider:
    name = "ollama"
    is_external = False

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        *,
        first_token_timeout: float = 600.0,
        client: httpx2.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        # The read timeout applies between chunks. The first one includes loading the model and
        # evaluating the prompt, which can take minutes on a laptop.
        self._client = client or httpx2.Client(
            timeout=httpx2.Timeout(first_token_timeout, connect=5.0)
        )

    def complete(
        self,
        request: CompletionRequest,
        *,
        check_stop: StopCheck,
        on_progress: ProgressCallback | None = None,
    ) -> Completion:
        started = time.monotonic()
        text: list[str] = []
        reasoning: list[str] = []
        final: dict[str, Any] = {}
        try:
            with self._client.stream(
                "POST", f"{self._base_url}/api/chat", json=self._payload(request)
            ) as response:
                if response.status_code >= 400:
                    response.read()
                    raise self._error(response, request.model)
                for count, line in enumerate(response.iter_lines(), start=1):
                    check_stop()
                    if not line:
                        continue
                    chunk = read_chunk(line)
                    if "error" in chunk:
                        raise LLMError(f"Ollama: {chunk['error']}", retryable=True)
                    message = chunk.get("message", {})
                    text.append(message.get("content") or "")
                    reasoning.append(message.get("thinking") or "")
                    if on_progress is not None:
                        on_progress(count)
                    if chunk.get("done"):
                        final = chunk
        except httpx2.ConnectError as error:
            raise LLMError(
                f"Ollama is not reachable at {self._base_url}. Start it with 'ollama serve'."
            ) from error
        except httpx2.TimeoutException as error:
            raise LLMError("Ollama stopped answering", retryable=True) from error
        except httpx2.HTTPError as error:
            raise LLMError(f"Connection to Ollama failed: {error}", retryable=True) from error
        if not final:
            raise LLMError("Ollama closed the stream before finishing", retryable=True)
        return Completion(
            text=_plain_names("".join(text)) if request.schema is not None else "".join(text),
            reasoning="".join(reasoning),
            model=request.model,
            provider=self.name,
            prompt_tokens=int(final.get("prompt_eval_count") or 0),
            completion_tokens=int(final.get("eval_count") or 0),
            duration_ms=int((time.monotonic() - started) * 1000),
            truncated=final.get("done_reason") == "length",
        )

    def status(self) -> ProviderStatus:
        try:
            response = self._client.get(f"{self._base_url}/api/tags", timeout=3.0)
            response.raise_for_status()
            models = [
                ModelInfo(
                    name=item["name"],
                    size_bytes=item.get("size"),
                    detail=" ".join(
                        str(value)
                        for value in (
                            item.get("details", {}).get("parameter_size"),
                            item.get("details", {}).get("quantization_level"),
                        )
                        if value
                    ),
                )
                for item in response.json().get("models", [])
            ]
        except (httpx2.HTTPError, ValueError, KeyError):
            return ProviderStatus(
                available=False,
                detail=f"No Ollama server at {self._base_url}. Start it with 'ollama serve'.",
            )
        if not models:
            return ProviderStatus(available=False, detail="Ollama is running but has no models.")
        return ProviderStatus.serving(models)

    @staticmethod
    def _payload(request: CompletionRequest) -> dict[str, Any]:
        options: dict[str, Any] = {
            "temperature": request.temperature,
            "num_ctx": request.context_window,
            "num_predict": request.max_output_tokens,
        }
        if request.seed is not None:
            options["seed"] = request.seed
        payload: dict[str, Any] = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                *({"role": m.role, "content": m.content} for m in request.messages),
            ],
            "stream": True,
            "think": request.reasoning,
            "options": options,
            "keep_alive": "15m",
        }
        if request.schema is not None:
            payload["format"] = _in_order(portable_schema(request.schema))
        return payload

    @staticmethod
    def _error(response: httpx2.Response, model: str) -> LLMError:
        try:
            detail = str(response.json().get("error", ""))
        except ValueError:
            detail = response.text[:300]
        if response.status_code == httpx2.codes.NOT_FOUND:
            return LLMError(f"Model '{model}' is not installed. Run 'ollama pull {model}'.")
        return LLMError(
            f"Ollama answered {response.status_code}: {detail}",
            retryable=response.status_code >= 500,
        )


# The order of the fields --------------------------------------------------------------------------
#
# The grammar of Ollama makes a model write the fields of an object in alphabetical order. The order
# is part of the question: a model asked for "operation, values, expected status" had to give the
# expected status first, before it had decided what to call. So the names travel with a letter in
# front that keeps them in their order, and the answer comes back without it.

_MARKED = re.compile(r'"[a-z]__(\w+)"(\s*:)')


def _in_order(schema: Any) -> Any:
    if isinstance(schema, list):
        return [_in_order(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    names = schema.get("properties")
    if not isinstance(names, dict):
        return {key: _in_order(value) for key, value in schema.items()}
    marked = {name: name for name in names}
    if list(names) != sorted(names) and len(names) <= len(ascii_lowercase):
        marked = {n: f"{letter}__{n}" for letter, n in zip(ascii_lowercase, names, strict=False)}
    return {
        **{key: _in_order(value) for key, value in schema.items() if key != "properties"},
        "properties": {marked[name]: _in_order(value) for name, value in names.items()},
        **({"required": [marked[n] for n in schema["required"]]} if "required" in schema else {}),
    }


def _plain_names(text: str) -> str:
    return _MARKED.sub(r'"\1"\2', text)
