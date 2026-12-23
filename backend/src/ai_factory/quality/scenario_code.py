"""Acceptance scenarios -> pytest modules of the generated project."""

import ast
import re
import textwrap

from ai_factory.domain import naming
from ai_factory.domain.blueprint import Blueprint, Endpoint
from ai_factory.domain.requirements import AcceptanceCriterion, FunctionalRequirement
from ai_factory.generator.python_code import literal
from ai_factory.generator.samples import UNKNOWN_ID
from ai_factory.quality.oracle import Scalar
from ai_factory.quality.scenarios import CheckDraft, ScenarioDraft, StepDraft, variable

_ON_ONE_RECORD = frozenset({"retrieve", "update", "delete"})
_REFERENCE = re.compile(r"\$\w+")


def acceptance_path(requirement_id: str) -> str:
    return f"backend/tests/acceptance/test_{naming.to_snake(requirement_id)}.py"


def criterion_prefix(criterion_id: str) -> str:
    """Start of the name of every test that proves a criterion: ``AC-3.1`` -> ``test_ac_3_1_``."""
    return f"test_{re.sub(r'[^a-z0-9]+', '_', criterion_id.lower())}_"


def scenario_tests(scenarios: list[ScenarioDraft]) -> list[str]:
    """Name of the test of each scenario, in the same order."""
    names: list[str] = []
    for scenario in scenarios:
        title = naming.slugify(scenario.title).replace("-", "_")
        name = criterion_prefix(scenario.criterion) + title
        while name in names:
            name += "_again"
        names.append(name)
    return names


def compile_acceptance(
    blueprint: Blueprint,
    requirement: FunctionalRequirement,
    criteria: list[AcceptanceCriterion],
    scenarios: list[ScenarioDraft],
) -> str:
    """The pytest module that proves the criteria of one requirement."""
    sentences = {criterion.id: criterion.sentence for criterion in criteria}
    body = "\n\n\n".join(
        _test_function(blueprint, scenario, name, sentences[scenario.criterion])
        for scenario, name in zip(scenarios, scenario_tests(scenarios), strict=True)
    )
    imports = ["import pytest"] if "pytest." in body else []
    imports.append("from fastapi.testclient import TestClient")
    if "pick(" in body:
        imports += ["", "from tests.support import pick"]
    title = requirement.title.rstrip(".")
    return (
        _docstring(f"Acceptance tests of {requirement.id}: {title}.")
        + "\n\n"
        + "\n".join(imports)
        + f"\n\n\n{body}\n"
    )


def locate_check(source: str, test: str, line: int) -> tuple[int, int | None] | None:
    """Step and check behind a line of a compiled test. No check means the status code."""
    for node in ast.parse(source).body:
        if not (isinstance(node, ast.FunctionDef) and node.name == test):
            continue
        step, check = -1, -2
        for statement in node.body:
            if isinstance(statement, ast.Assign) and "client." in ast.unparse(statement):
                step, check = step + 1, -2
            elif isinstance(statement, ast.Assert):
                check += 1
            if statement.lineno <= line <= (statement.end_lineno or line):
                return (step, None if check < 0 else check) if step >= 0 else None
    return None


def _docstring(text: str, indent: str = "") -> str:
    """Quote free text safely, within the line length of the project."""
    safe = text.replace("\\", "/").replace('"', "'")
    lines = textwrap.wrap(safe, width=94 - len(indent))
    if len(lines) == 1:
        return f'{indent}"""{lines[0]}"""'
    body = f"\n{indent}".join(lines)
    return f'{indent}"""{body}\n{indent}"""'


def _test_function(blueprint: Blueprint, scenario: ScenarioDraft, name: str, sentence: str) -> str:
    operations = {endpoint.operation: endpoint for endpoint in blueprint.endpoints}
    lines = [
        f"def {name}(client: TestClient) -> None:",
        _docstring(f"{scenario.criterion}. {sentence}", indent="    "),
    ]
    saved: set[str] = set()
    for position, step in enumerate(scenario.steps):
        code = _step_code(operations[step.operation], step, saved)
        saved_name = variable(step.save_as or "")
        if not _is_used(saved_name, scenario.steps[position:]):
            code = [line for line in code if not line.startswith(f"    {saved_name} = ")]
        lines += code
    return "\n".join(lines)


def _is_used(name: str, steps: list[StepDraft]) -> bool:
    """Whether a record saved in the first of these steps is needed by its checks or by the rest."""
    first, *later = steps
    texts = [text for check in first.checks for text in (check.path, check.equals)]
    for step in later:
        texts += [step.record, *(v.value for v in step.values)]
        texts += [text for check in step.checks for text in (check.path, check.equals)]
    names = _REFERENCE.findall(" ".join(text for text in texts if isinstance(text, str)))
    return name in {variable(found) for found in names}


def _step_code(endpoint: Endpoint, step: StepDraft, saved: set[str]) -> list[str]:
    path = endpoint.path
    if endpoint.kind in _ON_ONE_RECORD:
        path = path.split("{", maxsplit=1)[0] + (
            f"{{{variable(step.record)}}}" if step.record in _names(saved) else str(UNKNOWN_ID)
        )
    url = f'f"{path}"' if "{" in path else f'"{path}"'
    pairs = ", ".join(f"{literal(v.name)}: {_value_code(v.value, saved)}" for v in step.values)
    keyword = "json" if endpoint.kind in {"create", "update"} else "params"
    arguments = f", {keyword}={{{pairs}}}" if pairs or keyword == "json" else ""
    lines = [
        f"    response = client.{endpoint.method.lower()}({url}{arguments})",
        f"    assert response.status_code == {step.expect_status}, response.text",
    ]
    if step.save_as and endpoint.kind == "create" and step.expect_status == 201:
        name = variable(step.save_as)
        saved.add(name)
        lines.append(f'    {name} = response.json()["id"]')
    lines += [f"    {_check_code(check, saved)}" for check in step.checks]
    return lines


def _check_code(check: CheckDraft, saved: set[str]) -> str:
    path = literal(check.path)
    # Longer names first: "$food" must not be found inside "$food_shop".
    for record in sorted(saved, key=len, reverse=True):
        for name in sorted(_names({record}), key=len, reverse=True):
            if name in path:
                path = "f" + path.replace(name, f"{{{record}}}").removeprefix("f")
    actual = f"pick(response.json(), {path})"
    expected = check.equals
    if expected is None or isinstance(expected, bool):
        return f"assert {actual} is {expected}"
    if isinstance(expected, int | float):
        return f"assert {actual} == pytest.approx({expected})"
    return f"assert {actual} == {_value_code(expected, saved)}"


def _value_code(value: Scalar, saved: set[str]) -> str:
    if isinstance(value, str) and value.startswith("$") and variable(value) in saved:
        return variable(value)
    return literal(value)


def _names(variables: set[str]) -> set[str]:
    """Ways a scenario may refer to saved records."""
    return {f"${v}" for v in variables} | {f"${v.removesuffix('_id')}" for v in variables}
