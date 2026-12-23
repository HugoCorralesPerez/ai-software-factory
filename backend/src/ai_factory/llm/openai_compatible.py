"""Any server that speaks the OpenAI chat completions protocol.

Covers local runtimes (llama.cpp, LM Studio, vLLM) and hosted services. Whether it counts as
external is decided by the address, not by the user's word for it.
"""

import ipaddress
import json
import time
from typing import Any
from urllib.parse import urlsplit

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
)


class OpenAICompatibleProvider:
    name = "openai-compatible"

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        *,
        client: httpx2.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = client or httpx2.Client(timeout=httpx2.Timeout(600.0, connect=5.0))
        self._client.headers.update(headers)

    @property
    def is_external(self) -> bool:
        return not is_loopback(self._base_url)

    def complete(
        self,
        request: CompletionRequest,
        *,
        check_stop: StopCheck,
        on_progress: ProgressCallback | None = None,
    ) -> Completion:
        started = time.monotonic()
        text: list[str] = []
        usage: dict[str, Any] = {}
        finish_reason: str | None = None
        try:
            with self._client.stream(
                "POST", f"{self._base_url}/chat/completions", json=self._payload(request)
            ) as response:
                if response.status_code >= 400:
                    response.read()
                    raise LLMError(
                        f"Model server answered {response.status_code}: {response.text[:300]}",
                        retryable=response.status_code in {408, 429} or response.status_code >= 500,
                    )
                for count, line in enumerate(response.iter_lines(), start=1):
                    check_stop()
                    if not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    usage = chunk.get("usage") or usage
                    for choice in chunk.get("choices", []):
                        text.append(choice.get("delta", {}).get("content") or "")
                        finish_reason = choice.get("finish_reason") or finish_reason
                    if on_progress is not None:
                        on_progress(count)
        except httpx2.ConnectError as error:
            raise LLMError(f"No model server at {self._base_url}") from error
        except httpx2.HTTPError as error:
            raise LLMError(f"Connection to the model failed: {error}", retryable=True) from error
        if finish_reason is None:
            raise LLMError("The model server closed the stream before finishing", retryable=True)
        return Completion(
            text="".join(text),
            model=request.model,
            provider=self.name,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            duration_ms=int((time.monotonic() - started) * 1000),
            truncated=finish_reason == "length",
        )

    def status(self) -> ProviderStatus:
        try:
            response = self._client.get(f"{self._base_url}/models", timeout=5.0)
            response.raise_for_status()
            models = [ModelInfo(name=item["id"]) for item in response.json().get("data", [])]
        except (httpx2.HTTPError, ValueError, KeyError) as error:
            return ProviderStatus(
                available=False, detail=f"{self._base_url} did not answer: {type(error).__name__}"
            )
        return ProviderStatus(available=bool(models), detail=f"{len(models)} models", models=models)

    @staticmethod
    def _payload(request: CompletionRequest) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                *({"role": m.role, "content": m.content} for m in request.messages),
            ],
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if request.seed is not None:
            payload["seed"] = request.seed
        if request.schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "result",
                    "strict": True,
                    "schema": portable_schema(request.schema),
                },
            }
        return payload


def is_loopback(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
