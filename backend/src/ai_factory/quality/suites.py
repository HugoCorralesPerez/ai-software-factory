"""Run the test suites of a generated project and read what they say.

Nothing here interprets a result: a suite either produces a report the platform can read, with all
the tests it should contain, or it counts as an error. Silence is never a pass.
"""

import ast
import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ai_factory.domain.blueprint import Blueprint
from ai_factory.generator.units import all_units
from ai_factory.quality.inspection import design_problems
from ai_factory.quality.results import Case, CaseStatus, SuiteName, SuiteResult
from ai_factory.sandbox.base import Execution
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools

PLUGINS = Path(__file__).parent / "plugins"
_MAX_DETAILS = 6000

_TSC_ERROR = re.compile(
    r"^(?P<file>\S+?)\((?P<line>\d+),\d+\): error (?P<code>TS\d+): (?P<text>.+)$"
)
_VITE_FILE = re.compile(r"\bsrc/[\w./-]+\.(?:tsx?|css)\b")
_VITEST_NAME = re.compile(r'^\s*test\("((?:[^"\\]|\\.)*)"', re.MULTILINE)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_LIBRARY_STEP = re.compile(r"^\s+at .*(?:node_modules|node:)")
_SOURCE_STEP = re.compile(r"\b(frontend/src/[\w./-]+\.tsx?):(\d+)")
_UNLOADABLE = "The tests of this file can be loaded"


def run_backend(
    tools: ProjectTools, files: ProjectFiles, _blueprint: Blueprint
) -> list[SuiteResult]:
    """Static checks, then every pytest test in one go, split in contract and acceptance tests."""
    return [run_backend_static(tools), *run_pytest(tools, files)]


def run_frontend(
    tools: ProjectTools, files: ProjectFiles, blueprint: Blueprint
) -> list[SuiteResult]:
    static = run_frontend_static(tools, files, blueprint)
    return [static, run_vitest(tools, files), run_build(tools)]


def run_code_suites(
    tools: ProjectTools, files: ProjectFiles, blueprint: Blueprint
) -> list[SuiteResult]:
    """Everything that does not need the application to be running. Both halves run at once."""
    halves: list[Callable[[ProjectTools, ProjectFiles, Blueprint], list[SuiteResult]]] = [
        run_backend,
        run_frontend,
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(half, tools, files, blueprint) for half in halves]
        return [suite for result in results for suite in result.result()]


# Backend ------------------------------------------------------------------------------------------


def run_backend_static(tools: ProjectTools) -> SuiteResult:
    name = SuiteName.BACKEND_STATIC
    lint = tools.ruff("Lint the backend", "check", "--output-format", "json", ".")
    style = tools.ruff("Check the format of the backend", "format", "--check", ".")
    duration = lint.duration_ms + style.duration_ms
    try:
        found = json.loads(lint.stdout)
    except json.JSONDecodeError:
        return SuiteResult.error(name, f"Ruff failed: {lint.explain()}", duration_ms=duration)
    if style.exit_code not in {0, 1}:
        return SuiteResult.error(name, f"Ruff failed: {style.explain()}", duration_ms=duration)
    root = f"{tools.root}/"
    problems: dict[str, list[tuple[int, str]]] = {}
    for item in found:
        path = item["filename"].removeprefix(root)
        line = item["location"]["row"]
        text = f"Line {line}: {item['message']} ({item['code'] or 'syntax error'})"
        problems.setdefault(path, []).append((line, text))
    unformatted = [
        "backend/" + line.removeprefix("Would reformat: ")
        for line in style.stdout.splitlines()
        if line.startswith("Would reformat: ")
    ]
    cases = _static_cases(name, "Lint", problems) + _style_case(name, unformatted)
    return SuiteResult.from_cases(name, cases, duration_ms=duration)


def run_pytest(tools: ProjectTools, files: ProjectFiles) -> list[SuiteResult]:
    reports = _reports_directory(tools)
    target, coverage = reports / "pytest.json", reports / "coverage.json"
    _forget(target, coverage)
    execution = tools.python(
        "Backend tests",
        [
            "-m", "pytest", "-p", "no:cacheprovider", "-p", "factory_report", "--tb=short",
            "--cov=app", f"--cov-report=json:{coverage}", "--cov-report=",
        ],
        writable=[reports],
        readable=[PLUGINS],
        env={
            "PYTHONPATH": str(PLUGINS),
            "FACTORY_REPORT": str(target),
            "COVERAGE_FILE": str(reports / "coverage.data"),
        },
    )  # fmt: skip
    names = [SuiteName.BACKEND, SuiteName.ACCEPTANCE]
    content = _read_json(target)
    if content is None:
        reason = f"Pytest did not finish: {execution.last_words()}"
        return [
            SuiteResult.error(name, reason, duration_ms=execution.duration_ms) for name in names
        ]
    cases = [_pytest_case(tools.root, test) for test in content["tests"]]
    cases += [_collection_error(error) for error in content["errors"]]
    measured = (_read_json(coverage) or {}).get("totals", {}).get("percent_covered")
    missing = _missing_python_tests(files, cases)
    results = []
    for name in names:
        chosen = [case for case in cases if case.suite is name]
        lost = [test for test in missing if _pytest_suite(test) is name]
        if lost:
            reason = f"{len(lost)} tests were not executed, for example {lost[0]}"
            results.append(SuiteResult.error(name, reason, duration_ms=execution.duration_ms))
        elif not chosen:
            results.append(SuiteResult.not_run(name, "There are no tests of this kind"))
        else:
            results.append(
                SuiteResult.from_cases(
                    name,
                    chosen,
                    duration_ms=sum(case.duration_ms for case in chosen),
                    coverage=measured if name is SuiteName.BACKEND else None,
                )
            )
    return results


def _pytest_suite(path: str) -> SuiteName:
    return SuiteName.ACCEPTANCE if "/acceptance/" in path else SuiteName.BACKEND


def _pytest_case(root: Path, test: dict[str, Any]) -> Case:
    path = f"backend/{test['file']}"
    frames = [(f"backend/{file}", int(line)) for file, line in test["frames"]]
    in_test = [line for file, line in frames if file == path]
    return Case(
        suite=_pytest_suite(path),
        name=test["name"],
        status=CaseStatus(test["status"]),
        file=path,
        line=in_test[-1] if in_test else test["line"],
        duration_ms=round(test["seconds"] * 1000),
        message=_first_lines(_anonymous(root, test["message"])),
        details=_anonymous(root, test["details"])[-_MAX_DETAILS:],
        frames=tuple(frames),
    )


def _collection_error(error: dict[str, str]) -> Case:
    path = f"backend/{error['file']}" if error["file"] else "backend/tests"
    lines = [line for line in error["details"].splitlines() if line.startswith("E ")]
    frames = re.findall(r"^(app/[\w/]+\.py):(\d+)", error["details"], re.MULTILINE)
    return Case(
        suite=_pytest_suite(path),
        name=_UNLOADABLE,
        status=CaseStatus.FAILED,
        blocks_others=True,
        file=path,
        message=_first_lines("\n".join(line[1:].strip() for line in lines[-3:])),
        details=error["details"][-_MAX_DETAILS:],
        frames=tuple((f"backend/{file}", int(line)) for file, line in frames),
    )


def _missing_python_tests(files: ProjectFiles, cases: list[Case]) -> list[str]:
    """Tests that exist in the project and are absent from the report."""
    reported = {f"{case.file}::{case.name.partition('[')[0]}" for case in cases}
    broken = {case.file for case in cases if case.status is CaseStatus.FAILED and not case.line}
    missing = []
    for path in files.paths():
        if not re.fullmatch(r"backend/tests/.+/test_\w+\.py", path) or path in broken:
            continue
        tests = [
            f"{path}::{node.name}"
            for node in ast.parse(files.read(path)).body
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
        ]
        missing += [test for test in tests if test not in reported]
    return missing


# Frontend -----------------------------------------------------------------------------------------


def run_frontend_static(
    tools: ProjectTools, files: ProjectFiles, blueprint: Blueprint
) -> SuiteResult:
    name = SuiteName.FRONTEND_STATIC
    types = tools.node("Check the types of the frontend", "tsc", ["--noEmit", "--pretty", "false"])
    lint = tools.node("Lint the frontend", "oxlint", ["--deny-warnings", "--format", "json", "src"])
    style = tools.node("Check the format of the frontend", "prettier", ["--list-different", "src"])
    duration = types.duration_ms + lint.duration_ms + style.duration_ms
    for execution in (types, lint, style):
        if execution.outcome != "exited":
            return SuiteResult.error(name, execution.last_words(), duration_ms=duration)
    try:
        diagnostics = json.loads(lint.stdout)["diagnostics"]
    except (json.JSONDecodeError, KeyError):
        reason = f"Oxlint failed: {lint.explain()}"
        return SuiteResult.error(name, reason, duration_ms=duration)
    wrong_types = _type_errors(types)
    if types.exit_code != 0 and not wrong_types:
        return SuiteResult.error(name, types.last_words(), duration_ms=duration)
    smells: dict[str, list[tuple[int, str]]] = {}
    for item in diagnostics:
        labels = item.get("labels") or [{}]
        line = labels[0].get("span", {}).get("line") or 1
        text = f"Line {line}: {item['message']} ({item.get('code', 'lint')})"
        smells.setdefault(f"frontend/{item['filename']}", []).append((line, text))
    unformatted = [f"frontend/{line.strip()}" for line in style.stdout.splitlines() if line.strip()]
    cases = [
        *_static_cases(name, "Types", wrong_types),
        *_static_cases(name, "Lint", smells),
        *_style_case(name, unformatted),
        *_static_cases(name, "Design", _design_differences(files, blueprint)),
    ]
    return SuiteResult.from_cases(name, cases, duration_ms=duration)


def _design_differences(
    files: ProjectFiles, blueprint: Blueprint
) -> dict[str, list[tuple[int, str]]]:
    """Forms and pages that do not show what was designed, or show something else."""
    found = {
        unit.path: [(1, text) for text in design_problems(blueprint, unit, files.read(unit.path))]
        for unit in all_units(blueprint)
        if files.exists(unit.path)
    }
    return {path: problems for path, problems in found.items() if problems}


def _type_errors(execution: Execution) -> dict[str, list[tuple[int, str]]]:
    errors: dict[str, list[tuple[int, str]]] = {}
    latest: list[tuple[int, str]] | None = None
    for line in execution.stdout.splitlines():
        match = _TSC_ERROR.match(line)
        if match:
            latest = errors.setdefault(f"frontend/{match['file']}", [])
            number = int(match["line"])
            latest.append((number, f"Line {number}: {match['text']} ({match['code']})"))
        elif latest and line.startswith("  "):
            number, text = latest[-1]
            latest[-1] = (number, f"{text}\n{line.rstrip()}")
    return errors


def run_vitest(tools: ProjectTools, files: ProjectFiles) -> SuiteResult:
    name = SuiteName.FRONTEND
    reports = _reports_directory(tools)
    target = reports / "vitest.json"
    summary = tools.frontend / "coverage" / "coverage-summary.json"
    _forget(target, summary)
    execution = tools.node(
        "Frontend tests",
        "vitest",
        [
            "run",
            "--configLoader",
            "native",
            "--coverage",
            "--reporter=json",
            f"--outputFile={target}",
        ],
        writable=[tools.frontend / ".cache", tools.frontend / "coverage", reports],
    )
    content = _read_json(target)
    if content is None:
        reason = f"Vitest did not finish: {execution.last_words()}"
        return SuiteResult.error(name, reason, duration_ms=execution.duration_ms)
    cases: list[Case] = []
    for file in content["testResults"]:
        path = file["name"].removeprefix(f"{tools.root}/")
        cases += [_vitest_case(tools.root, path, test) for test in file["assertionResults"]]
        if file["status"] == "failed" and not file["assertionResults"]:
            text = _readable_stack(tools.root, file.get("message", ""))
            cases.append(
                Case(
                    suite=name,
                    name=_UNLOADABLE,
                    status=CaseStatus.FAILED,
                    blocks_others=True,
                    file=path,
                    message=_first_lines(text),
                    details=text[:_MAX_DETAILS],
                    frames=_source_frames(text),
                )
            )
    lost = _missing_frontend_tests(files, cases)
    if lost:
        reason = f"{len(lost)} tests were not executed, for example {lost[0]}"
        return SuiteResult.error(name, reason, duration_ms=execution.duration_ms)
    covered = (_read_json(summary) or {}).get("total", {}).get("lines", {}).get("pct")
    return SuiteResult.from_cases(name, cases, duration_ms=execution.duration_ms, coverage=covered)


def _vitest_case(root: Path, path: str, test: dict[str, Any]) -> Case:
    text = _readable_stack(root, "\n".join(test.get("failureMessages") or []))
    status = {"passed": CaseStatus.PASSED, "failed": CaseStatus.FAILED}.get(
        test["status"], CaseStatus.SKIPPED
    )
    return Case(
        suite=SuiteName.FRONTEND,
        name=test["title"],
        status=status,
        file=path,
        line=(test.get("location") or {}).get("line"),
        duration_ms=round(test.get("duration") or 0),
        message=_first_lines(text),
        details=text[:_MAX_DETAILS],
        frames=_source_frames(text),
    )


def _readable_stack(root: Path, text: str) -> str:
    """A JavaScript error without colours, absolute paths or steps inside libraries."""
    lines = _anonymous(root, _ANSI.sub("", text)).splitlines()
    return "\n".join(line for line in lines if not _LIBRARY_STEP.match(line))


def _source_frames(text: str) -> tuple[tuple[str, int], ...]:
    """Files of the project in a stack trace. JavaScript writes the deepest one first."""
    found = _SOURCE_STEP.findall(text)
    return tuple((path, int(line)) for path, line in reversed(found))


def _missing_frontend_tests(files: ProjectFiles, cases: list[Case]) -> list[str]:
    reported = {f"{case.file}::{case.name}" for case in cases}
    broken = {c.file for c in cases if c.blocks_others}
    missing = []
    for path in files.paths():
        if not path.endswith((".test.tsx", ".test.ts")) or path in broken:
            continue
        for text in _VITEST_NAME.findall(files.read(path)):
            title = json.loads(f'"{text}"')
            if f"{path}::{title}" not in reported:
                missing.append(f"{path}::{title}")
    return missing


def run_build(tools: ProjectTools) -> SuiteResult:
    name = SuiteName.BUILD
    execution = tools.node(
        "Build the frontend",
        "vite",
        ["build", "--configLoader", "native"],
        writable=[tools.frontend / ".cache", tools.frontend / "dist"],
    )
    if execution.outcome != "exited":
        return SuiteResult.error(name, execution.explain(), duration_ms=execution.duration_ms)
    built = (tools.frontend / "dist" / "index.html").is_file()
    passed = execution.exit_code == 0 and built
    output = _ANSI.sub("", execution.output)
    mentioned = _VITE_FILE.search(output)
    return SuiteResult.from_cases(
        name,
        [
            Case(
                suite=name,
                name="The production build succeeds",
                status=CaseStatus.PASSED if passed else CaseStatus.FAILED,
                file=f"frontend/{mentioned[0]}" if mentioned and not passed else "",
                duration_ms=execution.duration_ms,
                message="" if passed else _first_lines(execution.stderr or output),
                details="" if passed else output[-_MAX_DETAILS:],
            )
        ],
        duration_ms=execution.duration_ms,
    )


# Shared -------------------------------------------------------------------------------------------


def _static_cases(
    suite: SuiteName, check: str, problems: dict[str, list[tuple[int, str]]]
) -> list[Case]:
    """One failed case per file with problems, or one that says the check passed."""
    if not problems:
        return [Case(suite, f"{check}: no problems", CaseStatus.PASSED)]
    return [
        Case(
            suite=suite,
            name=f"{check}: {path}",
            status=CaseStatus.FAILED,
            file=path,
            line=found[0][0],
            message=_first_lines(found[0][1]),
            details="\n".join(text for _, text in found)[:_MAX_DETAILS],
            frames=((path, found[0][0]),),
        )
        for path, found in sorted(problems.items())
    ]


def _style_case(suite: SuiteName, unformatted: list[str]) -> list[Case]:
    if not unformatted:
        return [Case(suite, "Format: no problems", CaseStatus.PASSED)]
    return [
        Case(
            suite=suite,
            name=f"Format: {path}",
            status=CaseStatus.FAILED,
            file=path,
            message="The file does not follow the format of the project",
            frames=((path, 1),),
        )
        for path in unformatted
    ]


def _anonymous(root: Path, text: str) -> str:
    """Drop the location of the project: it is noise, and it contains the name of the user."""
    return re.sub(
        rf"(?:file://)?(?:/private)?{re.escape(str(root).removeprefix('/private'))}/", "", text
    )


def _reports_directory(tools: ProjectTools) -> Path:
    directory = tools.root / ".sandbox" / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _forget(*paths: Path) -> None:
    """Remove old reports, so that a crash cannot be mistaken for an earlier success."""
    for path in paths:
        path.unlink(missing_ok=True)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return content if isinstance(content, dict) else None


def _first_lines(text: str, limit: int = 3) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return "\n".join(lines[:limit])[:600]
