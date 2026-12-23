"""Component, navigation and form tests derived from the blueprint.

They drive the whole application through its accessible interface (roles and labels), the same way
a person using a screen reader would. The interface conventions they rely on are the ones given to
the frontend developer agent; see :mod:`ai_factory.generator.conventions`.
"""

import json

from ai_factory.domain import naming
from ai_factory.domain.blueprint import (
    Blueprint,
    Entity,
    EntityField,
    FieldType,
    Match,
    Page,
    Report,
    WidgetKind,
)
from ai_factory.generator import samples

_CHARTS = {WidgetKind.BAR_CHART, WidgetKind.DONUT_CHART, WidgetKind.PROGRESS}
_REPORT_SAMPLES: dict[str, samples.Json] = {
    "integer": 7,
    "decimal": 42.5,
    "boolean": True,
    "date": samples.SAMPLE_DATE,
    "month": samples.SAMPLE_MONTH,
}


def sample_name(entity_or_report: Entity | Report) -> str:
    return naming.to_camel(
        entity_or_report.singular if isinstance(entity_or_report, Entity) else entity_or_report.name
    )


def sample_records(blueprint: Blueprint) -> str:
    """``src/test/samples.ts``: one record per resource and the answers of the fake API."""
    blocks: list[str] = []
    replies: list[str] = []
    for entity in blueprint.entities:
        name = sample_name(entity)
        record = {"id": 1, **samples.sample_record(entity)}
        blocks.append(f"export const {name}: {entity.name} = {_object(record)};")
        replies.append(f'  "GET {entity.path}": [{name}],\n')
        if entity.supports_create:
            replies.append(f'  "POST {entity.path}": {name},\n')
        if entity.supports_update:
            replies.append(f'  "PUT {entity.path}/1": {name},\n')
        if entity.supports_delete:
            replies.append(f'  "DELETE {entity.path}/1": null,\n')
    for report in blueprint.reports:
        name = sample_name(report)
        blocks.append(f"export const {name}: {report.schema_name} = {_object(_report(report))};")
        replies.append(f'  "GET {report.path}": {name},\n')
    names = sorted(
        [e.name for e in blueprint.entities] + [r.schema_name for r in blueprint.reports]
    )
    return (
        f'import type {{ {", ".join(names)} }} from "../api/types";\n\n'
        + "\n\n".join(blocks)
        + "\n\n/** What the fake API answers to each request. */\n"
        + f"export const replies: Record<string, unknown> = {{\n{''.join(replies)}}};\n"
    )


def _report(report: Report) -> dict[str, samples.Json]:
    data: dict[str, samples.Json] = {}
    for field in report.fields:
        if field.type == "list":
            data[field.name] = [{i.name: _report_value(i.name, i.type) for i in field.item_fields}]
        else:
            data[field.name] = _report_value(field.name, field.type)
    return data


def _report_value(name: str, kind: str) -> samples.Json:
    return _REPORT_SAMPLES.get(kind, _sample_text(name))


def _sample_text(name: str) -> str:
    return f"Sample {naming.humanize(name).lower()}"


def _object(record: dict[str, samples.Json]) -> str:
    fields = "".join(
        f"  {name}: {json.dumps(value, ensure_ascii=False)},\n" for name, value in record.items()
    )
    return "{\n" + fields + "}"


def navigation_tests(blueprint: Blueprint) -> str:
    """``src/App.test.tsx``."""
    cases = "".join(f"  [{json.dumps(p.title)}, {json.dumps(p.route)}],\n" for p in blueprint.pages)
    return (
        'import { screen, within } from "@testing-library/react";\n'
        'import { expect, test } from "vitest";\n\n'
        'import { fakeApi } from "./test/fakeApi";\n'
        'import { renderApp } from "./test/renderApp";\n\n'
        f"const PAGES = [\n{cases}];\n\n"
        'test.each(PAGES)("the menu opens %s", async (title) => {\n'
        "  fakeApi();\n"
        '  const user = renderApp("/nowhere");\n'
        '  const menu = screen.getByRole("navigation", { name: "Main" });\n'
        '  await user.click(within(menu).getByRole("link", { name: title }));\n'
        "  expect(await screen.findByRole("
        '"heading", { level: 1, name: title })).toBeInTheDocument();\n'
        "});\n\n"
        'test.each(PAGES)("%s can be opened from its address", async (title, route) => {\n'
        "  fakeApi();\n"
        "  renderApp(route);\n"
        "  expect(await screen.findByRole("
        '"heading", { level: 1, name: title })).toBeInTheDocument();\n'
        "});\n\n"
        'test("an unknown address is explained", async () => {\n'
        "  fakeApi();\n"
        '  renderApp("/nowhere");\n'
        '  expect(await screen.findByText("This page does not exist")).toBeInTheDocument();\n'
        "});\n"
    )


def page_tests(blueprint: Blueprint, page: Page) -> str:
    """``src/pages/<Page>.test.tsx``."""
    entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
    route = json.dumps(page.route)
    blocks: list[str] = []
    for widget in page.widgets:
        report = blueprint.report(widget.source)
        if report is None:
            continue
        blocks.append(
            f"test({json.dumps(f'shows {widget.title}')}, async () => {{\n  fakeApi();\n"
            f"  renderApp({route});\n"
            f"  expect((await screen.findAllByText({json.dumps(widget.title)})).length)"
            ".toBeGreaterThan(0);\n" + _chart_assertion(report, widget.kind) + "});"
        )
    sources = [f"GET {_path(blueprint, source)}" for source in page.sources]
    blocks.extend(
        f"test({json.dumps(f'explains a failure of {source}')}, async () => {{\n"
        f"  fakeApi({{ {json.dumps(source)}: "
        '{ status: 500, detail: "The service is resting" } });\n'
        f"  renderApp({route});\n"
        '  const alert = (await screen.findAllByRole("alert"))[0];\n'
        '  expect(alert).toHaveTextContent("The service is resting");\n'
        "});"
        for source in sources
    )
    imports = {"screen"}
    helpers = ""
    if entity is not None:
        blocks.extend(_resource_tests(page, entity))
        text = "\n".join(blocks)
        imports |= {name for name in ("waitFor", "within") if f"{name}(" in text}
        if "setField(" in text:
            helpers += 'import { setField } from "../test/forms";\n'
    text = "\n\n".join(blocks)
    sample_import = (
        f'import {{ {sample_name(entity)} }} from "../test/samples";\n'
        if entity is not None and f"{sample_name(entity)};" in text
        else ""
    )
    return (
        f'import {{ {", ".join(sorted(imports))} }} from "@testing-library/react";\n'
        'import { expect, test } from "vitest";\n\n'
        'import { fakeApi } from "../test/fakeApi";\n'
        f"{helpers}"
        'import { renderApp } from "../test/renderApp";\n'
        f"{sample_import}\n"
        f"{text}\n"
    )


def _path(blueprint: Blueprint, source: str) -> str:
    report = blueprint.report(source)
    entity = blueprint.entity(source)
    if report is not None:
        return report.path
    if entity is not None:
        return entity.path
    msg = f"Unknown data source {source}"
    raise ValueError(msg)


def _chart_assertion(report: Report, kind: WidgetKind) -> str:
    """Charts must show the categories that come from the API, when it is clear which ones."""
    lists = [f for f in report.fields if f.type == "list"]
    if kind not in _CHARTS or len(lists) != 1:
        return ""
    names = [i for i in lists[0].item_fields if i.type == "string"]
    if len(names) != 1:
        return ""
    text = json.dumps(_sample_text(names[0].name))
    return f"  expect((await screen.findAllByText({text})).length).toBeGreaterThan(0);\n"


def _resource_tests(page: Page, entity: Entity) -> list[str]:
    route, path = json.dumps(page.route), entity.path
    label = entity.label.lower()
    name = sample_name(entity)
    has_filters = any(
        w.kind is WidgetKind.FILTERS and w.source == entity.resource for w in page.widgets
    )
    blocks = [_list_test(entity, route)]
    if entity.supports_create:
        blocks.append(_create_test(entity, route))
        blocks.extend(_validation_test(entity, route))
        blocks.append(_rejection_test(entity, route))
    if entity.supports_update:
        blocks.append(
            f'test("edits {_article(label)}", async () => {{\n'
            "  const api = fakeApi();\n"
            f"  const user = renderApp({route});\n"
            "  const edit = (await screen.findAllByRole"
            '("button", { name: /^Edit / }))[0] as HTMLElement;\n'
            "  await user.click(edit);\n"
            f'  const dialog = await screen.findByRole("dialog", {{ name: "Edit {label}" }});\n'
            + _wait_for_options(entity)
            + '  await user.click(within(dialog).getByRole("button", { name: "Save" }));\n'
            f'  await waitFor(() => expect(api.sent("PUT", "{path}/1")).toHaveLength(1));\n'
            f"  const {{ id: _id, ...input }} = {name};\n"
            f'  expect(api.sent("PUT", "{path}/1")[0]?.body).toEqual(input);\n'
            '  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());\n'
            "});"
        )
    if entity.supports_delete:
        blocks.append(
            f'test("asks before deleting {_article(label)}", async () => {{\n'
            "  const api = fakeApi();\n"
            f"  const user = renderApp({route});\n"
            "  const remove = (await screen.findAllByRole"
            '("button", { name: /^Delete / }))[0] as HTMLElement;\n'
            "  await user.click(remove);\n"
            f'  const dialog = await screen.findByRole("dialog", {{ name: "Delete {label}" }});\n'
            f'  expect(api.sent("DELETE", "{path}/1")).toHaveLength(0);\n'
            '  await user.click(within(dialog).getByRole("button", { name: "Delete" }));\n'
            f'  await waitFor(() => expect(api.sent("DELETE", "{path}/1")).toHaveLength(1));\n'
            "});"
        )
    if has_filters:
        blocks.append(_filters_test(entity, route))
    return blocks


def _list_test(entity: Entity, route: str) -> str:
    field = entity.display_field
    value = samples.sample(field) if field else None
    row = f"{{ name: /{value}/ }}" if isinstance(value, str) else ""
    assertion = (
        f'  expect(await screen.findByRole("row", {row})).toBeInTheDocument();\n'
        if row
        else '  expect((await screen.findAllByRole("row")).length).toBeGreaterThan(1);\n'
    )
    return (
        f'test("lists the {entity.label_plural.lower()} of the API", async () => {{\n'
        f"  fakeApi();\n  renderApp({route});\n{assertion}}});"
    )


def _open_form(entity: Entity, route: str, failures: str = "") -> str:
    label = entity.label.lower()
    return (
        f"  const api = fakeApi({failures});\n"
        f"  const user = renderApp({route});\n"
        f'  await user.click(await screen.findByRole("button", {{ name: "New {label}" }}));\n'
        f'  const dialog = await screen.findByRole("dialog", {{ name: "New {label}" }});\n'
    )


def _fill_form(entity: Entity) -> str:
    return "".join(
        f"  await setField(user, dialog, {json.dumps(f.label)}, {_form_value(f)});\n"
        for f in entity.fields
    )


def _form_value(field: EntityField) -> str:
    value = samples.sample(field)
    if isinstance(value, bool):
        return json.dumps(value)
    if field.type is FieldType.DATETIME:
        # Controls of type datetime-local have no seconds.
        return json.dumps(str(value)[:16])
    if isinstance(value, float) and value.is_integer():
        return json.dumps(str(int(value)))
    return json.dumps(str(value))


def _expected_body(entity: Entity) -> str:
    """The sample itself; date-times may come back without seconds."""
    changes = "".join(
        f"    {f.name}: expect.stringContaining({_form_value(f)}),\n"
        for f in entity.fields
        if f.type is FieldType.DATETIME
    )
    return f"{{\n    ...input,\n{changes}  }}" if changes else "input"


def _create_test(entity: Entity, route: str) -> str:
    path, name = entity.path, sample_name(entity)
    return (
        f'test("creates {_article(entity.label.lower())}", async () => {{\n'
        + _open_form(entity, route)
        + _fill_form(entity)
        + '  await user.click(within(dialog).getByRole("button", { name: "Save" }));\n'
        f'  await waitFor(() => expect(api.sent("POST", "{path}")).toHaveLength(1));\n'
        f"  const {{ id: _id, ...input }} = {name};\n"
        f'  expect(api.sent("POST", "{path}")[0]?.body).toEqual({_expected_body(entity)});\n'
        '  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());\n'
        "});"
    )


def _validation_test(entity: Entity, route: str) -> list[str]:
    typed = {FieldType.STRING, FieldType.TEXT, FieldType.INTEGER, FieldType.DECIMAL}
    field = next((f for f in entity.fields if f.required and f.type in typed), None)
    if field is None:
        return []
    label = json.dumps(field.label)
    return [
        f'test("does not send {_article(entity.label.lower())} with missing data", async () => {{\n'
        + _open_form(entity, route)
        + f'  await setField(user, dialog, {label}, "");\n'
        '  await user.click(within(dialog).getByRole("button", { name: "Save" }));\n'
        f"  await waitFor(() => expect(within(dialog).getByLabelText({label})).toBeInvalid());\n"
        f'  expect(api.sent("POST", "{entity.path}")).toHaveLength(0);\n'
        "});"
    ]


def _rejection_test(entity: Entity, route: str) -> str:
    failures = (
        f'{{ "POST {entity.path}": {{ status: 409, detail: "Something else already uses it" }} }}'
    )
    return (
        f'test("keeps the form open when the API rejects {_article(entity.label.lower())}", '
        "async () => {\n"
        + _open_form(entity, route, failures).replace("const api = ", "")
        + _fill_form(entity)
        + '  await user.click(within(dialog).getByRole("button", { name: "Save" }));\n'
        '  expect(await within(dialog).findByText("Something else already uses it"))'
        ".toBeInTheDocument();\n"
        "});"
    )


def _wait_for_options(entity: Entity) -> str:
    """Selects that point to other records are only right once their options have arrived."""
    return "".join(
        f"  await waitFor(() => expect(within(dialog).getByLabelText({json.dumps(f.label)}))"
        f'.toHaveValue("1"));\n'
        for f in entity.references
    )


def _filters_test(entity: Entity, route: str) -> str:
    lines: list[str] = []
    for item in entity.filters:
        field = entity.field(item.field)
        if field is None:
            continue
        value = '"sample"' if item.match is Match.CONTAINS else _form_value(field)
        lines.append(f"  await setField(user, bar, {json.dumps(item.label)}, {value});\n")
        lines.append(
            f'  await waitFor(() => expect(api.sent("GET", "{entity.path}").at(-1)?.query)'
            f".toHaveProperty({json.dumps(item.param)}));\n"
        )
    return (
        f'test("filters the {entity.label_plural.lower()}", async () => {{\n'
        "  const api = fakeApi();\n"
        f"  const user = renderApp({route});\n"
        '  const bar = await screen.findByLabelText("Filters");\n' + "".join(lines) + "});"
    )


def _article(text: str) -> str:
    return f"{'an' if text[:1] in 'aeiou' else 'a'} {text}"
