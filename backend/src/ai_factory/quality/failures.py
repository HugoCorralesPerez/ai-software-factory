"""From "a test fails" to "these files may be the cause, and this is what their author must know".

No model is involved. The stack trace, the static checkers and the contract usually point at one or
two files; only when several remain does the QA Engineer have to choose.
"""

import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass

from ai_factory.domain.blueprint import Blueprint, Entity
from ai_factory.generator.units import (
    all_units,
    form_unit,
    model_unit,
    page_unit,
    report_unit,
    schemas_unit,
    service_unit,
)
from ai_factory.quality.results import Case, SuiteName
from ai_factory.workspace.files import ProjectFiles, digest

_MAX_REPORT = 3500
_REQUEST = re.compile(r"client\.(?:get|post|put|delete)\(\s*f?\"(/api/[^\"?]*)")
_FORM_TESTS = ("creates ", "edits ", "does not send ", "keeps the form ")


@dataclass(frozen=True)
class Failure:
    case: Case
    suspects: tuple[str, ...]
    """Files written by agents that may contain the cause, the most likely one first."""
    test_source: str = ""

    @property
    def signature(self) -> str:
        """The same for the same problem, even if line numbers or values change."""
        text = re.sub(r"\d+", "#", self.case.message)
        return digest(f"{self.case.identity}|{text}")[:16]

    def explain(self) -> str:
        """Everything a developer needs to understand the failure."""
        case = self.case
        where = f"{case.file}, line {case.line}" if case.line else case.file
        parts = [f"{case.name} ({where})", case.message]
        if self.test_source:
            parts.append(f"The test:\n{self.test_source}")
        if case.details and case.details.strip() != case.message.strip():
            parts.append(f"Output:\n{_middle_cut(case.details)}")
        return "\n".join(part for part in parts if part)


def analyse(blueprint: Blueprint, files: ProjectFiles, cases: Iterable[Case]) -> list[Failure]:
    return [
        Failure(case, tuple(_suspects(blueprint, files, case)), source_of_test(files, case))
        for case in cases
    ]


def _suspects(blueprint: Blueprint, files: ProjectFiles, case: Case) -> list[str]:
    written = {unit.path for unit in all_units(blueprint)}
    traced = [path for path, _ in reversed(case.frames) if path in written]
    if traced:
        # The error was raised inside this file: there is nothing to guess.
        return traced[:1]
    candidates = [case.file, *_related(blueprint, files, case)]
    return list(dict.fromkeys(path for path in candidates if path in written))


def _related(blueprint: Blueprint, files: ProjectFiles, case: Case) -> list[str]:
    """Files a test exercises, according to its name and place."""
    paths = _behind_factories(blueprint, files, case)
    if case.suite is SuiteName.ACCEPTANCE:
        paths += _behind_requests(blueprint, files, case)
    elif case.file == "backend/tests/api/test_reports.py":
        paths += [
            report_unit(report).path
            for report in blueprint.reports
            if case.name.startswith(f"test_{report.name}_")
        ]
    elif case.file.startswith("backend/tests/"):
        paths += _behind_resource_test(blueprint, case)
    elif case.file.startswith("frontend/"):
        paths += _behind_page(blueprint, case)
    return paths


def _behind_factories(blueprint: Blueprint, files: ProjectFiles, case: Case) -> list[str]:
    """Resource a test was preparing when it failed, before checking anything itself."""
    path = "backend/tests/factories.py"
    lines = [line for file, line in case.frames if file == path]
    if not lines:
        return []
    paths: list[str] = []
    for node in ast.parse(files.read(path)).body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("create_"):
            entity = blueprint.entity(node.name.removeprefix("create_"))
            involved = any(node.lineno <= line <= (node.end_lineno or 0) for line in lines)
            if entity is not None and involved:
                paths += _resource_files(entity)
    return paths


def _behind_resource_test(blueprint: Blueprint, case: Case) -> list[str]:
    match = re.fullmatch(r"backend/tests/(?:unit|api)/test_(\w+?)(_schemas)?\.py", case.file)
    entity = blueprint.entity(match[1]) if match else None
    if match is None or entity is None:
        return []
    if match[2]:
        return [schemas_unit(entity).path]
    other = blueprint.entity(case.name.partition("_used_by_")[2])
    return _resource_files(entity) + (_resource_files(other) if other else [])


def _resource_files(entity: Entity) -> list[str]:
    return [service_unit(entity).path, schemas_unit(entity).path, model_unit(entity).path]


def _behind_page(blueprint: Blueprint, case: Case) -> list[str]:
    for page in blueprint.pages:
        own_test = case.file == f"frontend/src/pages/{page.component}.test.tsx"
        in_menu = case.file == "frontend/src/App.test.tsx" and page.title in case.name
        if own_test or in_menu:
            paths = [page_unit(page).path]
            entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
            if entity is not None and own_test:
                form = form_unit(entity).path
                paths = [form, *paths] if case.name.startswith(_FORM_TESTS) else [*paths, form]
            return paths
    return []


def _behind_requests(blueprint: Blueprint, files: ProjectFiles, case: Case) -> list[str]:
    """Files that answer the request that failed. The ones before it did what was expected."""
    if not files.exists(case.file) or not case.line:
        return []
    source = files.read(case.file).splitlines()[: case.line]
    start = max((i for i, line in enumerate(source) if line.startswith("def ")), default=0)
    urls = _REQUEST.findall("\n".join(source[start:]))
    if not urls:
        return []
    url = urls[-1]
    report = next((r for r in blueprint.reports if r.path == url), None)
    if report is not None:
        return [report_unit(report).path]
    entity = next((e for e in blueprint.entities if f"{url}/".startswith(f"{e.path}/")), None)
    return _resource_files(entity) if entity else []


# The test itself ----------------------------------------------------------------------------------


def source_of_test(files: ProjectFiles, case: Case) -> str:
    """Code of the test that failed. It says better than any message what was expected."""
    if not case.file or not files.exists(case.file):
        return ""
    source = files.read(case.file)
    if case.file.endswith(".py") and "/tests/" in case.file:
        return _python_test(source, case.name.partition("[")[0])
    if case.file.endswith(".test.tsx"):
        return _tsx_test(source, case.name)
    return ""


def _python_test(source: str, name: str) -> str:
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(source, node) or ""
    return ""


def _tsx_test(source: str, name: str) -> str:
    start = source.find(f'test("{name}"')
    if start < 0:
        return ""
    end = source.find("\n});", start)
    return source[start : end + 4]


def _middle_cut(text: str) -> str:
    """Both ends of an output say more than its middle."""
    if len(text) <= _MAX_REPORT:
        return text.strip()
    half = _MAX_REPORT // 2
    return f"{text[:half].rstrip()}\n[...]\n{text[-half:].lstrip()}"
