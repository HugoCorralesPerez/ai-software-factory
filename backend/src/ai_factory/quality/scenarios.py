"""Acceptance scenarios: written by the QA Engineer as data, never as code.

A scenario is a list of calls to the API with what each one must answer. Because it is data, the
platform can rehearse it against the contract before it runs (see ``rehearsal``) and turn it into a
readable test that belongs to the generated project (see ``scenario_code``).
"""

import re
from dataclasses import dataclass
from typing import Annotated, Any, Self

from pydantic import Field, model_validator

from ai_factory.domain import naming
from ai_factory.domain.blueprint import Blueprint, EntityField
from ai_factory.domain.requirements import Draft, Sentence, ShortText, identifier
from ai_factory.quality.oracle import Scalar

CriterionId = Annotated[ShortText, identifier(r"AC-\d+\.\d+")]


class ValueDraft(Draft):
    name: ShortText
    value: Scalar


class CheckDraft(Draft):
    path: Annotated[str, Field(min_length=1, max_length=120)]
    equals: Scalar


class StepDraft(Draft):
    operation: ShortText
    record: str | None
    values: Annotated[list[ValueDraft], Field(max_length=12)]
    expect_status: int
    save_as: str | None
    checks: Annotated[list[CheckDraft], Field(max_length=8)]

    @model_validator(mode="after")
    def _only_an_answer_with_content_has_values(self) -> Self:
        if self.expect_status == 204 or self.expect_status >= 400:
            self.checks = []
        return self


class ScenarioDraft(Draft):
    criterion: CriterionId
    title: ShortText
    steps: Annotated[list[StepDraft], Field(min_length=1, max_length=10)]


class InterfaceEvidenceDraft(Draft):
    criterion: CriterionId
    tests: Annotated[list[str], Field(min_length=1, max_length=4)]


class ManualCheckDraft(Draft):
    criterion: CriterionId
    reason: Sentence


class AcceptanceDraft(Draft):
    """How each criterion of one requirement will be proved."""

    scenarios: Annotated[list[ScenarioDraft], Field(max_length=6)]
    interface: Annotated[list[InterfaceEvidenceDraft], Field(max_length=6)]
    manual: Annotated[list[ManualCheckDraft], Field(max_length=6)]

    @model_validator(mode="after")
    def _a_proof_is_enough(self) -> Self:
        """What a test proves needs no manual check, and an excuse beside a proof says nothing."""
        proved = {s.criterion for s in self.scenarios} | {i.criterion for i in self.interface}
        self.manual = [item for item in self.manual if item.criterion not in proved]
        return self


# Names and paths ----------------------------------------------------------------------------------


def variable(name: str) -> str:
    """``$food`` -> ``food_id``: name of a saved record in the compiled test."""
    base = naming.to_snake(name.removeprefix("$")) or "record"
    return base if base.endswith("_id") else f"{base}_id"


_STEP = re.compile(r"\.?([A-Za-z_]\w*)|\[(\d+)\]|\[([A-Za-z_]\w*)=([^\]]+)\]")


@dataclass(frozen=True)
class PathStep:
    """One step into an answer: a name, a position or "the item whose field has this value"."""

    name: str = ""
    index: int | None = None
    field: str = ""
    value: str = ""


def parse_path(path: str) -> list[PathStep] | None:
    """``by_category[category=Food].total`` in steps, or ``None`` if it is not a valid path."""
    if _STEP.sub("", path):
        return None
    return [
        PathStep(name=name, index=int(index) if index else None, field=field, value=value)
        for name, index, field, value in _STEP.findall(path)
    ]


def follow(data: Any, steps: list[PathStep]) -> Any:
    """Read a value of an answer. Raises ``LookupError`` when it is not there."""
    for step in steps:
        if step.index is not None:
            data = data[step.index]
        elif step.field:
            data = next((item for item in data if str(item[step.field]) == step.value), None)
            if data is None:
                raise LookupError(f"no item has {step.field} = {step.value}")
        elif step.name == "length" and isinstance(data, list):
            data = len(data)
        else:
            data = data[step.name]
    return data


# What the QA Engineer needs to know ---------------------------------------------------------------


def describe_operations(blueprint: Blueprint) -> str:
    """The API in the vocabulary of the scenarios."""
    lines: list[str] = []
    for entity in blueprint.entities:
        fields = "; ".join(_describe_field(f) for f in entity.fields)
        lines.append(f"{entity.name}: {{ id; {fields} }}")
        if entity.unique_together:
            lines.append(f"  the combination of {', '.join(entity.unique_together)} may not repeat")
        operations = [e for e in blueprint.endpoints if e.source == entity.resource]
        for endpoint in operations:
            params = ", ".join(param.name for param in endpoint.params)
            answer = {
                "list": f"200 with a list of {entity.name}",
                "retrieve": f"200 with the {entity.name}, 404 if it does not exist",
                "create": f"201 with the {entity.name}, 422 if a value is invalid, 409 if repeated",
                "update": "200 with the new version; send every field again. 404, 409, 422",
                "delete": "204. 404 if it does not exist, 409 if other records use it",
            }[endpoint.kind]
            detail = f" (filters: {params})" if params else ""
            lines.append(f"  {endpoint.operation}{detail} -> {answer}")
    for report in blueprint.reports:
        params = ", ".join(
            f"{p.name}: {p.type}{'' if p.required else ' (optional)'}" for p in report.params
        )
        lines.append(f"get_{report.name}({params}) -> {report.description}")
        for field in report.fields:
            items = f": list of {{ {', '.join(i.name for i in field.item_fields)} }}"
            listed = items if field.type == "list" else ""
            lines.append(f"  {field.name}{listed}. {field.description}")
    return "\n".join(lines)


def _describe_field(field: EntityField) -> str:
    kind = field.type.value
    if field.enum_values:
        kind = " | ".join(field.enum_values)
    if field.references:
        kind = f"id of {naming.with_article(field.references)}"
    rules = [kind]
    if not field.required:
        rules.append("optional")
    if field.minimum is not None:
        rules.append(f">= {field.minimum:g}")
    if field.maximum is not None:
        rules.append(f"<= {field.maximum:g}")
    if field.unique:
        rules.append("unique")
    return f"{field.name} ({', '.join(rules)})"
