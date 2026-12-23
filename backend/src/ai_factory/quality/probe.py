"""Check one backend module against its contract. Runs inside the sandbox.

Usage: python probe.py '<json request>'   (current directory: the backend of the project)

Imports the module, compares names, columns, fields and signatures with what the blueprint says and
calls the functions: with an empty database, with a few records, and to create, change and delete a
record. Prints a JSON list of problems, each one written for the developer who has to fix it.

This file only depends on the packages of the generated application, never on the platform.
"""

# ruff: noqa: T201, PLC0415 - a standalone script that reports through its output

import contextlib
import importlib
import inspect
import json
import sys
import traceback
import types
import warnings
from typing import Any

sys.path.insert(0, ".")

Request = dict[str, Any]


def _wrong_column(column: Any, kind: str) -> str | None:
    """A table with a wrong type breaks the files that use it, and their authors get the blame."""
    import datetime as dt
    from decimal import Decimal

    from sqlalchemy.dialects import sqlite
    from sqlalchemy.types import NullType

    if isinstance(column.type, NullType):
        return None  # a reference takes its type from the other table
    stored, spelled = {
        "string": (str, "String(<max length>)"),
        "text": (str, "Text"),
        "integer": (int, "Integer"),
        "decimal": (Decimal, "Numeric(12, 2)"),
        "boolean": (bool, "Boolean"),
        "date": (dt.date, "Date"),
        "datetime": (dt.datetime, "DateTime"),
        "month": (str, "String(7)"),
        "enum": (str, "String(40)"),
        "reference": (int, "Integer"),
    }[kind]
    try:
        found = column.type.python_type
        column.type.compile(dialect=sqlite.dialect())
    except Exception:
        found = None
    if found is stored or (stored is str and found is not None and issubclass(found, str)):
        return None
    return f"Column {column.name} holds a {kind}: its type must be {spelled}, not {column.type!r}."


def check_model(module: Any, request: Request) -> list[str]:
    from sqlalchemy import UniqueConstraint

    name = request["class"]
    cls = getattr(module, name, None)
    if cls is None:
        return [f"The module must define the class {name}."]
    table = getattr(cls, "__table__", None)
    if table is None:
        return [f"{name} must inherit from Base and define __tablename__."]
    problems = []
    if table.name != request["table"]:
        problems.append(f'__tablename__ must be "{request["table"]}", not "{table.name}".')
    expected = {"id": {"nullable": False}, **request["columns"]}
    problems += _compare_names("column", set(table.columns.keys()), set(expected))
    unique = {
        tuple(sorted(column.name for column in constraint.columns))
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    for column in table.columns:
        rule = expected.get(column.name)
        if rule is None or column.name == "id":
            continue
        if wrong := _wrong_column(column, rule["type"]):
            problems.append(wrong)
        if bool(column.nullable) != rule["nullable"]:
            wanted = "optional (nullable)" if rule["nullable"] else "required (not nullable)"
            problems.append(f"Column {column.name} must be {wanted}.")
        targets = {key.target_fullname for key in column.foreign_keys}
        if targets != ({rule["target"]} if rule.get("target") else set()):
            problems.append(f"Column {column.name} must reference {rule.get('target')}.")
        if rule.get("unique") and not column.unique and (column.name,) not in unique:
            problems.append(f"Column {column.name} must be unique.")
    together = tuple(sorted(request["unique_together"]))
    if together and together not in unique:
        problems.append(f"The table needs a UniqueConstraint on {', '.join(together)}.")
    return problems


def check_schemas(module: Any, request: Request) -> list[str]:
    from pydantic import BaseModel

    problems = []
    fields = request["fields"]
    for name in request["classes"]:
        cls = getattr(module, name, None)
        if not (inspect.isclass(cls) and issubclass(cls, BaseModel)):
            problems.append(f"The module must define the Pydantic model {name}.")
            continue
        reading = name.endswith("Read")
        expected = set(fields) | ({"id"} if reading else set())
        problems += [
            f"{name}: {problem}"
            for problem in _compare_names("field", set(cls.model_fields), expected)
        ]
        if reading and not cls.model_config.get("from_attributes"):
            problems.append(f"{name} needs model_config = ConfigDict(from_attributes=True).")
        if reading:
            continue
        for field_name, required in fields.items():
            field = cls.model_fields.get(field_name)
            if field is not None and field.is_required() != required:
                wanted = "required" if required else "optional, with None as default"
                problems.append(f"{name}.{field_name} must be {wanted}.")
    if not problems and request["valid"] is not None:
        cls = getattr(module, request["classes"][0])
        try:
            cls.model_validate(request["valid"])
        except ValueError as error:
            problems.append(f"{cls.__name__} rejects valid data {request['valid']}: {error}")
    return problems


def check_functions(module: Any, request: Request) -> list[str]:
    problems = []
    for name, call in request["functions"].items():
        function = getattr(module, name, None)
        if not callable(function):
            problems.append(f"The module must define the function {name}.")
            continue
        positional = [object()] * call["positional"]
        try:
            inspect.signature(function).bind(*positional, **dict.fromkeys(call["keywords"]))
        except TypeError as error:
            problems.append(f"{name} does not accept the agreed arguments: {error}.")
    return problems or _call_functions(module, request) or _follow_a_record(module, request)


def _call_functions(module: Any, request: Request) -> list[str]:
    from app.core.database import Base, build_engine

    with build_engine("sqlite://").connect() as connection:
        Base.metadata.create_all(connection)
        problems = _problems_of(module, request["calls"], connection, "on an empty database")
        if problems:
            return problems
        _store(request["records"], Base.metadata.tables, connection)
        return _problems_of(
            module, request["calls_with_records"], connection, "when there are records"
        )


def _problems_of(
    module: Any, calls: list[dict[str, Any]], connection: Any, situation: str
) -> list[str]:
    from app.core.errors import NotFoundError
    from sqlalchemy.orm import Session

    # Two tables without a condition that connects them: SQLAlchemy only warns about it.
    warnings.filterwarnings("error", message=".*cartesian product")
    problems = []
    for call in calls:
        function = getattr(module, call["function"])
        shown = f"{call['function']}({', '.join(['db', *map(repr, call['args'])])}, ...)"
        with Session(connection) as db:
            try:
                result = function(db, *call["args"], **_typed(call["keywords"]))
            except NotFoundError:
                if call["expect"] != "not_found":
                    problems.append(f"{shown} raised NotFoundError {situation}.")
            except Exception:
                problems.append(f"{shown} fails {situation}:\n{_own_frames()}")
            else:
                problems += _judge(shown, result, call["expect"])
    return problems


def _follow_a_record(module: Any, request: Request) -> list[str]:
    """Create, change and delete a record. Each step has its own session, like each request has."""
    from app.core.database import Base, build_engine
    from app.core.errors import AppError
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    life = request.get("life")
    if life is None:
        return []
    schemas = importlib.import_module(life["schemas"])
    engine = build_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        _store(life["records"], Base.metadata.tables, connection)
    model = next(m.class_ for m in Base.registry.mappers if m.class_.__name__ == life["class"])
    key = 1
    for step in life["steps"]:
        function = getattr(module, step["function"])
        sent = step["values"] and getattr(schemas, step["schema"]).model_validate(step["values"])
        arguments = [] if step["creates"] else [key]
        with Session(engine, expire_on_commit=False) as db:
            try:
                result = function(db, *arguments, *([sent] if sent else []))
            except AppError:
                # A rule of the business may refuse the sample. The tests have the last word.
                return []
            except Exception:
                return [f"{step['function']} fails with valid data:\n{_own_frames()}"]
        if sent and not isinstance(result, model):
            found = type(result).__name__
            return [f"{step['function']} must return the stored {life['class']}, not {found}."]
        key = result.id if step["creates"] else key
        with Session(engine) as db:
            if problems := _compare_stored(step["function"], db.get(model, key), sent):
                return problems
    return []


def _compare_stored(name: str, stored: Any, sent: Any) -> list[str]:
    if sent is None:
        return [f"{name} does not delete the record. Is db.commit() missing?"] if stored else []
    if stored is None:
        return [f"{name} does not store the record. Is db.commit() missing?"]
    return [
        f"{name} received {field}={value!r} but stored {getattr(stored, field)!r}."
        for field, value in sent.model_dump().items()
        if _without_zone(getattr(stored, field)) != _without_zone(value)
    ]


def _without_zone(value: Any) -> Any:
    """SQLite does not keep the time zone."""
    return value.replace(tzinfo=None) if getattr(value, "tzinfo", None) else value


def _store(records: list[dict[str, Any]], tables: Any, connection: Any) -> None:
    from sqlalchemy.exc import IntegrityError

    for record in records:
        # Two samples may be equal in something that has to be unique. One of them is enough.
        with contextlib.suppress(IntegrityError):
            connection.execute(tables[record["table"]].insert().values(_typed(record["values"])))


def _judge(shown: str, result: Any, expect: str) -> list[str]:
    if expect == "not_found":
        return [f"{shown} must raise NotFoundError when the record does not exist."]
    if expect == "empty_list":
        return [] if result == [] else [f"{shown} must return an empty list, not {result!r}."]
    if expect == "records":
        right = isinstance(result, list) and result
        return [] if right else [f"{shown} must return the stored records, not {result!r}."]
    found = type(result).__name__
    return [] if found == expect else [f"{shown} must return {expect}, not {found}."]


def _typed(keywords: dict[str, Any]) -> dict[str, Any]:
    import datetime as dt
    from decimal import Decimal

    convert: dict[str, Any] = {
        "date": dt.date.fromisoformat,
        "datetime": dt.datetime.fromisoformat,
        "decimal": Decimal,
    }
    return {
        name: convert[value["type"]](value["value"]) if isinstance(value, dict) else value
        for name, value in keywords.items()
    }


def _use_bare_package(name: str) -> None:
    """Make ``name`` importable without running its ``__init__``.

    That file imports every module of the package, and some are still to be written.
    """
    package = types.ModuleType(name)
    package.__path__ = [name.replace(".", "/")]
    sys.modules[name] = package


def _compare_names(kind: str, found: set[str], expected: set[str]) -> list[str]:
    problems = []
    if missing := sorted(expected - found):
        problems.append(f"Missing {kind}s: {', '.join(missing)}.")
    if extra := sorted(found - expected):
        problems.append(f"Unexpected {kind}s: {', '.join(extra)}. Follow the contract exactly.")
    return problems


def _own_frames() -> str:
    """The error and the lines of the application that led to it, without library noise."""
    kind, error, trace = sys.exc_info()
    frames = [
        f"  {frame.filename.rpartition('/app/')[2]}:{frame.lineno}: {frame.line}"
        for frame in traceback.extract_tb(trace)
        if "/app/" in frame.filename and "site-packages" not in frame.filename
    ]
    message = str(error).split("\n(Background on this error")[0][:800]
    return "\n".join([*frames[-4:], f"  {kind.__name__ if kind else 'Error'}: {message}"])


CHECKS = {"model": check_model, "schemas": check_schemas, "functions": check_functions}


def main() -> None:
    request = json.loads(sys.argv[1])
    _use_bare_package("app.models")
    try:
        for name in request["preload"]:
            importlib.import_module(name)
        module = importlib.import_module(request["module"])
    except Exception:
        problems = [f"The module cannot be imported:\n{_own_frames()}"]
    else:
        problems = CHECKS[request["check"]](module, request)
    print("PROBE " + json.dumps(problems))


if __name__ == "__main__":
    main()
