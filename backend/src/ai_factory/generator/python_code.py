"""Python code of a generated application that follows mechanically from its blueprint.

Everything here is emitted without caring about line length or import order: the application's own
formatter runs over the whole project afterwards.
"""

from ai_factory.domain.blueprint import (
    Blueprint,
    Entity,
    FieldType,
    Filter,
    Match,
    Report,
    ReportParam,
)
from ai_factory.generator.samples import Json

_PARAM_TYPES = {
    "string": "str",
    "text": "str",
    "integer": "int",
    "reference": "int",
    "decimal": "Decimal",
    "boolean": "bool",
    "date": "dt.date",
    "datetime": "dt.datetime",
    "month": "Month",
}
_RESPONSE_TYPES = {
    "string": "str",
    "integer": "int",
    "decimal": "DecimalNumber",
    "boolean": "bool",
    "date": "dt.date",
    "month": "str",
}


def models_package(blueprint: Blueprint) -> str:
    """``app/models/__init__.py``: importing the package registers every table."""
    entities = sorted(blueprint.entities, key=lambda e: e.resource)
    imports = "\n".join(f"from app.models.{e.resource} import {e.name}" for e in entities)
    names = sorted(e.name for e in entities)
    return (
        '"""Database models. Importing this package registers every table."""\n\n'
        f"{imports}\n\n__all__ = {string_list(names)}\n"
    )


def routers_package(blueprint: Blueprint) -> str:
    """``app/routers/__init__.py``: the routers mounted by ``app.main``."""
    modules = sorted(
        [e.resource for e in blueprint.entities] + (["reports"] if blueprint.reports else [])
    )
    listed = ", ".join(f"{module}.router" for module in modules)
    return (
        '"""API routers, mounted under /api by app.main."""\n\n'
        f"from app.routers import {', '.join(modules)}\n\nall_routers = [{listed}]\n"
    )


def router(entity: Entity) -> str:
    """``app/routers/<resource>.py``: HTTP on the outside, services on the inside."""
    name, singular, resource = entity.name, entity.singular, entity.resource
    prefix = entity.path.removeprefix("/api")
    schemas = [f"{name}Read"]
    writes = {str(op.value) for op in entity.operations}
    if "create" in writes:
        schemas.append(f"{name}Create")
    if "update" in writes:
        schemas.append(f"{name}Update")

    parameters = [(f.param, filter_annotation(entity, f)) for f in entity.filters]
    blocks = [_list_route(entity, parameters)]
    blocks.append(
        f'@router.get("/{{{entity.id_param}}}", response_model={name}Read)\n'
        f"def get_{singular}({entity.id_param}: int, db: Db) -> {name}:\n"
        f"    return service.get_{singular}(db, {entity.id_param})\n"
    )
    if "create" in writes:
        blocks.append(
            f'@router.post("", response_model={name}Read, status_code=201)\n'
            f"def create_{singular}(data: {name}Create, db: Db) -> {name}:\n"
            f"    return service.create_{singular}(db, data)\n"
        )
    if "update" in writes:
        blocks.append(
            f'@router.put("/{{{entity.id_param}}}", response_model={name}Read)\n'
            f"def update_{singular}"
            f"({entity.id_param}: int, data: {name}Update, db: Db) -> {name}:\n"
            f"    return service.update_{singular}(db, {entity.id_param}, data)\n"
        )
    if "delete" in writes:
        blocks.append(
            f'@router.delete("/{{{entity.id_param}}}", status_code=204)\n'
            f"def delete_{singular}({entity.id_param}: int, db: Db) -> None:\n"
            f"    service.delete_{singular}(db, {entity.id_param})\n"
        )

    annotations = " ".join(annotation for _, annotation in parameters)
    typing = ["Annotated"] + (["Literal"] if "Literal[" in annotations else [])
    header = [f'"""API endpoints for {entity.label_plural.lower()}."""', ""]
    header += _stdlib_imports(annotations, typing)
    header += [
        "",
        "from fastapi import APIRouter, Depends",
        "from sqlalchemy.orm import Session",
        "",
        "from app.core.database import get_db",
    ]
    if "Month" in annotations:
        header.append("from app.core.types import Month")
    header += [
        f"from app.models.{resource} import {name}",
        f"from app.schemas.{resource} import {', '.join(sorted(schemas))}",
        f"from app.services import {resource} as service",
        "",
        f'router = APIRouter(prefix="{prefix}", tags=["{entity.label_plural}"])',
        "Db = Annotated[Session, Depends(get_db)]",
        "",
        "",
    ]
    return "\n".join(header) + "\n\n".join(blocks)


def _list_route(entity: Entity, parameters: list[tuple[str, str]]) -> str:
    declared = "".join(f", {name}: {annotation} | None = None" for name, annotation in parameters)
    passed = "".join(f", {name}={name}" for name, _ in parameters)
    return (
        f'@router.get("", response_model=list[{entity.name}Read])\n'
        f"def list_{entity.resource}(db: Db{declared}) -> list[{entity.name}]:\n"
        f"    return service.list_{entity.resource}(db{passed})\n"
    )


def filter_annotation(entity: Entity, item: Filter) -> str:
    field = entity.field(item.field)
    if field is None or item.match is Match.CONTAINS:
        return "str"
    if field.type is FieldType.ENUM:
        return f"Literal{string_list(field.enum_values)}"
    return _PARAM_TYPES[field.type.value]


def report_schemas(blueprint: Blueprint) -> str:
    """``app/schemas/reports.py``: response models of every report."""
    body: list[str] = []
    for report in blueprint.reports:
        for field in report.fields:
            if field.type == "list":
                attributes = "".join(
                    f"    {item.name}: {_RESPONSE_TYPES[item.type]}\n" for item in field.item_fields
                )
                body.append(
                    f"class {report.item_schema_name(field)}(BaseModel):\n"
                    f'    """One entry of {report.schema_name}.{field.name}."""\n\n{attributes}'
                )
        attributes = "".join(
            f"    {f.name}: list[{report.item_schema_name(f)}]\n"
            if f.type == "list"
            else f"    {f.name}: {_RESPONSE_TYPES[f.type]}\n"
            for f in report.fields
        )
        body.append(
            f"class {report.schema_name}(BaseModel):\n"
            f'    """Response of GET {report.path}."""\n\n{attributes}'
        )
    text = "\n\n".join(body)
    header = ['"""Response schemas for reports."""', ""]
    if "dt." in text:
        header += ["import datetime as dt", ""]
    header.append("from pydantic import BaseModel")
    if "DecimalNumber" in text:
        header += ["", "from app.core.types import DecimalNumber"]
    return "\n".join([*header, "", "", ""]) + text


def reports_router(blueprint: Blueprint) -> str:
    """``app/routers/reports.py``."""
    blocks: list[str] = []
    for report in blueprint.reports:
        declared = "".join(f", {p.name}: {_param_annotation(p)}" for p in _required_first(report))
        arguments = "".join(f", {p.name}={p.name}" for p in report.params)
        blocks.append(
            f'@router.get("{report.path.removeprefix("/api/reports")}", '
            f"response_model={report.schema_name})\n"
            f"def {report.name}(db: Db{declared}) -> {report.schema_name}:\n"
            f"    return get_{report.name}(db{arguments})\n"
        )
    text = "\n\n".join(blocks)
    schemas = sorted(report.schema_name for report in blueprint.reports)
    services = "\n".join(
        f"from app.services.reports.{name} import get_{name}"
        for name in sorted(report.name for report in blueprint.reports)
    )
    header = ['"""API endpoints for reports."""', ""]
    header += _stdlib_imports(text, ["Annotated"])
    header += [
        "",
        "from fastapi import APIRouter, Depends",
        "from sqlalchemy.orm import Session",
        "",
        "from app.core.database import get_db",
    ]
    if "Month" in "".join(_param_annotation(p) for r in blueprint.reports for p in r.params):
        header.append("from app.core.types import Month")
    header += [
        f"from app.schemas.reports import {', '.join(schemas)}",
        services,
        "",
        'router = APIRouter(prefix="/reports", tags=["Reports"])',
        "Db = Annotated[Session, Depends(get_db)]",
        "",
        "",
    ]
    return "\n".join(header) + text


def report_signature(report: Report) -> str:
    """Signature of the service function a developer has to write for ``report``."""
    keywords = "".join(f", {p.name}: {_plain_annotation(p)}" for p in _required_first(report))
    marker = ", *" if keywords else ""
    return f"def get_{report.name}(db: Session{marker}{keywords}) -> {report.schema_name}:"


def list_signature(entity: Entity) -> str:
    """Signature of the service function that lists records, with one keyword per filter."""
    keywords = "".join(
        f", {f.param}: {_service_annotation(entity, f)} | None = None" for f in entity.filters
    )
    marker = ", *" if keywords else ""
    return f"def list_{entity.resource}(db: Session{marker}{keywords}) -> list[{entity.name}]:"


def _service_annotation(entity: Entity, item: Filter) -> str:
    annotation = filter_annotation(entity, item)
    return "str" if annotation.startswith("Literal") or annotation == "Month" else annotation


def _required_first(report: Report) -> list[ReportParam]:
    return sorted(report.params, key=lambda p: not p.required)


def _param_annotation(param: ReportParam) -> str:
    base = _PARAM_TYPES[param.type]
    return base if param.required else f"{base} | None = None"


def _plain_annotation(param: ReportParam) -> str:
    base = "str" if param.type == "month" else _PARAM_TYPES[param.type]
    return base if param.required else f"{base} | None = None"


def string_list(values: list[str]) -> str:
    return "[" + ", ".join(literal(value) for value in values) + "]"


def literal(value: Json) -> str:
    """Python literal with double quotes, as the formatter writes it."""
    if isinstance(value, str):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return repr(value)


def _stdlib_imports(annotations: str, typing: list[str]) -> list[str]:
    lines = []
    if "dt." in annotations:
        lines.append("import datetime as dt")
    if "Decimal" in annotations:
        lines.append("from decimal import Decimal")
    lines.append(f"from typing import {', '.join(sorted(typing))}")
    return lines
