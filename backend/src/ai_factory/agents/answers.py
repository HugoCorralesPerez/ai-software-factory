"""Turn free-form model output into something the platform can rely on.

Both kinds of answer follow the same loop: ask, check, and if a check fails show the model exactly
what was wrong. Only the last rejected answer is kept in the conversation. Small models do worse,
not better, when the prompt fills up with their own mistakes.
"""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from ai_factory.agents.gateway import ModelGateway, Prompt
from ai_factory.agents.profiles import AgentRole
from ai_factory.domain.errors import AgentOutputError
from ai_factory.llm.base import ChatMessage, portable_schema

MAX_REPORTED_ISSUES = 12
_FENCE = re.compile(r"^```[\w+-]*[ \t]*\n(.*?)^```[ \t]*$", re.DOTALL | re.MULTILINE)
_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)


@dataclass(frozen=True)
class Question:
    agent: AgentRole
    purpose: str
    system: str
    prompt: str
    max_output_tokens: int = 4096
    task_id: str | None = None


def ask_structured[T: BaseModel](
    gateway: ModelGateway,
    question: Question,
    model: type[T],
    review: Callable[[T], list[str]] = lambda _: [],
    choices: Mapping[str, Sequence[str]] | None = None,
) -> T:
    """An answer that is valid JSON, matches ``model`` and passes ``review``.

    ``choices`` are the only values that some fields may have in this question, by ``field`` or by
    ``Model.field``. They travel in the schema, so a model that follows it cannot write anything
    else.
    """
    schema = _with_choices(portable_schema(model.model_json_schema()), choices or {})
    answers: list[T] = []

    def check(text: str) -> list[str]:
        try:
            value = model.model_validate_json(_json_text(text))
        except ValidationError as error:
            return _validation_issues(error)
        answers.append(value)
        return review(value)

    asked = Question(
        agent=question.agent,
        purpose=question.purpose,
        system=question.system,
        prompt=(
            f"{question.prompt}\n\nAnswer with JSON of this shape, in a single line without "
            f"indentation:\n{outline(model)}"
        ),
        max_output_tokens=question.max_output_tokens,
        task_id=question.task_id,
    )
    try:
        _converse(
            gateway, asked, check, schema=schema, correction="Answer again with the full JSON."
        )
    except AgentOutputError as error:
        error.last_answer = answers[-1] if answers else None
        raise
    return answers[-1]


def _with_choices(node: Any, choices: Mapping[str, Sequence[str]]) -> Any:
    if isinstance(node, list):
        return [_with_choices(item, choices) for item in node]
    if not isinstance(node, dict):
        return node
    changed = {
        key: {name: _with_choices(value[name], _choices_of(name, choices)) for name in value}
        if key == "$defs"
        else _with_choices(value, choices)
        for key, value in node.items()
    }
    properties = changed.get("properties")
    if isinstance(properties, dict):
        for name in properties.keys() & {name for name, values in choices.items() if values}:
            only = {"type": "string", "enum": list(choices[name])}
            is_list = properties[name].get("type") == "array"
            properties[name] = {**properties[name], "items": only} if is_list else only
    return changed


def _choices_of(model: str, choices: Mapping[str, Sequence[str]]) -> dict[str, Sequence[str]]:
    own = {k.partition(".")[2]: v for k, v in choices.items() if k.startswith(f"{model}.") and v}
    return {**choices, **own}


def ask_code(gateway: ModelGateway, question: Question, check: Callable[[str], list[str]]) -> str:
    """The complete content of one file that passes ``check``."""
    accepted: list[str] = []

    def check_text(text: str) -> list[str]:
        code = extract_code(text)
        if code is None:
            return ["The answer has no code block. Put the whole file in one fenced code block."]
        issues = check(code)
        if not issues:
            accepted.append(code)
        return issues

    _converse(
        gateway,
        question,
        check_text,
        correction="Answer with the complete corrected file in one fenced code block.",
    )
    return accepted[-1]


_BRIEFLY = "Answer directly and briefly. A previous answer was too long and never ended."


def _converse(
    gateway: ModelGateway,
    question: Question,
    check: Callable[[str], list[str]],
    *,
    correction: str,
    schema: dict[str, Any] | None = None,
) -> None:
    asked = ChatMessage("user", question.prompt)
    messages: tuple[ChatMessage, ...] = (asked,)
    issues: list[str] = []
    for attempt in range(1, gateway.options.limits.attempts_per_answer + 1):
        completion, call = gateway.ask(
            Prompt(
                agent=question.agent,
                purpose=question.purpose,
                system=question.system,
                messages=messages,
                schema=schema,
                max_output_tokens=question.max_output_tokens,
                attempt=attempt,
                task_id=question.task_id,
            )
        )
        if completion.truncated:
            limit = completion.completion_tokens
            issues = [f"The answer was cut off after {limit} tokens. Be concise and finish it."]
            gateway.store(call, issues)
            # An endless answer is not shown again: the model would go on with it.
            messages = (ChatMessage("user", f"{question.prompt}\n\n{_BRIEFLY}"),)
            continue
        issues = check(completion.text)
        gateway.store(call, issues)
        if not issues:
            return
        listed = "\n".join(f"- {issue}" for issue in issues[:MAX_REPORTED_ISSUES])
        messages = (
            asked,
            ChatMessage("assistant", completion.text),
            ChatMessage(
                "user", f"Your answer was checked and has problems:\n{listed}\n\n{correction}"
            ),
        )
    raise AgentOutputError(f"No acceptable answer for: {question.purpose}", issues)


def extract_code(text: str) -> str | None:
    """The longest fenced block, or the whole text when it is plainly code without a fence."""
    cleaned = _THINKING.sub("", text).strip()
    blocks: list[str] = _FENCE.findall(cleaned + "\n")
    if blocks:
        return max(blocks, key=len).strip("\n") + "\n"
    if cleaned.startswith(("import ", "from ", '"""', "export ", "/**", "//")):
        return cleaned.removesuffix("```").strip("\n") + "\n"
    return None


def _json_text(text: str) -> str:
    """Drop what some models wrap around their JSON despite the grammar."""
    cleaned = _THINKING.sub("", text).strip()
    match = _FENCE.search(cleaned + "\n")
    if match and not cleaned.startswith("{"):
        return match.group(1).strip()
    return cleaned


def _validation_issues(error: ValidationError) -> list[str]:
    issues = []
    for item in error.errors(include_url=False, include_context=False):
        location = ".".join(str(part) for part in item["loc"])
        issues.append(f"{location or 'JSON'}: {item['msg']}")
    return issues


def outline(model: type[BaseModel]) -> str:
    """Compact, readable description of a schema.

    Constrained decoding guarantees the shape, but the model writes better content when it has seen
    the shape beforehand.
    """
    schema = model.model_json_schema()
    definitions = schema.get("$defs", {})

    def render(node: dict[str, Any], indent: int) -> str:
        pad = "  " * indent
        if "$ref" in node:
            return render(definitions[node["$ref"].rpartition("/")[2]], indent)
        if "enum" in node:
            return " | ".join(json.dumps(value) for value in node["enum"])
        if "anyOf" in node:
            return " | ".join(render(option, indent) for option in node["anyOf"])
        if node.get("type") == "array":
            limits = f" // at most {node['maxItems']}" if "maxItems" in node else ""
            return f"[{render(node['items'], indent)}, ...]{limits}"
        if node.get("type") == "object" and "properties" in node:
            fields = "".join(
                f"{pad}  {json.dumps(name)}: {render(value, indent + 1)}\n"
                for name, value in node["properties"].items()
            )
            return f"{{\n{fields}{pad}}}"
        return str(node.get("type", "any"))

    return render(schema, 0)
