"""Every provider against a simulated server: what it sends, what it understands, how it fails."""

import socket
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from pydantic import BaseModel, Field

from ai_factory.config import Settings
from ai_factory.domain.errors import LLMError
from ai_factory.llm.anthropic import AnthropicProvider
from ai_factory.llm.base import ChatMessage, CompletionRequest, LLMProvider, portable_schema
from ai_factory.llm.ollama import OllamaProvider
from ai_factory.llm.openai_compatible import OpenAICompatibleProvider
from ai_factory.llm.registry import create_provider
from tests.support.model_server import ModelServer, events, lines, running_model_server


class Answer(BaseModel):
    title: str = Field(max_length=80, description="Name of it")
    amount: float = Field(ge=0)


REQUEST = CompletionRequest(
    model="small-model",
    system="You are helpful.",
    messages=(
        ChatMessage("user", "Hello"),
        ChatMessage("assistant", "Hi"),
        ChatMessage("user", "?"),
    ),
    schema=Answer.model_json_schema(),
    temperature=0.3,
    max_output_tokens=500,
    context_window=8192,
    seed=7,
)


@pytest.fixture
def server() -> Iterator[ModelServer]:
    with running_model_server() as state:
        yield state


def unused_address() -> str:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{probe.getsockname()[1]}"


def ask(provider: LLMProvider, request: CompletionRequest = REQUEST) -> Any:
    return provider.complete(request, check_stop=lambda: None)


def refusal(provider: LLMProvider) -> LLMError:
    with pytest.raises(LLMError) as caught:
        ask(provider)
    return caught.value


def test_limits_leave_the_schema_and_field_names_stay() -> None:
    schema = portable_schema(Answer.model_json_schema())
    assert schema["properties"] == {
        "title": {"description": "Name of it", "type": "string"},
        "amount": {"type": "number"},
    }
    assert schema["required"] == ["title", "amount"]


# --------------------------------------------------------------------------------------------------
# Ollama
# --------------------------------------------------------------------------------------------------

OLLAMA_END = {"done": True, "done_reason": "stop", "prompt_eval_count": 40, "eval_count": 9}


def test_ollama_streams_an_answer(server: ModelServer) -> None:
    server.will_answer(
        lines(
            {"message": {"content": "", "thinking": "Let me see"}},
            {"message": {"content": '{"a__title": '}},
            {"message": {"content": '"Lunch"}'}},
            {"message": {"content": ""}, **OLLAMA_END},
        )
    )
    progress: list[int] = []
    completion = OllamaProvider(server.url).complete(
        REQUEST, check_stop=lambda: None, on_progress=progress.append
    )
    assert completion.text == '{"title": "Lunch"}'
    assert completion.reasoning == "Let me see"
    assert (completion.prompt_tokens, completion.completion_tokens) == (40, 9)
    assert (completion.provider, completion.model) == ("ollama", "small-model")
    assert not completion.truncated
    assert progress == [1, 2, 3, 4]

    sent = server.received[0]
    assert (sent.method, sent.path) == ("POST", "/api/chat")
    assert [m["role"] for m in sent.body["messages"]] == ["system", "user", "assistant", "user"]
    assert sent.body["think"] is False
    assert sent.body["options"] == {
        "temperature": 0.3,
        "num_ctx": 8192,
        "num_predict": 500,
        "seed": 7,
    }


def test_ollama_keeps_the_order_of_the_fields(server: ModelServer) -> None:
    """Its grammar sorts them, and a result cannot be written before the reasons for it."""

    class Sorted(BaseModel):
        amount: float
        title: str

    class Step(BaseModel):
        operation: str
        values: list[Sorted]
        expected: int

    said = '{"a__operation": "a__b", "b__values": [{"amount": 1, "title": "x"}], "c__expected": 1}'
    server.will_answer(lines({"message": {"content": said}, **OLLAMA_END}))
    request = replace(REQUEST, schema=Step.model_json_schema())
    answer = Step.model_validate_json(ask(OllamaProvider(server.url), request).text)
    assert (answer.operation, answer.expected) == ("a__b", 1)
    wire = server.received[0].body["format"]
    assert list(wire["properties"]) == ["a__operation", "b__values", "c__expected"]
    assert wire["required"] == ["a__operation", "b__values", "c__expected"]
    assert list(wire["$defs"]["Sorted"]["properties"]) == ["amount", "title"]


def test_an_answer_that_was_cut_says_so(server: ModelServer) -> None:
    server.will_answer(
        lines({"message": {"content": "Once"}, **OLLAMA_END, "done_reason": "length"})
    )
    assert ask(OllamaProvider(server.url)).truncated


@pytest.mark.parametrize(
    ("status", "body", "message", "retryable"),
    [
        (404, {"error": "model not found"}, "ollama pull small-model", False),
        (400, {"error": "bad options"}, "answered 400: bad options", False),
        (500, "it broke", "answered 500: it broke", True),
        (200, lines({"error": "out of memory"}), "out of memory", True),
        (200, lines({"message": {"content": "Once"}}), "before finishing", True),
        (200, "<html>\n", "not JSON", True),
        (200, "[1]\n", "unexpected answer", True),
    ],
)
def test_ollama_explains_its_failures(
    server: ModelServer, status: int, body: object, message: str, retryable: bool
) -> None:
    server.will_answer(body, status=status)
    error = refusal(OllamaProvider(server.url))
    assert message in str(error)
    assert error.retryable is retryable


def test_without_ollama_the_message_says_how_to_start_it() -> None:
    provider = OllamaProvider(unused_address())
    error = refusal(provider)
    assert "ollama serve" in str(error)
    assert not error.retryable
    status = provider.status()
    assert not status.available
    assert "ollama serve" in status.detail


def test_a_stop_abandons_the_answer(server: ModelServer) -> None:
    class Stopped(Exception):  # noqa: N818 - what a cancelled run raises is not an error
        pass

    def stop() -> None:
        raise Stopped

    server.will_answer(lines({"message": {"content": "Once"}}, OLLAMA_END))
    with pytest.raises(Stopped):
        OllamaProvider(server.url).complete(REQUEST, check_stop=stop)


def test_ollama_lists_its_models(server: ModelServer) -> None:
    details = {"parameter_size": "9.0B", "quantization_level": "Q4_K_M"}
    server.will_answer({"models": [{"name": "small:9b", "size": 6_600, "details": details}]})
    server.will_answer({"models": []})
    provider = OllamaProvider(server.url)
    full, empty = provider.status(), provider.status()
    assert (full.available, full.detail) == (True, "1 model")
    assert (full.models[0].name, full.models[0].detail) == ("small:9b", "9.0B Q4_K_M")
    assert (empty.available, empty.detail) == (False, "Ollama is running but has no models.")


# --------------------------------------------------------------------------------------------------
# Servers that speak the protocol of OpenAI
# --------------------------------------------------------------------------------------------------


def delta(text: str = "", finish: str | None = None) -> dict[str, Any]:
    return {"choices": [{"delta": {"content": text}, "finish_reason": finish}]}


def test_openai_compatible_streams_an_answer(server: ModelServer) -> None:
    usage = {"choices": [], "usage": {"prompt_tokens": 31, "completion_tokens": 4}}
    server.will_answer(
        events([delta('{"title"'), delta(': "Lunch"}'), delta(finish="stop"), usage], end="[DONE]")
    )
    completion = ask(OpenAICompatibleProvider(f"{server.url}/v1/", "secret-key"))
    assert completion.text == '{"title": "Lunch"}'
    assert (completion.prompt_tokens, completion.completion_tokens) == (31, 4)
    assert not completion.truncated

    sent = server.received[0]
    assert sent.path == "/v1/chat/completions"
    assert sent.headers["authorization"] == "Bearer secret-key"
    assert (sent.body["max_tokens"], sent.body["seed"]) == (500, 7)
    wanted = sent.body["response_format"]["json_schema"]
    assert wanted["strict"] is True
    assert wanted["schema"] == portable_schema(Answer.model_json_schema())


def test_a_local_server_needs_no_key(server: ModelServer) -> None:
    server.will_answer({"data": [{"id": "local-model"}, {"id": "other"}]})
    status = OpenAICompatibleProvider(server.url).status()
    assert "authorization" not in server.received[0].headers
    assert (status.available, status.detail) == (True, "2 models")


@pytest.mark.parametrize(
    ("status", "body", "message", "retryable"),
    [
        (401, {"error": "bad key"}, "answered 401", False),
        (429, {"error": "slow down"}, "answered 429", True),
        (503, "busy", "answered 503", True),
        (200, events([delta("Once")]), "before finishing", True),
        (200, "data: {cut\n\n", "not JSON", True),
    ],
)
def test_openai_compatible_explains_its_failures(
    server: ModelServer, status: int, body: object, message: str, retryable: bool
) -> None:
    server.will_answer(body, status=status)
    error = refusal(OpenAICompatibleProvider(server.url))
    assert message in str(error)
    assert error.retryable is retryable


@pytest.mark.parametrize(
    ("address", "external"),
    [
        ("http://localhost:1234/v1", False),
        ("http://127.0.0.1:8080", False),
        ("http://[::1]:8080", False),
        ("http://192.168.1.20:8080", True),
        ("https://api.example.com/v1", True),
        ("http://localhost.example.com", True),
        ("http://127.0.0.1@example.com", True),
    ],
)
def test_the_address_decides_what_is_external(address: str, external: bool) -> None:
    assert OpenAICompatibleProvider(address).is_external is external


# --------------------------------------------------------------------------------------------------
# Claude
# --------------------------------------------------------------------------------------------------


def claude(server: ModelServer) -> AnthropicProvider:
    anthropic = pytest.importorskip("anthropic")
    client = anthropic.Anthropic(api_key="not-a-real-key", base_url=server.url, max_retries=0)
    return AnthropicProvider(client=client)


def claude_answer(text: str = "", stop_reason: str = "end_turn") -> str:
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 25, "output_tokens": 1},
    }
    chunks: list[dict[str, Any]] = [{"type": "message_start", "message": message}]
    if text:
        block = {"type": "text", "text": ""}
        chunks += [
            {"type": "content_block_start", "index": 0, "content_block": block},
            *(
                {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {"type": "text_delta", "text": part},
                }
                for part in (text[:5], text[5:])
            ),
            {"type": "content_block_stop", "index": 0},
        ]
    end = {"stop_reason": stop_reason, "stop_sequence": None}
    chunks += [
        {"type": "message_delta", "delta": end, "usage": {"output_tokens": 12}},
        {"type": "message_stop"},
    ]
    return events(chunks, named=True)


def test_claude_streams_an_answer(server: ModelServer) -> None:
    server.will_answer(claude_answer('{"title": "Lunch"}'))
    completion = ask(claude(server))
    assert completion.text == '{"title": "Lunch"}'
    assert completion.model == "claude-opus-5-6"
    assert (completion.prompt_tokens, completion.completion_tokens) == (25, 12)

    sent = server.received[0]
    assert sent.path.startswith("/v1/messages")
    assert sent.body["system"] == "You are helpful."
    assert sent.body["output_config"]["format"]["schema"] == portable_schema(
        Answer.model_json_schema()
    )
    assert sent.body["fallbacks"] == "default"
    assert "server-side-fallback" in sent.headers["anthropic-beta"]
    assert not {"temperature", "top_p", "seed"} & sent.body.keys()


def test_claude_says_when_the_answer_was_cut(server: ModelServer) -> None:
    server.will_answer(claude_answer("Once upon", stop_reason="max_tokens"))
    assert ask(claude(server)).truncated


@pytest.mark.parametrize(
    ("status", "body", "message", "retryable"),
    [
        (200, claude_answer(stop_reason="refusal"), "(refusal)", False),
        (200, claude_answer("{", "schema_enforcement_failed"), "schema_enforcement_failed", True),
        (401, {"error": {"type": "authentication_error", "message": "bad key"}}, "401", False),
        (529, {"error": {"type": "overloaded_error", "message": "busy"}}, "529", True),
        (429, {"error": {"type": "rate_limit_error", "message": "slow"}}, "not reachable", True),
    ],
)
def test_claude_explains_its_failures(
    server: ModelServer, status: int, body: object, message: str, retryable: bool
) -> None:
    server.will_answer(body, status=status)
    error = refusal(claude(server))
    assert message in str(error)
    assert error.retryable is retryable


def test_claude_is_not_contacted_to_know_its_status(server: ModelServer) -> None:
    status = claude(server).status()
    assert status.available
    assert "claude-opus-5-6" in [model.name for model in status.models]
    assert not server.received


# --------------------------------------------------------------------------------------------------


def test_providers_are_chosen_by_name(settings: Settings) -> None:
    names = [create_provider(name, settings).name for name in ("ollama", "openai", "anthropic")]
    assert names == ["ollama", "openai-compatible", "anthropic"]
    assert not create_provider("ollama", settings).is_external
    assert create_provider("anthropic", settings).is_external
