import json
import threading
import time

import pytest
from pydantic import BaseModel, Field
from sqlalchemy import select

from ai_factory.agents.answers import (
    Question,
    _with_choices,
    ask_code,
    ask_structured,
    extract_code,
    outline,
)
from ai_factory.agents.gateway import ModelGateway, Prompt
from ai_factory.agents.profiles import AgentRole
from ai_factory.domain.errors import (
    AgentOutputError,
    LimitExceededError,
    LLMError,
    PermissionDeniedError,
    RunCancelledError,
)
from ai_factory.domain.requirements import Sentence
from ai_factory.llm.base import ChatMessage, Completion, CompletionRequest, portable_schema
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import ModelCall
from ai_factory.preferences import Limits, RunOptions
from ai_factory.quality.scenarios import AcceptanceDraft
from tests.support.fakes import ScriptedProvider
from tests.support.records import add_run


class Colour(BaseModel):
    name: str = Field(min_length=3)
    warm: bool


QUESTION = Question(AgentRole.ARCHITECT, "Choose a colour", "You choose.", "Which colour?")
GOOD = json.dumps({"name": "red", "warm": True})


def gateway(
    journal: RunJournal, provider: ScriptedProvider, limits: Limits | None = None, **options: object
) -> ModelGateway:
    return ModelGateway(
        provider,
        "scripted-model",
        RunOptions(limits=limits or Limits()),
        journal,
        check_stop=options.get("check_stop", lambda: None),  # type: ignore[arg-type]
        external_allowed=bool(options.get("external_allowed")),
    )


@pytest.fixture
def journal(database: Database) -> RunJournal:
    return add_run(database)


def calls(database: Database) -> list[ModelCall]:
    with database.read() as session:
        return list(session.scalars(select(ModelCall).order_by(ModelCall.id)))


def test_a_valid_answer_is_accepted_and_recorded(journal: RunJournal, database: Database) -> None:
    provider = ScriptedProvider([GOOD])
    answer = ask_structured(gateway(journal, provider), QUESTION, Colour)
    assert answer == Colour(name="red", warm=True)
    [call] = calls(database)
    assert (call.status, call.agent, call.prompt_tokens) == ("ok", "architect", 100)
    assert "Which colour?" in call.messages[0]["content"]
    assert call.response == GOOD


def test_problems_are_sent_back_until_they_are_solved(
    journal: RunJournal, database: Database
) -> None:
    provider = ScriptedProvider(["not json", '{"name": "x", "warm": true}', GOOD])
    ask_structured(gateway(journal, provider), QUESTION, Colour)
    second, third = provider.requests[1:]
    assert "Invalid JSON" in second.messages[-1].content
    assert "name: String should have at least 3 characters" in third.messages[-1].content
    # Only the last mistake is shown: question, rejected answer, correction.
    assert [m.role for m in third.messages] == ["user", "assistant", "user"]
    assert third.temperature > provider.requests[0].temperature
    assert [call.status for call in calls(database)] == ["rejected", "rejected", "ok"]


def test_asking_the_same_again_is_not_repeating_the_answer(journal: RunJournal) -> None:
    provider = ScriptedProvider([GOOD, GOOD])
    model = gateway(journal, provider)
    ask_structured(model, QUESTION, Colour)
    ask_structured(model, QUESTION, Colour)
    first, second = provider.requests
    assert first.messages == second.messages
    assert first.seed != second.seed


def test_meaning_is_checked_too(journal: RunJournal) -> None:
    provider = ScriptedProvider([GOOD, '{"name": "blue", "warm": false}'])
    answer = ask_structured(
        gateway(journal, provider),
        QUESTION,
        Colour,
        lambda colour: [] if not colour.warm else ["It must be a cold colour"],
    )
    assert answer.name == "blue"
    assert "It must be a cold colour" in provider.requests[1].messages[-1].content


def test_an_answer_cut_off_by_the_limit_is_never_accepted(journal: RunJournal) -> None:
    provider = ScriptedProvider(["```python\nx = 1\n```[cut]", "```python\nx = 2\n```"])
    assert ask_code(gateway(journal, provider), QUESTION, lambda _: []) == "x = 2\n"
    # It is not shown to the model again: it would go on with it.
    [asked_again] = provider.requests[1].messages
    assert asked_again.content.startswith("Which colour?")
    assert "never ended" in asked_again.content
    assert "x = 1" not in asked_again.content


def test_giving_up_keeps_the_reasons(journal: RunJournal) -> None:
    provider = ScriptedProvider(["no code here"] * 9)
    with pytest.raises(AgentOutputError) as failure:
        ask_code(gateway(journal, provider, Limits(attempts_per_answer=2)), QUESTION, lambda _: [])
    assert len(provider.requests) == 2
    assert "no code block" in failure.value.issues[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Here it is:\n```python\nx = 1\n```\nDone.", "x = 1\n"),
        ("```\nshort\n```\n\n```tsx\nconst longer = 1;\n```", "const longer = 1;\n"),
        ("<think>```python\nwrong = 1\n```</think>\n```python\nx = 1\n```", "x = 1\n"),
        ('"""Module."""\n\nx = 1\n```', '"""Module."""\n\nx = 1\n'),
        ("I cannot do that.", None),
    ],
)
def test_code_extraction(text: str, expected: str | None) -> None:
    assert extract_code(text) == expected


def test_the_only_valid_values_travel_in_the_schema() -> None:
    """Seen in a real run: "FR-1" where the identifier of a criterion was expected."""
    draft = portable_schema(AcceptanceDraft.model_json_schema())
    choices = {"criterion": ["AC-1.1"], "tests": ["Books: opens"], "title": []}
    schema = _with_choices(draft, {**choices, "ManualCheckDraft.criterion": ["AC-1.2"]})
    evidence = schema["$defs"]["InterfaceEvidenceDraft"]["properties"]
    assert evidence["criterion"] == {"type": "string", "enum": ["AC-1.1"]}
    assert evidence["tests"]["items"] == {"type": "string", "enum": ["Books: opens"]}
    assert evidence["tests"]["maxItems"] == 4
    assert schema["$defs"]["ScenarioDraft"]["properties"]["title"] == {"type": "string"}
    assert schema["$defs"]["ManualCheckDraft"]["properties"]["criterion"]["enum"] == ["AC-1.2"]
    assert draft == portable_schema(AcceptanceDraft.model_json_schema())


def test_the_shape_is_described_compactly() -> None:
    assert outline(Colour) == '{\n  "name": string\n  "warm": boolean\n}'


@pytest.mark.parametrize(
    ("limits", "name"),
    [(Limits(model_calls=20), "model_calls"), (Limits(tokens=50_000), "tokens")],
)
def test_budgets_stop_the_run(
    journal: RunJournal, database: Database, limits: Limits, name: str
) -> None:
    with database.write() as session:
        session.add_all(
            ModelCall(
                run_id=journal.run_id, agent="architect", purpose="", provider="", model="",
                system="", status="ok", prompt_tokens=2500, completion_tokens=0,
            )
            for _ in range(20)
        )  # fmt: skip
    provider = ScriptedProvider([GOOD])
    with pytest.raises(LimitExceededError) as failure:
        ask_structured(gateway(journal, provider, limits), QUESTION, Colour)
    assert failure.value.limit == name
    assert provider.requests == []


def test_temporary_failures_are_retried(
    journal: RunJournal, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("ai_factory.agents.gateway._RETRY_PAUSE_SECONDS", 0)
    provider = ScriptedProvider([LLMError("busy", retryable=True), GOOD])
    ask_structured(gateway(journal, provider), QUESTION, Colour)
    assert [call.status for call in calls(database)] == ["error", "ok"]


def test_permanent_failures_are_not_retried(journal: RunJournal) -> None:
    provider = ScriptedProvider([LLMError("no such model"), GOOD])
    with pytest.raises(LLMError, match="no such model"):
        ask_structured(gateway(journal, provider), QUESTION, Colour)
    assert len(provider.requests) == 1


def test_external_providers_need_permission(journal: RunJournal) -> None:
    provider = ScriptedProvider([GOOD], external=True)
    with pytest.raises(PermissionDeniedError, match="outside this machine"):
        gateway(journal, provider)
    ask_structured(gateway(journal, provider, external_allowed=True), QUESTION, Colour)


def test_cancelling_does_not_wait_for_the_model(journal: RunJournal) -> None:
    released = threading.Event()

    class SlowProvider(ScriptedProvider):
        def complete(self, request: CompletionRequest, **_: object) -> Completion:
            released.wait(10)
            raise LLMError("too late")

    cancelled_at = time.monotonic() + 0.3

    def check_stop() -> None:
        if time.monotonic() > cancelled_at:
            raise RunCancelledError

    prompt = Prompt("architect", "x", "", (ChatMessage("user", "x"),))
    started = time.monotonic()
    with pytest.raises(RunCancelledError):
        gateway(journal, SlowProvider([]), check_stop=check_stop).ask(prompt)
    assert time.monotonic() - started < 2
    released.set()


def test_a_text_that_is_too_long_is_cut_and_not_rejected() -> None:
    class Note(BaseModel):
        text: Sentence

    long = "The chart has no figures that a request can check, so somebody has to look at it. " * 5
    text = Note(text=long).text
    assert len(text) <= 300
    assert text.endswith("…")
    assert long.startswith(text[:-1])
    assert Note(text="  Short enough.  ").text == "Short enough."
