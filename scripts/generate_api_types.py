"""Write the TypeScript types of the interface from the schemas of the API.

    uv run --project backend python scripts/generate_api_types.py

A test compares the result with ``frontend/src/api/types.ts``, so they cannot drift apart.
"""

import json
from pathlib import Path
from typing import Any

from pydantic.json_schema import models_json_schema

from ai_factory.api.app import create_app
from ai_factory.config import Settings
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.plan import Plan
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.platform import Platform
from ai_factory.quality.acceptance import CriterionResult

TARGET = Path(__file__).resolve().parents[1] / "frontend" / "src" / "api" / "types.ts"
HEADER = """\
// Generated from the schemas of the API by scripts/generate_api_types.py. Do not edit.
"""
_SKIPPED = {"HTTPValidationError", "ValidationError"}
_PLAIN = {
    "string": "string",
    "integer": "number",
    "number": "number",
    "boolean": "boolean",
    "null": "null",
}


def generate() -> str:
    """The types, one interface or union for each schema, in alphabetical order."""
    schemas = _document()["components"]["schemas"]
    documents = _documents()
    if clashes := [
        name for name in documents if schemas.get(name, documents[name]) != documents[name]
    ]:
        raise SystemExit(f"Two different schemas share a name: {', '.join(sorted(clashes))}")
    schemas |= documents
    blocks = [
        _declaration(name, schema)
        for name, schema in sorted(schemas.items())
        if name not in _SKIPPED
    ]
    return "\n".join([HEADER, *blocks])


def _document() -> dict[str, Any]:
    app = create_app(Platform(Settings()), frontend=Path("/nonexistent"))
    # A single type for requests and answers: the interface always sends complete preferences.
    app.separate_input_output_schemas = False
    document: dict[str, Any] = app.openapi()
    return document


def _documents() -> dict[str, Any]:
    """What travels inside the documents of a run, which the API passes on as it is."""
    models = (RequirementsSpec, Blueprint, Plan, CriterionResult)
    _, definitions = models_json_schema(
        [(model, "serialization") for model in models], ref_template="#/components/schemas/{model}"
    )
    found: dict[str, Any] = definitions["$defs"]
    return found


def _declaration(name: str, schema: dict[str, Any]) -> str:
    comment = _comment(schema.get("description", ""), "")
    if schema.get("type") != "object":
        return f"{comment}export type {name} = {_type(schema)};\n"
    # Answers always carry every field. In a request, what has a default can be left out.
    optional = set(schema["properties"]) - set(schema.get("required", []))
    if not name.endswith("In"):
        optional = set()
    lines = [
        f"{_comment(field.get('description', ''), '  ')}"
        f"  {key}{'?' if key in optional else ''}: {_type(field)};"
        for key, field in schema["properties"].items()
    ]
    return f"{comment}export interface {name} {{\n" + "\n".join(lines) + "\n}\n"


def _comment(text: str, indent: str) -> str:
    clean = " ".join(text.replace("``", "`").split())
    return f"{indent}/** {clean} */\n" if clean else ""


def _type(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        found = str(schema["$ref"]).rpartition("/")[2]
    elif "allOf" in schema:
        found = " & ".join(_type(part) for part in schema["allOf"])
    elif "anyOf" in schema:
        found = " | ".join(dict.fromkeys(_type(part) for part in schema["anyOf"]))
    elif "const" in schema or "enum" in schema:
        found = " | ".join(json.dumps(v) for v in schema.get("enum", [schema.get("const")]))
    elif schema.get("type") == "array":
        item = _type(schema.get("items", {}))
        found = f"({item})[]" if " | " in item else f"{item}[]"
    elif schema.get("type") == "object":
        found = _record(schema)
    else:
        found = _PLAIN.get(schema.get("type", ""), "unknown")
    return found


def _record(schema: dict[str, Any]) -> str:
    values = schema.get("additionalProperties")
    value = _type(values) if isinstance(values, dict) else "unknown"
    names = schema.get("propertyNames")
    if isinstance(names, dict):
        return f"Partial<Record<{_type(names)}, {value}>>"
    return f"Record<string, {value}>"


if __name__ == "__main__":
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(generate(), encoding="utf-8")
    print(f"Written {TARGET}")  # noqa: T201 - it is a command
