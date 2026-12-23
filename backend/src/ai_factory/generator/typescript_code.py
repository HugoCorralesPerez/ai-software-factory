"""TypeScript code of a generated application that follows mechanically from its blueprint.

As with the Python side, layout is left to the application's formatter.
"""

import json

from ai_factory.domain import naming
from ai_factory.domain.blueprint import (
    Blueprint,
    Entity,
    EntityField,
    FieldType,
    Filter,
    Match,
    Report,
)

_TYPES = {
    "string": "string",
    "text": "string",
    "integer": "number",
    "decimal": "number",
    "boolean": "boolean",
    "date": "string",
    "datetime": "string",
    "month": "string",
    "reference": "number",
}


def config(blueprint: Blueprint) -> str:
    """``src/lib/config.ts``."""
    return (
        f"export const APP_NAME = {json.dumps(blueprint.app_name)};\n\n"
        "/** Currency of the amounts of money, or null when they are plain numbers. */\n"
        f"export const CURRENCY: string | null = {json.dumps(blueprint.currency)};\n"
    )


def types(blueprint: Blueprint) -> str:
    """``src/api/types.ts``: the data exchanged with the API."""
    blocks = ["/** Data exchanged with the API, as described by its contract. */"]
    for entity in blueprint.entities:
        blocks.extend(
            f"export type {enum_type(entity, field)} = "
            + " | ".join(json.dumps(value) for value in field.enum_values)
            + ";"
            for field in entity.fields
            if field.type is FieldType.ENUM
        )
        fields = "".join(f"  {f.name}: {field_type(entity, f)};\n" for f in entity.fields)
        blocks.append(
            f"/** {entity.description} */\n"
            f"export interface {entity.name} {{\n  id: number;\n{fields}}}"
        )
        blocks.append(
            f"/** Data sent to create or replace {_article(entity.label.lower())}. */\n"
            f'export type {entity.name}Input = Omit<{entity.name}, "id">;'
        )
        if entity.filters:
            filters = "".join(f"  {f.param}?: {_filter_type(entity, f)};\n" for f in entity.filters)
            blocks.append(f"export interface {entity.name}Filters {{\n{filters}}}")
    for report in blueprint.reports:
        blocks.extend(_report_types(report))
    return "\n\n".join(blocks) + "\n"


def _report_types(report: Report) -> list[str]:
    blocks: list[str] = []
    lines: list[str] = []
    for field in report.fields:
        if field.type == "list":
            item = report.item_schema_name(field)
            attributes = "".join(f"  {i.name}: {_TYPES[i.type]};\n" for i in field.item_fields)
            blocks.append(f"export interface {item} {{\n{attributes}}}")
            lines.append(f"  /** {field.description} */\n  {field.name}: {item}[];\n")
        else:
            lines.append(f"  /** {field.description} */\n  {field.name}: {_TYPES[field.type]};\n")
    blocks.append(
        f"/** {report.description} */\nexport interface {report.schema_name} {{\n{''.join(lines)}}}"
    )
    if report.params:
        params = "".join(
            f"  {p.name}{'' if p.required else '?'}: "
            f"{'number | string' if p.type == 'integer' else 'string'};\n"
            for p in report.params
        )
        blocks.append(f"export interface {report.schema_name}Params {{\n{params}}}")
    return blocks


def enum_type(entity: Entity, field: EntityField) -> str:
    return f"{entity.name}{naming.to_pascal(field.name)}"


def field_type(entity: Entity, field: EntityField) -> str:
    base = enum_type(entity, field) if field.type is FieldType.ENUM else _TYPES[field.type.value]
    return base if field.required else f"{base} | null"


def _filter_type(entity: Entity, item: Filter) -> str:
    """Filters come straight from form controls, so text is always welcome."""
    field = entity.field(item.field)
    if field is None or item.match is Match.CONTAINS or field.type is FieldType.ENUM:
        return "string"
    base = _TYPES[field.type.value]
    return base if base == "string" else f"{base} | string"


def resource_client(blueprint: Blueprint, entity: Entity) -> str:
    """``src/api/<resource>.ts``: React Query hooks for one resource."""
    name, plural = entity.name, naming.to_pascal(entity.resource)
    types_used = [name]
    parameter, options = "", ""
    if entity.filters:
        types_used.append(f"{name}Filters")
        parameter, options = f"filters: {name}Filters = {{}}", ", { query: filters }"
    key = f'["{entity.resource}"{", filters" if entity.filters else ""}]'
    blocks = [
        f"export function use{plural}({parameter}) {{\n"
        "  return useQuery({\n"
        f"    queryKey: {key},\n"
        f'    queryFn: () => http<{name}[]>("GET", PATH{options}),\n'
        + ("    placeholderData: keepPreviousData,\n" if entity.filters else "")
        + "  });\n}"
    ]
    if entity.supports_create or entity.supports_update:
        types_used.append(f"{name}Input")
    if entity.supports_create:
        blocks.append(
            f"export function useCreate{name}() {{\n"
            f"  return useWrite((input: {name}Input) => "
            f'http<{name}>("POST", PATH, {{ body: input }}));\n}}'
        )
    if entity.supports_update:
        blocks.append(
            f"export function useUpdate{name}() {{\n"
            f"  return useWrite(({{ id, input }}: {{ id: number; input: {name}Input }}) => "
            f'http<{name}>("PUT", `${{PATH}}/${{id}}`, {{ body: input }}));\n}}'
        )
    if entity.supports_delete:
        blocks.append(
            f"export function useDelete{name}() {{\n"
            '  return useWrite((id: number) => http<void>("DELETE", `${PATH}/${id}`));\n}'
        )
    referenced = bool(blueprint.referencing(entity))
    if referenced:
        blocks.append(_lookup_hooks(entity))
    query_imports = ["useQuery"] + (["keepPreviousData"] if entity.filters else [])
    writes = entity.supports_create or entity.supports_update or entity.supports_delete
    imports = [
        f'import {{ {", ".join(sorted(query_imports))} }} from "@tanstack/react-query";\n',
        *(['import type { Option } from "../components/ui";'] if referenced else []),
        'import { http } from "../lib/http";',
        *(['import { useWrite } from "../lib/query";'] if writes else []),
        f'import type {{ {", ".join(sorted(types_used))} }} from "./types";\n',
        f'const PATH = "{entity.path}";',
    ]
    return "\n".join(imports) + "\n\n" + "\n\n".join(blocks) + "\n"


def _lookup_hooks(entity: Entity) -> str:
    plural = naming.to_pascal(entity.resource)
    label = display_expression(entity, "item")
    return (
        f"/** Choices for a SelectField that points to {_article(entity.label.lower())}. */\n"
        f"export function use{entity.name}Options(): Option[] {{\n"
        f"  const {{ data = [] }} = use{plural}();\n"
        f"  return data.map((item) => ({{ value: String(item.id), label: {label} }}));\n}}\n\n"
        f"/** Function that turns the id of {_article(entity.label.lower())} into its name. */\n"
        f"export function use{entity.name}Names(): (id: number | null) => string {{\n"
        f"  const {{ data = [] }} = use{plural}();\n"
        f"  const names = new Map(data.map((item) => [item.id, {label}]));\n"
        '  return (id) => (id === null ? "—" : (names.get(id) ?? "—"));\n}'
    )


def display_expression(entity: Entity, variable: str) -> str:
    """Expression that names a record for a person."""
    field = entity.display_field
    if field is None:
        return f"`{entity.label} ${{{variable}.id}}`"
    if field.required:
        return f"{variable}.{field.name}"
    return f"{variable}.{field.name} ?? `{entity.label} ${{{variable}.id}}`"


def reports_client(blueprint: Blueprint) -> str:
    """``src/api/reports.ts``: one hook per report."""
    names: list[str] = []
    blocks: list[str] = []
    for report in blueprint.reports:
        schema = report.schema_name
        names.append(schema)
        if report.params:
            names.append(f"{schema}Params")
        parameter = f"params: {schema}Params" if report.params else ""
        blocks.append(
            f"/** {report.description} */\n"
            f"export function use{schema}({parameter}) {{\n"
            "  return useQuery({\n"
            f'    queryKey: ["{report.name}"{", params" if report.params else ""}],\n'
            f'    queryFn: () => http<{schema}>("GET", "{report.path}"'
            + (", { query: params }" if report.params else "")
            + "),\n"
            + ("    placeholderData: keepPreviousData,\n" if report.params else "")
            + "  });\n}"
        )
    query = "keepPreviousData, useQuery" if any(r.params for r in blueprint.reports) else "useQuery"
    return (
        f'import {{ {query} }} from "@tanstack/react-query";\n\n'
        'import { http } from "../lib/http";\n'
        f'import type {{ {", ".join(sorted(names))} }} from "./types";\n\n'
        + "\n\n".join(blocks)
        + "\n"
    )


def app(blueprint: Blueprint) -> str:
    """``src/App.tsx``: navigation and routes."""
    pages = blueprint.pages
    imports = "\n".join(
        f'import {{ {page.component} }} from "./pages/{page.component}";'
        for page in sorted(pages, key=lambda p: p.component)
    )
    navigation = "".join(
        f"  {{ to: {json.dumps(page.route)}, label: {json.dumps(page.title)} }},\n"
        for page in pages
    )
    routes = "".join(
        f"        <Route path={json.dumps(page.route)} element={{<{page.component} />}} />\n"
        for page in pages
    )
    return (
        'import { Route, Routes } from "react-router";\n\n'
        'import { AppShell, type NavigationItem } from "./components/AppShell";\n'
        'import { EmptyState } from "./components/ui";\n'
        f"{imports}\n\n"
        f"const NAVIGATION: NavigationItem[] = [\n{navigation}];\n\n"
        "export function App() {\n"
        "  return (\n"
        "    <AppShell navigation={NAVIGATION}>\n"
        "      <Routes>\n"
        f"{routes}"
        '        <Route path="*" element={<EmptyState title="This page does not exist" />} />\n'
        "      </Routes>\n"
        "    </AppShell>\n"
        "  );\n}\n"
    )


def _article(text: str) -> str:
    return f"{'an' if text[:1] in 'aeiou' else 'a'} {text}"
