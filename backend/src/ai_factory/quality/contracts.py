"""What the blueprint demands from each backend module, in the terms the probe understands."""

from typing import Any

from ai_factory.domain.blueprint import Blueprint, Entity, EntityField, FieldType, Report
from ai_factory.generator.samples import (
    SAMPLE_DATE,
    SAMPLE_MONTH,
    UNKNOWN_ID,
    Json,
    sample,
    sample_record,
)
from ai_factory.generator.units import FileUnit, UnitKind


def probe_request(blueprint: Blueprint, unit: FileUnit) -> dict[str, Any]:
    module = unit.path.removeprefix("backend/").removesuffix(".py").replace("/", ".")
    if unit.kind is UnitKind.REPORT:
        report = blueprint.report(unit.source)
        if report is None:
            raise ValueError(unit.source)
        return {"module": module, **_report_contract(blueprint, report)}
    entity = blueprint.entity(unit.source)
    if entity is None:
        raise ValueError(unit.source)
    contract = {
        UnitKind.MODEL: _model_contract,
        UnitKind.SCHEMAS: _schemas_contract,
        UnitKind.SERVICE: _service_contract,
    }[unit.kind]
    return {"module": module, **contract(blueprint, entity)}


def _model_contract(blueprint: Blueprint, entity: Entity) -> dict[str, Any]:
    columns: dict[str, dict[str, Any]] = {}
    for field in entity.fields:
        target = blueprint.entity(field.references) if field.references else None
        columns[field.name] = {
            "type": field.type.value,
            "nullable": not field.required,
            "unique": field.unique,
            "target": f"{target.resource}.id" if target else None,
        }
    return {
        "check": "model",
        "preload": [],
        "class": entity.name,
        "table": entity.resource,
        "columns": columns,
        "unique_together": entity.unique_together,
    }


def _schemas_contract(_blueprint: Blueprint, entity: Entity) -> dict[str, Any]:
    classes = [f"{entity.name}Create"]
    if entity.supports_update:
        classes.append(f"{entity.name}Update")
    return {
        "check": "schemas",
        "preload": [],
        "classes": [*classes, f"{entity.name}Read"],
        "fields": {field.name: field.required for field in entity.fields},
        "valid": sample_record(entity),
    }


def _service_contract(blueprint: Blueprint, entity: Entity) -> dict[str, Any]:
    singular, resource = entity.singular, entity.resource
    filters = [item.param for item in entity.filters]
    functions = {
        f"list_{resource}": {"positional": 1, "keywords": filters},
        f"get_{singular}": {"positional": 2, "keywords": []},
    }
    if entity.supports_create:
        functions[f"create_{singular}"] = {"positional": 2, "keywords": []}
    if entity.supports_update:
        functions[f"update_{singular}"] = {"positional": 3, "keywords": []}
    calls = [
        _call(f"list_{resource}", expect="empty_list"),
        _call(f"get_{singular}", UNKNOWN_ID, expect="not_found"),
    ]
    if filters:
        everything = {item.param: _filter_value(entity, item.field) for item in entity.filters}
        calls.insert(1, _call(f"list_{resource}", expect="empty_list", keywords=everything))
    if entity.supports_delete:
        functions[f"delete_{singular}"] = {"positional": 2, "keywords": []}
        calls.append(_call(f"delete_{singular}", UNKNOWN_ID, expect="not_found"))
    needed = _with_references(blueprint, entity)
    return {
        "check": "functions",
        "preload": [f"app.models.{e.resource}" for e in needed],
        "functions": functions,
        "calls": calls,
        "records": _records(needed),
        "calls_with_records": [
            _call(f"list_{resource}", expect="records"),
            _call(f"get_{singular}", 1, expect=entity.name),
        ],
        "life": _life(entity, needed),
    }


def _life(entity: Entity, needed: list[Entity]) -> dict[str, Any]:
    """What can happen to a record, in order: it is created, changed and deleted."""
    singular = entity.singular
    steps: list[dict[str, Any]] = []
    if entity.supports_create:
        steps.append(_step(f"create_{singular}", f"{entity.name}Create", _values(entity, 1)))
    if entity.supports_update:
        steps.append(_step(f"update_{singular}", f"{entity.name}Update", _values(entity, 2)))
    if entity.supports_delete:
        steps.append(_step(f"delete_{singular}"))
    existing = [e for e in needed if e.name != entity.name or not entity.supports_create]
    return {
        "class": entity.name,
        "schemas": f"app.schemas.{entity.resource}",
        "records": _records(existing),
        "steps": steps,
    }


def _step(function: str, schema: str = "", values: dict[str, Json] | None = None) -> dict[str, Any]:
    return {
        "function": function,
        "creates": function.startswith("create_"),
        "schema": schema,
        "values": values,
    }


def _report_contract(blueprint: Blueprint, report: Report) -> dict[str, Any]:
    name = f"get_{report.name}"
    values = {"month": SAMPLE_MONTH, "date": _date(SAMPLE_DATE), "integer": 1, "string": "sample"}
    required = {p.name: values[p.type] for p in report.params if p.required}
    every = {p.name: values[p.type] for p in report.params}
    calls = [_call(name, expect=report.schema_name, keywords=required)]
    if every != required:
        calls.append(_call(name, expect=report.schema_name, keywords=every))
    return {
        "check": "functions",
        "preload": [f"app.models.{e.resource}" for e in blueprint.creation_order],
        "functions": {name: {"positional": 1, "keywords": [p.name for p in report.params]}},
        "calls": calls,
        "records": _records(blueprint.creation_order),
        "calls_with_records": calls,
    }


def _call(
    function: str, *args: int, expect: str, keywords: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "function": function,
        "args": list(args),
        "keywords": keywords or {},
        "expect": expect,
    }


def _records(entities: list[Entity]) -> list[dict[str, Any]]:
    """Two of each kind: a complete one, and another with only what is required.

    Those that clash because of a rule of uniqueness are left out by the probe.
    """
    return [
        {"table": entity.resource, "values": {"id": number, **_typed_values(entity, number)}}
        for entity in entities
        for number in (1, 2)
    ]


def _typed_values(entity: Entity, number: int) -> dict[str, Any]:
    fields = {field.name: field for field in entity.fields}
    return {name: _typed(fields[name], v) for name, v in _values(entity, number).items()}


def _values(entity: Entity, number: int) -> dict[str, Json]:
    values: dict[str, Json] = {}
    for field in entity.fields:
        if number > 1 and not field.required:
            continue
        value = sample(field, number)
        if field.type is FieldType.REFERENCE:
            value = number
        elif field.type is FieldType.ENUM:
            value = field.enum_values[(number - 1) % len(field.enum_values)]
        values[field.name] = value
    return values


def _date(value: str) -> dict[str, str]:
    """JSON has no dates; the probe rebuilds them."""
    return {"type": "date", "value": value}


def _filter_value(entity: Entity, field_name: str) -> Any:
    field = entity.field(field_name)
    value = sample_record(entity)[field_name]
    return value if field is None else _typed(field, value)


def _typed(field: EntityField, value: Json) -> Any:
    if field.type is FieldType.DATE:
        return _date(str(value))
    if field.type is FieldType.DATETIME:
        return {"type": "datetime", "value": value}
    if field.type is FieldType.DECIMAL:
        return {"type": "decimal", "value": str(value)}
    return value


def _with_references(blueprint: Blueprint, entity: Entity) -> list[Entity]:
    """The entity and everything it points to, directly or not, dependencies first."""
    wanted = {entity.name}
    for candidate in reversed(blueprint.creation_order):
        if candidate.name in wanted:
            wanted |= {f.references for f in candidate.references if f.references}
    return [e for e in blueprint.creation_order if e.name in wanted]
