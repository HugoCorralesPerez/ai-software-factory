"""Code review: what a linter can measure, and what needs somebody to read the code."""

import json

from ai_factory.agents.opinions import Reading, read_code, summary_of
from ai_factory.agents.profiles import AgentRole
from ai_factory.agents.workbench import Workbench, question
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.plan import Plan, PlannedTask, TaskKind
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.generator.units import all_units
from ai_factory.persistence.models import Finding
from ai_factory.quality.audit import (
    Audit,
    Check,
    CheckStatus,
    check_of,
)

ROLE = AgentRole.CODE_REVIEWER

_METRICS = "C901,PLR0912,PLR0915,ERA001,PLW,SIM"
_MAX_LINES = 320
"""A component with its form and its page is long; beyond this it does too many things."""

_ADVICE = {
    "C901": "Split the function into smaller ones.",
    "PLR0912": "Split the function into smaller ones.",
    "PLR0915": "Split the function into smaller ones.",
}


def review_code(
    bench: Workbench,
    blueprint: Blueprint,
    requirements: RequirementsSpec,
    plan: Plan,
    *,
    read: bool = True,
    task_id: str | None = None,
) -> Audit:
    """Measure the code and, unless told otherwise, have the model read it."""
    audit = _measure(bench, blueprint, task_id)
    if not read:
        return audit
    groups = [task for task in plan.tasks if task.kind.is_development]
    readings, skipped = [], []
    for task in groups:
        reading = _read(bench, requirements, task, task_id)
        if reading is None:
            skipped.append(task.key)
        else:
            readings.append(reading)
    detail = f"{len(readings)} of {len(groups)} tasks were read by the model"
    if skipped:
        detail += f"; not reviewed: {', '.join(skipped)}"
    detail += summary_of(readings)
    status = CheckStatus.NOT_RUN if skipped else CheckStatus.PASSED
    findings = [finding for reading in readings for finding in reading.findings]
    return audit.joined(Audit([Check("Review of the logic by a model", status, detail)], findings))


def _measure(bench: Workbench, blueprint: Blueprint, task_id: str | None) -> Audit:
    """Complexity and size, measured with limits the project itself cannot change."""
    result = bench.tools.for_task(task_id).ruff(
        "Measure complexity",
        "check", "--isolated", "--output-format", "json", "--exit-zero",
        "--select", _METRICS, "--config", "lint.mccabe.max-complexity=10", "app",
    )  # fmt: skip
    try:
        found = json.loads(result.stdout)
    except json.JSONDecodeError:
        return Audit([Check("Complexity of the backend", CheckStatus.NOT_RUN, result.explain())])
    root = f"{bench.files.root}/"
    complex_code = [
        Finding(
            agent=ROLE,
            source="tool:ruff",
            category="maintainability",
            severity="low",
            title=item["message"],
            description=f"Ruff rule {item['code']}: {item['message']}.",
            path=item["filename"].removeprefix(root),
            line=item["location"]["row"],
            recommendation=_ADVICE.get(item["code"], "Simplify the code."),
        )
        for item in found
    ]
    sizes = {
        unit.path: len(bench.files.read(unit.path).splitlines())
        for unit in all_units(blueprint)
        if bench.files.exists(unit.path)
    }
    long_files = [
        Finding(
            agent=ROLE,
            source="tool:size",
            category="maintainability",
            severity="low",
            title=f"{path.rpartition('/')[2]} has {lines} lines",
            description=f"The file is longer than {_MAX_LINES} lines.",
            path=path,
            recommendation="Move independent parts to files of their own.",
        )
        for path, lines in sizes.items()
        if lines > _MAX_LINES
    ]
    longest = max(sizes.values(), default=0)
    return Audit(
        [
            check_of("Complexity of the backend", complex_code, clean="No function is too complex"),
            check_of("Size of the files", long_files, clean=f"The longest has {longest} lines"),
        ],
        [*complex_code, *long_files],
    )


_FOCUS = {
    TaskKind.MODELS: "tables, columns, keys and what happens when a referenced record is deleted",
    TaskKind.RESOURCE: "validation, filters, order, and every case in which an operation can fail",
    TaskKind.REPORT: "the calculation: dates at the limits, missing data, zero, signs and rounding",
    TaskKind.PAGE: "states while loading, empty and failed, and actions that could mislead people",
}


def _read(
    bench: Workbench, requirements: RequirementsSpec, task: PlannedTask, task_id: str | None
) -> Reading | None:
    sources = {path: bench.files.read(path) for path in task.files if bench.files.exists(path)}
    criteria = [requirements.criterion(identifier) for identifier in task.criteria]
    expected = "\n".join(f"- {criterion.sentence}" for criterion in criteria if criterion)
    code = "\n\n".join(f"{path}:\n```\n{text.strip()}\n```" for path, text in sources.items())
    prompt = (
        f"Review the code of the task '{task.title}': {task.description}\n\n"
        + (
            f"What users expect, some of it solved in other files:\n{expected}\n\n"
            if expected
            else ""
        )
        + f"{code}\n\n"
        f"Look especially at {_FOCUS[task.kind]}. Tests check the rest, so report at most "
        'four real problems, or none: an empty list is a good answer. In "evidence" copy the '
        "line of the problem exactly."
    )
    asked = question(ROLE, f"Review of {task.key}", prompt, task_id=task_id)
    try:
        return read_code(bench.gateway, asked, sources)
    except AgentOutputError as error:
        bench.journal.event(
            "audit",
            f"{task.key} could not be reviewed: {error}",
            level="warning",
            agent=ROLE,
            task_id=task_id,
        )
        return None
