"""Plausible values for the fields of a blueprint, used by every derived test."""

import math
from dataclasses import dataclass

from ai_factory.domain.blueprint import Entity, EntityField, FieldType

SAMPLE_DATE = "2026-01-15"
SAMPLE_MONTH = "2026-01"
SAMPLE_DATETIME = "2026-01-15T10:30:00"
UNKNOWN_ID = 999_999

type Json = str | int | float | bool | list[Json] | dict[str, Json] | None


@dataclass(frozen=True)
class Invalid:
    """A value the application must reject, and why."""

    reason: str
    value: Json


def text_sample(field: EntityField, number: str) -> str:
    """Text for a string field. ``number`` is whatever makes it unique (a digit, a placeholder)."""
    tokens = set(field.name.split("_"))
    if "email" in tokens:
        return f"user{number}@example.com"
    if tokens & {"url", "website", "link"}:
        return f"https://example.com/{number}"
    if tokens & {"color", "colour"}:
        return "#3366ff"
    if "phone" in tokens:
        return f"+34 600 000 00{number}"
    if "currency" in tokens:
        return "EUR"
    room = (field.max_length or 120) - 6
    return f"{field.label[:room].rstrip()} {number}"


def number_sample(field: EntityField) -> int | float:
    """A number inside the bounds of the field."""
    integer = field.type is FieldType.INTEGER
    low = field.minimum if field.minimum is not None else min(0.0, (field.maximum or 1.0) - 1.0)
    value = low + (2 if integer else 10.5)
    if field.maximum is not None and value > field.maximum:
        value = (low + field.maximum) / 2
    return math.ceil(value) if integer else round(value, 2)


def number_pair(field: EntityField) -> tuple[int | float, int | float]:
    """Two different valid numbers, in ascending order."""
    base = number_sample(field)
    if field.maximum is None or base + 1 <= field.maximum:
        return base, base + 1
    return (base - 1 if field.minimum is None else max(field.minimum, base - 1)), base


_FIXED_SAMPLES: dict[FieldType, Json] = {
    FieldType.BOOLEAN: True,
    FieldType.DATE: SAMPLE_DATE,
    FieldType.DATETIME: SAMPLE_DATETIME,
    FieldType.MONTH: SAMPLE_MONTH,
    FieldType.REFERENCE: 1,
}


def sample(field: EntityField, number: int = 1) -> Json:
    """A valid value. References get the id 1."""
    if field.type in {FieldType.STRING, FieldType.TEXT}:
        return text_sample(field, str(number))
    if field.type in {FieldType.INTEGER, FieldType.DECIMAL}:
        return number_sample(field)
    if field.type is FieldType.ENUM:
        return field.enum_values[0]
    return _FIXED_SAMPLES[field.type]


def sample_record(entity: Entity) -> dict[str, Json]:
    return {field.name: sample(field) for field in entity.fields}


def invalid_values(field: EntityField) -> list[Invalid]:
    """Values that break the rules declared for the field, one per rule."""
    cases: list[Invalid] = []
    if field.type in {FieldType.STRING, FieldType.TEXT}:
        if field.required:
            cases.append(Invalid("blank", "   "))
        if field.max_length:
            cases.append(Invalid("too long", "x" * (field.max_length + 1)))
    elif field.type in {FieldType.INTEGER, FieldType.DECIMAL}:
        cases.append(Invalid("not a number", "abc"))
        if field.minimum is not None:
            cases.append(Invalid("below minimum", field.minimum - 1))
        if field.maximum is not None:
            cases.append(Invalid("above maximum", field.maximum + 1))
    elif field.type is FieldType.ENUM:
        cases.append(Invalid("unknown option", "not-an-option"))
    elif field.type in {FieldType.DATE, FieldType.DATETIME}:
        cases.append(Invalid("not a date", "31/31/2026"))
    elif field.type is FieldType.MONTH:
        cases.append(Invalid("not a month", "2026-13"))
    if field.required:
        cases.append(Invalid("null", None))
    return cases
