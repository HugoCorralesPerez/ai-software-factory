"""Checks a file must pass before an agent's answer is accepted.

They take seconds, so the author gets precise feedback while the task is still fresh. Passing them
does not mean the file is right; it means it is worth running the test suites.
"""

import html
import json
import re

from ai_factory.domain.blueprint import Blueprint, FieldType, WidgetKind
from ai_factory.generator.units import FileUnit, UnitKind
from ai_factory.quality.contracts import probe_request
from ai_factory.sandbox.base import Execution
from ai_factory.workspace.tools import PROBE, ProjectTools

_PYTHON_PACKAGES = frozenset({"app", "fastapi", "pydantic", "sqlalchemy"})
_UNFINISHED = r"(?i){}.*\b(todo|fixme|placeholder|stub|not implemented)\b"
_FORBIDDEN_PYTHON = {
    r"\b(eval|exec|compile|__import__)\s*\(": "Dynamic code execution is not allowed.",
    r"^\s*(import|from)\s+(os|subprocess|sys|socket|shutil|pathlib|ctypes|importlib)\b": (
        "Business code has no access to the operating system."
    ),
    r"\btext\s*\(\s*f?[\"']": "Do not write raw SQL; use SQLAlchemy expressions.",
    r"#\s*(noqa|type:\s*ignore)": "Fix the problem instead of silencing the checker.",
    _UNFINISHED.format("#"): "This is unfinished. Write the code that does the work.",
    r"\bNotImplementedError\b": "This is unfinished. Write the code that does the work.",
    r"\w\)?\s&\s": (
        "Join conditions with and_(first, second). Python applies & before == and <, so it says "
        "something else."
    ),
}
_FORBIDDEN_TSX = {
    _UNFINISHED.format("(//|/[*])"): "This is unfinished. Write the code that does the work.",
    r"dangerouslySetInnerHTML": "Never insert raw HTML.",
    r"\beval\s*\(|new\s+Function\s*\(": "Dynamic code execution is not allowed.",
    r"@ts-(ignore|nocheck|expect-error)|oxlint-disable|eslint-disable": (
        "Fix the problem instead of silencing the checker."
    ),
    r":\s*any\b|\bas\s+any\b|<any>": "Do not use the type 'any'.",
    r"\bfetch\s*\(|XMLHttpRequest": "Use the hooks of src/api instead of calling the API directly.",
    r"\b(localStorage|sessionStorage)\b": "Data belongs to the API, not to the browser.",
}
_COMPONENT_OF = {
    WidgetKind.STAT: "StatCard",
    WidgetKind.BAR_CHART: "BarChart",
    WidgetKind.LINE_CHART: "LineChart",
    WidgetKind.DONUT_CHART: "DonutChart",
    WidgetKind.PROGRESS: "ProgressBar",
}
_TSX_PACKAGES = frozenset({"react", "react-router"})
_TSC_ERROR = re.compile(r"^(?P<file>\S+?)\((?P<line>\d+),\d+\): error TS\d+: (?P<message>.+)$")


def check_source(unit: FileUnit, code: str) -> list[str]:
    """Rules that need nothing but the text."""
    rules = _FORBIDDEN_PYTHON if unit.kind.is_backend else _FORBIDDEN_TSX
    problems = [
        f"Line {number}: {message}"
        for pattern, message in rules.items()
        for number, line in enumerate(code.splitlines(), start=1)
        if re.search(pattern, line)
    ]
    problems += _python_imports(code) if unit.kind.is_backend else _tsx_imports(code)
    return problems


def _python_imports(code: str) -> list[str]:
    import sys  # noqa: PLC0415

    modules = re.findall(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", code, re.MULTILINE)
    unknown = sorted(set(modules) - _PYTHON_PACKAGES - sys.stdlib_module_names)
    return [f"'{name}' is not a dependency of the project." for name in unknown]


def _tsx_imports(code: str) -> list[str]:
    modules = re.findall(r"""\bfrom\s+["']([^"']+)["']""", code)
    unknown = sorted({m for m in modules if not m.startswith(".")} - _TSX_PACKAGES)
    return [f"'{name}' may not be imported here." for name in unknown]


def format_file(tools: ProjectTools, unit: FileUnit) -> None:
    """Apply the project's style. Failures are ignored: the checks explain them better."""
    if unit.kind.is_backend:
        path = unit.path.removeprefix("backend/")
        tools.ruff("Format", "format", "--quiet", path)
        # `class Kind(str, Enum)` has one modern spelling, StrEnum. No need to ask a model for it.
        corrections = ("--fix", "--unsafe-fixes", "--quiet", "--select", "I,F401,UP042")
        tools.ruff("Tidy up imports", "check", *corrections, path)
        tools.ruff("Format", "format", "--quiet", path)
    else:
        path = unit.path.removeprefix("frontend/")
        directory = (tools.root / unit.path).parent
        tools.node(
            "Format", "prettier", ["--write", path, "--log-level", "warn"], writable=[directory]
        )


def check_file(tools: ProjectTools, blueprint: Blueprint, unit: FileUnit) -> list[str]:
    """Compile and lint one file, and compare it with its contract."""
    if unit.kind.is_backend:
        return _check_python(tools, blueprint, unit)
    code = (tools.root / unit.path).read_text(encoding="utf-8")
    return [
        *_check_tsx(tools, unit),
        *design_problems(blueprint, unit, code),
        *_days_as_months(blueprint, code),
    ]


def _days_as_months(blueprint: Blueprint, code: str) -> list[str]:
    """Both are text for the compiler, and on the screen it would say 'Invalid Date'."""
    fields = [field for entity in blueprint.entities for field in entity.fields]
    days = {field.name for field in fields if field.type in {FieldType.DATE, FieldType.DATETIME}}
    days -= {field.name for field in fields if field.type is FieldType.MONTH}
    return [
        f"Line {number}: '{name}' is a day. Show it with formatDate; formatMonth is for months."
        for number, line in enumerate(code.splitlines(), start=1)
        for name in re.findall(r"\bformatMonth\([\w.?!]*\.(\w+)[?!]*\)", line)
        if name in days
    ]


def design_problems(blueprint: Blueprint, unit: FileUnit, code: str) -> list[str]:
    """What the design has and the screen does not, and the other way round."""
    if unit.kind not in {UnitKind.FORM, UnitKind.PAGE}:
        return []
    return _missing_texts(blueprint, unit, code) + _undesigned_figures(blueprint, unit, code)


def _check_python(tools: ProjectTools, blueprint: Blueprint, unit: FileUnit) -> list[str]:
    path = unit.path.removeprefix("backend/")
    lint = tools.ruff("Lint", "check", "--output-format", "json", path)
    problems = _ruff_problems(lint)
    if any("syntax" in problem.lower() for problem in problems):
        return problems
    request = json.dumps(probe_request(blueprint, unit))
    probe = tools.python("Contract probe", [PROBE, request], readable=[PROBE])
    return problems + _probe_problems(probe)


def _ruff_problems(result: Execution) -> list[str]:
    try:
        found = json.loads(result.stdout or "[]")
    except json.JSONDecodeError:
        return [f"The linter failed: {result.last_words()}"]
    return [
        f"Line {item['location']['row']}: {item['message']} ({item['code'] or 'syntax error'})"
        for item in found
    ]


def _probe_problems(result: Execution) -> list[str]:
    for line in reversed(result.stdout.splitlines()):
        if line.startswith("PROBE "):
            problems: list[str] = json.loads(line.removeprefix("PROBE "))
            return problems
    return [f"The module could not be checked: {result.last_words()}"]


def _check_tsx(tools: ProjectTools, unit: FileUnit) -> list[str]:
    path = unit.path.removeprefix("frontend/")
    types = tools.node("Type check", "tsc", ["--noEmit", "--pretty", "false"])
    problems = tsc_problems(types, path)
    lint = tools.node("Lint", "oxlint", ["--deny-warnings", "--format", "json", path])
    return problems + _oxlint_problems(lint)


def _missing_texts(blueprint: Blueprint, unit: FileUnit, code: str) -> list[str]:
    """Titles and labels of the design that nobody would find on the screen."""
    written = html.unescape(code)
    titles, labels = _designed_texts(blueprint, unit)
    return [
        *(
            f'"{text}" is missing. The design has {what} with that exact title.'
            for text, what in titles.items()
            if not re.search(rf"[\"'`]{re.escape(text)}[\"'`]|>\s*{re.escape(text)}\s*<", written)
        ),
        *(
            f'No control has label="{text}". The design has one, with that label.'
            for text in labels
            if not re.search(rf"\blabel\s*[=:]\s*{{?\s*[\"'`]{re.escape(text)}[\"'`]", written)
        ),
    ]


def _undesigned_figures(blueprint: Blueprint, unit: FileUnit, code: str) -> list[str]:
    """Figures and charts that nobody asked for, so no test would look at what they say."""
    if unit.kind is not UnitKind.PAGE:
        return []
    page = next(page for page in blueprint.pages if page.name == unit.source)
    designed = {widget.kind for widget in page.widgets}
    return [
        f"The design of this page has no {component}. Remove it and what only it needs."
        for kind, component in _COMPONENT_OF.items()
        if kind not in designed and re.search(rf"<{component}\b", code)
    ]


def _designed_texts(blueprint: Blueprint, unit: FileUnit) -> tuple[dict[str, str], list[str]]:
    """What has each title, and the labels of the controls."""
    if unit.kind is UnitKind.FORM:
        entity = blueprint.entity(unit.source)
        return {}, [field.label for field in entity.fields] if entity else []
    page = next(page for page in blueprint.pages if page.name == unit.source)
    titles, labels = {page.title: "a page"}, []
    for widget in page.widgets:
        if widget.kind is WidgetKind.FILTERS:
            entity = blueprint.entity(widget.source)
            labels += [item.label for item in entity.filters] if entity else []
        elif widget.kind is not WidgetKind.FORM:
            titles[widget.title] = f"a {widget.kind.value.replace('_', ' ')}"
    return titles, labels


def tsc_problems(result: Execution, path: str) -> list[str]:
    """Errors of one file; the rest of the project may not be written yet."""
    problems: list[str] = []
    current = False
    for line in result.stdout.splitlines():
        match = _TSC_ERROR.match(line)
        if match:
            current = match["file"] == path
            if current:
                problems.append(f"Line {match['line']}: {match['message']}")
        elif current and line.startswith("  ") and problems[-1].count("\n") < 3:
            # Indented lines explain the error above; the first ones are the useful ones.
            problems[-1] += f"\n{line.rstrip()}"
    if not problems and result.outcome != "exited":
        return [f"The compiler did not finish: {result.last_words()}"]
    return problems


def _oxlint_problems(result: Execution) -> list[str]:
    try:
        found = json.loads(result.stdout or "{}").get("diagnostics", [])
    except json.JSONDecodeError:
        return [f"The linter failed: {result.last_words()}"]
    problems = []
    for item in found:
        labels = item.get("labels") or [{}]
        line = labels[0].get("span", {}).get("line")
        where = f"Line {line}: " if line else ""
        help_text = f" {item['help']}" if item.get("help") else ""
        problems.append(f"{where}{item['message']}{help_text} ({item.get('code', 'lint')})")
    return problems
