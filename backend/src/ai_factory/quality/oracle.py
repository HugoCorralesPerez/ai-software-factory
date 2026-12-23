"""What an application must answer according to its contract, worked out without running it.

Everything about storing records follows from the blueprint: which data is valid, what may not be
repeated, what a filter returns. The oracle knows those rules, so an acceptance scenario can be
checked before it judges anybody's code. Reports are different: only their description says how they
are calculated, and the oracle does not pretend to know.
"""

import datetime as dt
import math
import re
from dataclasses import dataclass
from typing import Any

from ai_factory.domain import naming
from ai_factory.domain.blueprint import (
    MONTH_PATTERN,
    Blueprint,
    Entity,
    EntityField,
    FieldType,
    Filter,
    Match,
    Report,
)

type Scalar = str | int | float | bool | None
type Record = dict[str, Scalar]

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BOOLEANS = {"true": True, "false": False, "1": True, "0": False}
_MAX_WHOLE_DIGITS = 10
_CENTS = 100


@dataclass(frozen=True)
class Answer:
    status: int
    body: Any = None
    reason: str = ""
    """Why a request is rejected, or why it is not."""


class InvalidValueError(ValueError):
    """A value the contract rejects. The message completes "'amount' ..."."""


class ContractOracle:
    def __init__(self, blueprint: Blueprint) -> None:
        self._blueprint = blueprint
        self._tables: dict[str, dict[int, Record]] = {e.name: {} for e in blueprint.entities}
        self._last_id = dict.fromkeys(self._tables, 0)

    def create(self, entity: Entity, values: Record) -> Answer:
        rejected, record = self._accept(entity, values, record_id=None)
        if rejected:
            return rejected
        return self._store(entity, record)

    def update(self, entity: Entity, record_id: int, values: Record) -> Answer:
        rejected, record = self._accept(entity, values, record_id=record_id)
        if rejected:
            return rejected
        self._tables[entity.name][record_id] = record | {"id": record_id}
        return Answer(200, self._tables[entity.name][record_id], "the data is valid")

    def retrieve(self, entity: Entity, record_id: int) -> Answer:
        record = self._tables[entity.name].get(record_id)
        return Answer(200, record, "it exists") if record else _missing(entity)

    def delete(self, entity: Entity, record_id: int) -> Answer:
        if record_id not in self._tables[entity.name]:
            return _missing(entity)
        for other, field in self._blueprint.referencing(entity):
            if any(r[field.name] == record_id for r in self._tables[other.name].values()):
                lower = other.label_plural.lower()
                return Answer(409, reason=f"there are {lower} that still use this record")
        del self._tables[entity.name][record_id]
        return Answer(204, reason="it exists and nothing uses it")

    def list_records(self, entity: Entity, filters: Record) -> Answer:
        records = list(self._tables[entity.name].values())
        for item in entity.filters:
            wanted = filters.get(item.param)
            if wanted is None:
                continue
            try:
                value = _filter_value(entity, item, wanted)
            except InvalidValueError as error:
                return Answer(422, reason=f"'{item.param}' {error}")
            records = [r for r in records if _matches(r[item.field], item.match, value)]
        return Answer(200, _sorted(entity, records), "the filters are valid")

    def report_status(self, report: Report, params: Record) -> Answer:
        """Only whether the parameters are accepted. What the report says is not known here."""
        for param in report.params:
            value = params.get(param.name)
            if value is None:
                if param.required:
                    return Answer(422, reason=f"'{param.name}' is required")
                continue
            field = EntityField(
                name=param.name, type=FieldType(param.type), required=True, description=""
            )
            try:
                clean_value(field, value)
            except InvalidValueError as error:
                return Answer(422, reason=f"'{param.name}' {error}")
        return Answer(200, reason="the parameters are valid")

    def suppose(self, entity: Entity, values: Record) -> int:
        """Store a record as it is, so that a faulty step does not make later ones look faulty."""
        record = {f.name: values.get(f.name) for f in entity.fields}
        stored: int = self._store(entity, record).body["id"]
        return stored

    def _store(self, entity: Entity, record: Record) -> Answer:
        self._last_id[entity.name] += 1
        record_id = self._last_id[entity.name]
        stored = {"id": record_id, **record}
        self._tables[entity.name][record_id] = stored
        return Answer(201, stored, "the data is valid")

    def _accept(
        self, entity: Entity, values: Record, *, record_id: int | None
    ) -> tuple[Answer | None, Record]:
        """Checks in the order the application makes them: the data, the record, the database."""
        record: Record = {}
        for field in entity.fields:
            try:
                record[field.name] = clean_value(field, values.get(field.name))
            except InvalidValueError as error:
                return Answer(422, reason=f"'{field.name}' {error}"), record
        if record_id is not None and record_id not in self._tables[entity.name]:
            return _missing(entity), record
        for field in entity.references:
            target = record[field.name]
            if target is not None and target not in self._tables[field.references or ""]:
                return Answer(422, reason=f"'{field.name}' points to an unknown record"), record
        clash = self._clash(entity, record, record_id)
        return (Answer(409, reason=clash) if clash else None), record

    def _clash(self, entity: Entity, record: Record, record_id: int | None) -> str | None:
        others = [r for r in self._tables[entity.name].values() if r["id"] != record_id]
        combinations = [[f.name] for f in entity.fields if f.unique]
        if entity.unique_together:
            combinations.append(entity.unique_together)
        for names in combinations:
            values = [record[name] for name in names]
            if None in values:
                continue
            if any([other[name] for name in names] == values for other in others):
                noun = naming.with_article(entity.label.lower())
                return f"{noun} with the same {' and '.join(names)} already exists"
        return None


def _missing(entity: Entity) -> Answer:
    return Answer(404, reason=f"this {entity.label.lower()} does not exist at that point")


def clean_value(field: EntityField, value: Scalar) -> Scalar:
    """The value as the application stores it."""
    if value is None:
        if field.required:
            raise InvalidValueError("is required")
        return None
    if field.type in {FieldType.INTEGER, FieldType.DECIMAL, FieldType.REFERENCE}:
        return _clean_number(field, value)
    if field.type is FieldType.BOOLEAN:
        flag = _BOOLEANS.get(str(value).lower())
        if flag is None:
            raise InvalidValueError("must be true or false")
        return flag
    if not isinstance(value, str):
        raise InvalidValueError("must be text")
    return _clean_text(field, value.strip())


def _clean_number(field: EntityField, value: Scalar) -> float:
    try:
        number = float(value) if not isinstance(value, bool) else math.nan  # type: ignore[arg-type]
    except ValueError:
        number = math.nan
    if not math.isfinite(number):
        raise InvalidValueError("must be a number")
    if field.type is FieldType.DECIMAL:
        if abs(number * _CENTS - round(number * _CENTS)) > 1e-6:
            raise InvalidValueError("may not have more than two decimals")
        if abs(number) >= 10**_MAX_WHOLE_DIGITS:
            raise InvalidValueError("is too large")
    elif number != int(number):
        raise InvalidValueError("must be a whole number")
    if field.minimum is not None and number < field.minimum:
        raise InvalidValueError(f"must be at least {field.minimum:g}")
    if field.maximum is not None and number > field.maximum:
        raise InvalidValueError(f"must be at most {field.maximum:g}")
    return number if field.type is FieldType.DECIMAL else int(number)


def _clean_text(field: EntityField, value: str) -> str:
    if field.type is FieldType.ENUM and value not in field.enum_values:
        raise InvalidValueError(f"must be one of {', '.join(field.enum_values)}")
    if field.type is FieldType.MONTH and not re.match(MONTH_PATTERN, value):
        raise InvalidValueError("must be a month such as 2026-03")
    if field.type is FieldType.DATE:
        return _clean_date(value)
    if field.type is FieldType.DATETIME:
        try:
            return dt.datetime.fromisoformat(value).isoformat()
        except ValueError as error:
            raise InvalidValueError("must be a moment such as 2026-03-15T10:30:00") from error
    if field.required and not value:
        raise InvalidValueError("cannot be blank")
    if field.max_length and len(value) > field.max_length:
        raise InvalidValueError(f"has more than {field.max_length} characters")
    return value


def _clean_date(value: str) -> str:
    try:
        if _DATE.match(value):
            return dt.date.fromisoformat(value).isoformat()
    except ValueError:
        pass
    raise InvalidValueError("must be a date that exists, such as 2026-03-15")


def _filter_value(entity: Entity, item: Filter, value: Scalar) -> Scalar:
    field = entity.field(item.field)
    if field is None:
        raise ValueError(item.field)
    if item.match is Match.CONTAINS:
        return str(value).lower()
    # A filter outside the limits of the field is valid and simply finds nothing.
    return clean_value(field.model_copy(update={"minimum": None, "maximum": None}), value)


def _matches(stored: Scalar, match: Match, wanted: Scalar) -> bool:
    if stored is None or wanted is None:
        return False
    if match is Match.EQUALS:
        return stored == wanted
    if match is Match.CONTAINS:
        return str(wanted) in str(stored).lower()
    if match is Match.FROM:
        return stored >= wanted  # type: ignore[operator]  # both are of the type of the field
    return stored <= wanted  # type: ignore[operator]


def _sorted(entity: Entity, records: list[Record]) -> list[Record]:
    """The order the developers are asked for; see ``briefs``."""
    by_id = sorted(records, key=_identifier)
    if entity.date_field is not None:
        name = entity.date_field.name
        return sorted(by_id, key=lambda r: (str(r[name]), _identifier(r)), reverse=True)
    if entity.display_field is not None and entity.display_field.required:
        name = entity.display_field.name
        return sorted(by_id, key=lambda r: str(r[name]))
    return by_id[::-1]


def _identifier(record: Record) -> int:
    return int(record["id"] or 0)
