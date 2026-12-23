"""Tests derived from the blueprint: what the contract promises, checked against the real API.

Developer agents never see these files as something they can edit; they are the independent half of
"the agent says it works". Whether the *figures* are right is a question about requirements, which
the acceptance tests answer.
"""

from ai_factory.domain.blueprint import (
    Blueprint,
    Entity,
    EntityField,
    FieldType,
    Filter,
    Match,
    Report,
    ReportParam,
)
from ai_factory.generator import samples
from ai_factory.generator.python_code import literal, string_list


def factories(blueprint: Blueprint) -> str:
    """``tests/factories.py``: valid records, created through the public API."""
    blocks: list[str] = []
    for entity in blueprint.creation_order:
        constrained = set(entity.unique_together) | {f.name for f in entity.fields if f.unique}
        own = [f for f in entity.fields if f.type is not FieldType.REFERENCE]
        values = "".join(
            f'        "{f.name}": {_factory_value(f, vary=f.name in constrained)},\n' for f in own
        )
        uses_number = "number" in values
        lines = [f"def {entity.singular}_payload(client: TestClient, **changes: Any) -> Record:"]
        lines.append(f'    """Data that creates a valid {entity.label.lower()}."""')
        if uses_number:
            lines.append("    number = next(_numbers)")
        lines.append(f"    payload: Record = {{\n{values}        **changes,\n    }}")
        for reference in entity.references:
            target = blueprint.entity(reference.references or "")
            if target is None:
                continue
            lines.append(f'    if "{reference.name}" not in payload:')
            lines.append(
                f'        payload["{reference.name}"] = create_{target.singular}(client)["id"]'
            )
        lines.append("    return payload\n")
        blocks.append("\n".join(lines))
        blocks.append(
            f"def create_{entity.singular}(client: TestClient, **changes: Any) -> Record:\n"
            f'    return _create(client, "{entity.path}", '
            f"{entity.singular}_payload(client, **changes))\n"
        )
    text = "\n\n".join(blocks)
    helpers = ""
    if "_month(" in text:
        helpers += (
            "\n\ndef _month(number: int) -> str:\n"
            '    """A different month for every number."""\n'
            '    return f"{2020 + number // 12}-{number % 12 + 1:02d}"\n'
        )
    if "_day(" in text:
        helpers += (
            "\n\ndef _day(number: int) -> str:\n"
            '    """A different day for every number."""\n'
            "    return (dt.date(2026, 1, 1) + dt.timedelta(days=number)).isoformat()\n"
        )
    stdlib = ["import datetime as dt"] if "dt." in helpers else []
    counter = "from itertools import count\n" if "_numbers" in text else ""
    numbers = "_numbers = count(1)\n" if "_numbers" in text else ""
    return (
        '"""Valid records for the tests, created through the public API."""\n\n'
        + "".join(f"{line}\n" for line in stdlib)
        + counter
        + "from typing import Any\n\nfrom fastapi.testclient import TestClient\n\n"
        + "type Record = dict[str, Any]\n\n"
        + numbers
        + "\n\ndef _create(client: TestClient, path: str, payload: Record) -> Record:\n"
        "    response = client.post(path, json=payload)\n"
        "    assert response.status_code == 201, response.text\n"
        "    record: Record = response.json()\n"
        "    return record\n" + helpers + "\n\n" + text
    )


def _factory_value(field: EntityField, *, vary: bool) -> str:
    if field.type in {FieldType.STRING, FieldType.TEXT}:
        text = samples.text_sample(field, "{number}")
        return f'f"{text}"' if "{number}" in text else literal(text)
    if vary:
        match field.type:
            case FieldType.DATE:
                return "_day(number)"
            case FieldType.MONTH:
                return "_month(number)"
            case FieldType.ENUM:
                options = field.enum_values
                return f"{string_list(options)}[number % {len(options)}]"
            case FieldType.INTEGER | FieldType.DECIMAL if field.maximum is None:
                return f"{literal(samples.number_sample(field))} + number"
            case _:
                pass
    return literal(samples.sample(field))


def schema_tests(entity: Entity) -> str:
    """``tests/unit/test_<resource>_schemas.py``: validation rules, without HTTP or database."""
    record = samples.sample_record(entity)
    create = f"{entity.name}Create"
    valid = "".join(f'    "{name}": {literal(value)},\n' for name, value in record.items())
    required = [f.name for f in entity.fields if f.required]
    invalid = [
        (field.name, case.reason, case.value)
        for field in entity.fields
        for case in samples.invalid_values(field)
    ]
    cases = "".join(
        f'        pytest.param("{name}", {_long_literal(value)}, id="{name}: {reason}"),\n'
        for name, reason, value in invalid
    )
    optional = [f.name for f in entity.fields if not f.required]
    blocks = [
        (
            "def test_accepts_valid_data() -> None:\n"
            f"    data = {create}.model_validate(VALID)\n"
            f"    assert set(data.model_dump()) == set(VALID)\n"
        ),
        (
            f'@pytest.mark.parametrize("name", {string_list(required)})\n'
            "def test_required_fields_cannot_be_left_out(name: str) -> None:\n"
            "    data = {key: value for key, value in VALID.items() if key != name}\n"
            "    with pytest.raises(ValidationError):\n"
            f"        {create}.model_validate(data)\n"
        ),
        (
            '@pytest.mark.parametrize(\n    ("name", "value"),\n    [\n'
            f"{cases}    ],\n)\n"
            "def test_rejects_invalid_values(name: str, value: object) -> None:\n"
            "    with pytest.raises(ValidationError):\n"
            f"        {create}.model_validate(VALID | {{name: value}})\n"
        ),
    ]
    if optional:
        blocks.append(
            f'@pytest.mark.parametrize("name", {string_list(optional)})\n'
            "def test_optional_fields_accept_null_and_absence(name: str) -> None:\n"
            f"    assert getattr({create}.model_validate(VALID | {{name: None}}), name) is None\n"
            "    data = {key: value for key, value in VALID.items() if key != name}\n"
            f"    {create}.model_validate(data)\n"
        )
    return (
        f'"""Validation rules of {entity.label_plural.lower()}."""\n\n'
        "from typing import Any\n\nimport pytest\nfrom pydantic import ValidationError\n\n"
        f"from app.schemas.{entity.resource} import {create}\n\n"
        f"VALID: dict[str, Any] = {{\n{valid}}}\n\n\n" + "\n\n".join(blocks)
    )


def api_tests(blueprint: Blueprint, entity: Entity) -> str:
    """``tests/api/test_<resource>.py``: the endpoints of one resource against the contract."""
    singular, path = entity.singular, entity.path
    label, label_plural = entity.label.lower(), entity.label_plural.lower()
    article = "an" if label[:1] in "aeiou" else "a"
    creatable = f"create_{singular}"
    payload = f"{singular}_payload"
    imports = {creatable, payload}
    blocks = [
        (
            f"def test_a_created_{singular}_can_be_read_back(client: TestClient) -> None:\n"
            f"    payload = {payload}(client)\n"
            f'    response = client.post("{path}", json=payload)\n'
            "    assert response.status_code == 201, response.text\n"
            "    created = response.json()\n"
            "    assert {name: created[name] for name in payload} == payload\n"
            f"    assert client.get(f\"{path}/{{created['id']}}\").json() == created\n"
            f'    assert created in client.get("{path}").json()\n'
        ),
        (
            f"def test_listing_starts_empty(client: TestClient) -> None:\n"
            f'    response = client.get("{path}")\n'
            "    assert response.status_code == 200\n"
            "    assert response.json() == []\n"
        ),
        (
            "def test_invalid_data_is_reported_and_not_stored(client: TestClient) -> None:\n"
            f'    response = client.post("{path}", json={{}})\n'
            "    assert response.status_code == 422\n"
            '    assert response.json()["detail"]\n'
            f'    assert client.get("{path}").json() == []\n'
        ),
    ]
    unknown = [f'    assert client.get(f"{path}/{{UNKNOWN_ID}}").status_code == 404\n']
    if entity.supports_update:
        unknown.append(
            f"    payload = {payload}(client)\n"
            f'    assert client.put(f"{path}/{{UNKNOWN_ID}}", json=payload).status_code == 404\n'
        )
    if entity.supports_delete:
        unknown.append(f'    assert client.delete(f"{path}/{{UNKNOWN_ID}}").status_code == 404\n')
    blocks.append(
        f"def test_an_unknown_{singular}_is_not_found(client: TestClient) -> None:\n"
        + "".join(unknown)
    )
    blocks.append(
        "def test_an_id_too_large_for_the_database_is_rejected(client: TestClient) -> None:\n"
        f'    assert client.get(f"{path}/{{10**30}}").status_code == 422\n'
    )
    if entity.supports_update:
        blocks.append(_update_test(entity))
    if entity.supports_delete:
        blocks.append(
            f"def test_deletes_{article}_{singular}(client: TestClient) -> None:\n"
            f"    created = {creatable}(client)\n"
            f"    url = f\"{path}/{{created['id']}}\"\n"
            "    assert client.delete(url).status_code == 204\n"
            "    assert client.get(url).status_code == 404\n"
            f'    assert client.get("{path}").json() == []\n'
        )
    blocks.extend(
        f"def test_rejects_an_unknown_{reference.name.removesuffix('_id')}"
        "(client: TestClient) -> None:\n"
        f"    payload = {payload}(client, {reference.name}=UNKNOWN_ID)\n"
        f'    assert client.post("{path}", json=payload).status_code == 422\n'
        for reference in entity.references
    )
    blocks.extend(_uniqueness_tests(entity))
    blocks.extend(_order_test(entity))
    if entity.supports_delete:
        for other, field in blueprint.referencing(entity):
            imports.add(f"create_{other.singular}")
            blocks.append(
                f"def test_cannot_delete_{article}_{singular}_used_by_{other.resource}"
                "(client: TestClient) -> None:\n"
                f"    used = {creatable}(client)\n"
                f'    create_{other.singular}(client, {field.name}=used["id"])\n'
                f"    url = f\"{path}/{{used['id']}}\"\n"
                "    assert client.delete(url).status_code == 409\n"
                "    assert client.get(url).status_code == 200\n"
            )
    for item in entity.filters:
        block, needed = _filter_test(blueprint, entity, item)
        blocks.append(block)
        imports |= needed
    return (
        f'"""API contract of {label_plural}."""\n\n'
        "from fastapi.testclient import TestClient\n\n"
        f"{_factories_import(imports)}\n\n"
        f"UNKNOWN_ID = {samples.UNKNOWN_ID:_}\n\n\n" + "\n\n".join(blocks)
    )


def _update_test(entity: Entity) -> str:
    changed = next((f for f in entity.fields if f.type is FieldType.STRING), None)
    change = f'"{changed.name}": "Changed"' if changed and _free_text(changed) else ""
    replacement = (
        f"    replacement = {entity.singular}_payload(client)"
        + (f" | {{{change}}}" if change else "")
        + "\n"
    )
    return (
        f"def test_update_replaces_every_field(client: TestClient) -> None:\n"
        f"    created = create_{entity.singular}(client)\n{replacement}"
        f"    url = f\"{entity.path}/{{created['id']}}\"\n"
        "    response = client.put(url, json=replacement)\n"
        "    assert response.status_code == 200, response.text\n"
        '    assert response.json() == {"id": created["id"], **replacement}\n'
        "    assert client.get(url).json() == response.json()\n"
        "    assert client.put(url, json={}).status_code == 422\n"
    )


def _free_text(field: EntityField) -> bool:
    return samples.text_sample(field, "1").startswith(field.label[:4])


def _uniqueness_tests(entity: Entity) -> list[str]:
    blocks: list[str] = []
    groups = [[f.name] for f in entity.fields if f.unique]
    if entity.unique_together:
        groups.append(entity.unique_together)
    for names in groups:
        repeated = ", ".join(f'{name}=first["{name}"]' for name in names)
        blocks.append(
            f"def test_{'_and_'.join(names)}_cannot_be_repeated(client: TestClient) -> None:\n"
            f"    first = create_{entity.singular}(client)\n"
            f"    payload = {entity.singular}_payload(client, {repeated})\n"
            f'    assert client.post("{entity.path}", json=payload).status_code == 409\n'
            f'    assert len(client.get("{entity.path}").json()) == 1\n'
        )
    return blocks


def _order_test(entity: Entity) -> list[str]:
    """Lists have a defined order: the most recent first, or alphabetical without dates."""
    dated, shown = entity.date_field, entity.display_field
    if dated is not None:
        early, late = _RANGES[dated.type]
        field, first, second = dated.name, late, early
    elif shown is not None and shown.required and _free_text(shown):
        field, first, second = shown.name, "Alpha", "Beta"
    else:
        return []
    creatable = f"create_{entity.singular}"
    return [
        (
            f"def test_lists_{entity.resource}_in_order(client: TestClient) -> None:\n"
            f"    second = {creatable}(client, {field}={literal(second)})\n"
            f"    first = {creatable}(client, {field}={literal(first)})\n"
            f'    assert client.get("{entity.path}").json() == [first, second]\n'
        )
    ]


def _filter_test(blueprint: Blueprint, entity: Entity, item: Filter) -> tuple[str, set[str]]:
    field = entity.field(item.field)
    if field is None:
        msg = f"Unknown filter field {item.field}"
        raise ValueError(msg)
    matching, other, query = _filter_values(field, item.match)
    needed: set[str] = set()
    setup = ""
    if field.type is FieldType.REFERENCE:
        target = blueprint.entity(field.references or "")
        if target is None:
            msg = f"Unknown reference {field.references}"
            raise ValueError(msg)
        needed.add(f"create_{target.singular}")
        setup = (
            f'    wanted = create_{target.singular}(client)["id"]\n'
            f"    expected = create_{entity.singular}(client, {field.name}=wanted)\n"
            f"    create_{entity.singular}(client)\n"
        )
        query = "wanted"
    else:
        setup = (
            f"    expected = create_{entity.singular}(client, {field.name}={matching})\n"
            f"    create_{entity.singular}(client, {field.name}={other})\n"
        )
    return (
        (
            f"def test_filters_by_{item.param}(client: TestClient) -> None:\n{setup}"
            f'    response = client.get("{entity.path}", params={{"{item.param}": {query}}})\n'
            "    assert response.status_code == 200, response.text\n"
            "    assert response.json() == [expected]\n"
        ),
        needed,
    )


_RANGES: dict[FieldType, tuple[samples.Json, samples.Json]] = {
    FieldType.BOOLEAN: (True, False),
    FieldType.DATE: ("2026-01-10", "2026-03-20"),
    FieldType.DATETIME: ("2026-01-10T08:00:00", "2026-03-20T08:00:00"),
    FieldType.MONTH: ("2026-01", "2026-03"),
}


def _filter_values(field: EntityField, match: Match) -> tuple[str, str, str]:
    """Value of the record to find, value of the record to leave out and value of the filter."""
    if match is Match.CONTAINS:
        return '"Blue whale"', '"Red panda"', '"whale"'
    low: samples.Json
    high: samples.Json
    if field.type is FieldType.ENUM:
        low, high = field.enum_values[:2]
    elif field.type in {FieldType.INTEGER, FieldType.DECIMAL}:
        low, high = samples.number_pair(field)
    else:
        low, high = _RANGES.get(field.type, ("Blue", "Red"))
    if match is Match.FROM:
        return literal(high), literal(low), literal(high)
    return literal(low), literal(high), literal(low)


def report_tests(blueprint: Blueprint) -> str:
    """``tests/api/test_reports.py``: shape and parameter validation of every report.

    Whether the figures are right is a matter of requirements, covered by the acceptance tests.
    """
    creators = [f"create_{entity.singular}" for entity in blueprint.creation_order]
    blocks: list[str] = []
    for report in blueprint.reports:
        params = "".join(
            f'"{p.name}": {literal(_param_sample(p))}, ' for p in report.params
        ).removesuffix(", ")
        call = f'client.get("{report.path}"' + (f", params={{{params}}})" if params else ")")
        shape = (
            "    data = response.json()\n"
            f"    assert set(data) == {_set_literal([f.name for f in report.fields])}\n"
        )
        lists = "".join(
            f'    for item in data["{f.name}"]:\n'
            f"        assert set(item) == {_set_literal([i.name for i in f.item_fields])}\n"
            for f in report.fields
            if f.type == "list"
        )
        blocks.append(
            f"def test_{report.name}_works_without_data(client: TestClient) -> None:\n"
            f"    response = {call}\n"
            "    assert response.status_code == 200, response.text\n" + shape
        )
        blocks.append(
            f"def test_{report.name}_has_the_agreed_shape(client: TestClient) -> None:\n"
            + "".join(f"    {creator}(client)\n" for creator in creators)
            + f"    response = {call}\n"
            "    assert response.status_code == 200, response.text\n" + shape + lists
        )
        blocks.extend(_report_param_test(report, parameter) for parameter in report.params)
    return (
        '"""API contract of reports."""\n\nfrom fastapi.testclient import TestClient\n\n'
        f"{_factories_import(set(creators))}\n\n\n" + "\n\n".join(blocks)
    )


def _report_param_test(report: Report, parameter: ReportParam) -> str:
    others = "".join(
        f'"{p.name}": {literal(_param_sample(p))}, ' for p in report.params if p != parameter
    )
    wrong = {"month": "2026-13", "date": "31/31/2026", "integer": "abc"}.get(parameter.type)
    lines: list[str] = []
    if parameter.required:
        query = others.removesuffix(", ")
        lines.append(
            f'    assert client.get("{report.path}", params={{{query}}}).status_code == 422'
        )
    if wrong is not None:
        lines.append(f'    query = {{{others}"{parameter.name}": "{wrong}"}}')
        lines.append(f'    assert client.get("{report.path}", params=query).status_code == 422')
    if not lines:
        lines.append(
            f'    assert client.get("{report.path}", params={{{others.removesuffix(", ")}}})'
            ".status_code == 200"
        )
    return (
        f"def test_{report.name}_checks_{parameter.name}(client: TestClient) -> None:\n"
        + "\n".join(lines)
        + "\n"
    )


_PARAM_SAMPLES: dict[str, samples.Json] = {
    "month": samples.SAMPLE_MONTH,
    "date": samples.SAMPLE_DATE,
    "integer": 1,
    "string": "sample",
}


def _param_sample(param: ReportParam) -> samples.Json:
    return _PARAM_SAMPLES[param.type]


def _long_literal(value: samples.Json) -> str:
    if isinstance(value, str) and len(value) > 40 and len(set(value)) == 1:
        return f'"{value[0]}" * {len(value)}'
    return literal(value)


def _set_literal(values: list[str]) -> str:
    return "{" + ", ".join(literal(value) for value in values) + "}"


def _factories_import(names: set[str]) -> str:
    return f"from tests.factories import {', '.join(sorted(names))}"
