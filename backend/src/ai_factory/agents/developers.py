"""Backend and frontend developers: they write files and repair them.

Both follow the same procedure with different knowledge. An answer is only accepted after it has
been stored in the project, formatted, compiled and compared with its contract.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from ai_factory.agents.answers import ask_code
from ai_factory.agents.briefs import example_for, unit_brief
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.workbench import Workbench, question
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.generator.units import FileUnit
from ai_factory.quality.explanations import explain
from ai_factory.quality.inspection import check_file, check_source, format_file
from ai_factory.quality.python_imports import add_missing_imports, modules_of
from ai_factory.quality.tidy import exports_of, tidy
from ai_factory.workspace.files import Change, ProjectFiles

LONGEST_BACKEND_FILE = 2000
LONGEST_FRONTEND_FILE = 4000
"""In tokens. The longest files of the first real run had 536 and 1401. Without a limit that fits,
an answer that goes round in circles takes minutes to be discovered."""

_TIDY_ROUNDS = 3
"""Removing a value can leave an import without use, so once is not always enough."""


@dataclass(frozen=True)
class Order:
    """One file to write, with what the plan says about it."""

    blueprint: Blueprint
    requirements: RequirementsSpec
    unit: FileUnit
    notes: str = ""
    criteria: tuple[str, ...] = ()
    task_id: str | None = None


@dataclass(frozen=True)
class Repair:
    """What is wrong with a file that already exists."""

    failures: str
    diagnosis: str = ""
    related: tuple[str, ...] = field(default=())
    """Other files that help to understand the problem."""


def author_of(unit: FileUnit) -> AgentRole:
    return AgentRole.BACKEND_DEVELOPER if unit.kind.is_backend else AgentRole.FRONTEND_DEVELOPER


def write_file(bench: Workbench, order: Order) -> Change | None:
    prompt = "\n\n".join(
        part
        for part in (
            f"Write the file {order.unit.path}.",
            unit_brief(order.blueprint, order.requirements, bench.files, order.unit),
            _requirements_of(order),
            example_for(order.blueprint, order.unit),
            f"Now write the complete content of {order.unit.path}.",
        )
        if part
    )
    return _produce(bench, order, f"Write {order.unit.path}", prompt)


def repair_file(bench: Workbench, order: Order, repair: Repair) -> Change | None:
    path = order.unit.path
    language = order.unit.language
    related = "\n\n".join(
        f"{name}:\n```\n{bench.files.read(name).strip()}\n```"
        for name in repair.related
        if name != path and bench.files.exists(name)
    )
    # A rule can name the line, when a test only sees that the result is wrong.
    known = "\n".join(f"- {text}" for text in check_file(bench.tools, order.blueprint, order.unit))
    prompt = "\n\n".join(
        part
        for part in (
            f"The file {path} has a defect. This is its contract:",
            unit_brief(order.blueprint, order.requirements, bench.files, order.unit),
            _requirements_of(order),
            f"Related files, for reference:\n\n{related}" if related else "",
            f"Current content of {path}:\n```{language}\n{bench.files.read(path)}```",
            f"What fails:\n{repair.failures}",
            f"What the checks say about the current file:\n{known}" if known else "",
            f"Diagnosis:\n{repair.diagnosis}" if repair.diagnosis else "",
            (
                "Correct the cause in this file. Keep everything that already works: names, "
                "signatures and texts are part of the contract. The tests are right and cannot "
                f"change.\n\nWrite the complete corrected content of {path}."
            ),
        )
        if part
    )
    return _produce(bench, order, f"Repair {path}", prompt)


def _requirements_of(order: Order) -> str:
    lines = [
        f"- {criterion.sentence}"
        for identifier in order.criteria
        if (criterion := order.requirements.criterion(identifier)) is not None
    ]
    parts = []
    if lines:
        parts.append(
            "The user will check this behaviour, some of it in other files:\n" + "\n".join(lines)
        )
    if order.notes:
        parts.append(f"Notes of the plan: {order.notes}")
    return "\n\n".join(parts)


def _produce(bench: Workbench, order: Order, purpose: str, prompt: str) -> Change | None:
    unit, author = order.unit, author_of(order.unit)
    tools = bench.tools.for_task(order.task_id)
    original = bench.files.read(unit.path) if bench.files.exists(unit.path) else None
    correct = _mechanical_corrections(bench.files, unit)

    def check(code: str) -> list[str]:
        problems = check_source(unit, code)
        if problems:
            return explain(problems, code)
        for _ in range(_TIDY_ROUNDS):
            bench.files.write(unit.path, code, author=author)
            format_file(tools, unit)
            checked = bench.files.read(unit.path)
            problems = check_file(tools, order.blueprint, unit)
            code = correct(checked, problems)
            if not problems or code == checked:
                break
        return explain(problems, checked)

    longest = LONGEST_BACKEND_FILE if unit.kind.is_backend else LONGEST_FRONTEND_FILE
    ask_code(
        bench.gateway,
        question(author, purpose, prompt, task_id=order.task_id, max_output_tokens=longest),
        check,
    )
    return bench.files.describe(unit.path, original, author=author)


def _mechanical_corrections(files: ProjectFiles, unit: FileUnit) -> Callable[[str, list[str]], str]:
    """What has only one right answer never goes back to the model."""
    if unit.kind.is_backend:
        modules = modules_of(files)
        return lambda code, problems: add_missing_imports(code, problems, modules)
    exports = exports_of(files)
    return lambda code, problems: tidy(unit.path, code, problems, exports)
