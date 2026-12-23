"""Documentation and release: what the user receives, and whether it deserves to be called done."""

import datetime as dt
from pathlib import Path

from ai_factory.agents.documentation_engineer import write_guide
from ai_factory.agents.profiles import AgentRole
from ai_factory.delivery import gates
from ai_factory.delivery.gates import Gate
from ai_factory.delivery.packager import Package, build_package, verify_package
from ai_factory.documents import evidence, manual
from ai_factory.documents.delivery import delivery_report
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.states import RunState, TaskStatus
from ai_factory.domain.technologies import STACK
from ai_factory.orchestrator.context import RunContext, Step
from ai_factory.orchestrator.verification import correction, run_after_a_pause
from ai_factory.persistence.models import Application, Run
from ai_factory.quality.acceptance import CriterionResult, verify_criteria
from ai_factory.quality.e2e import pictures_dir
from ai_factory.quality.results import Report
from ai_factory.workspace.files import Change

_WRITER = AgentRole.DOCUMENTATION_ENGINEER
_RELEASER = AgentRole.RELEASE_MANAGER


def document(ctx: RunContext) -> Step:
    project, journal = ctx.project, ctx.journal
    task_id = project.task_id("DOC-1")
    report = ctx.report or run_after_a_pause(ctx)
    if step := correction(ctx, report):
        return step
    if task_id:
        journal.set_task_status(task_id, TaskStatus.RUNNING)
    criteria = _criteria(ctx, report)
    guide = write_guide(ctx.bench, project.blueprint, project.requirements, task_id=task_id)
    pictures = _add_pictures(ctx, project.blueprint)
    run = journal.run()
    texts = {
        "README.md": manual.readme(
            project.blueprint,
            project.requirements,
            report,
            criteria,
            manual.Provenance(run.id, f"{run.model} ({run.provider})", _today()),
        ),
        "docs/USER_GUIDE.md": manual.user_guide(
            project.blueprint, guide or manual.derived_guide(project.blueprint), pictures
        ),
        "docs/TECHNICAL.md": manual.technical_guide(project.blueprint),
        "docs/REQUIREMENTS.md": _markdown(ctx, "requirements"),
        "docs/ARCHITECTURE.md": _markdown(ctx, "architecture"),
        "docs/reports/TESTS.md": _markdown(ctx, "test_report"),
        "docs/reports/AUDIT.md": _markdown(ctx, "audit"),
    }
    changes = [_write(ctx, path, text) for path, text in texts.items()]
    written_by_model = {"docs/USER_GUIDE.md"} if guide else set()
    for origin in ("derived", "agent"):
        journal.file_changes(
            [
                change
                for change in changes
                if change and (origin == "agent") == (change.path in written_by_model)
            ],
            origin=origin,
            reason="Documentation of the application",
            task_id=task_id,
        )
    if task_id:
        author = "the model" if guide else "the platform, because the model gave no valid one"
        summary = f"{len(texts)} documents and {len(pictures)} pictures. User guide by {author}"
        journal.set_task_status(task_id, TaskStatus.COMPLETED, summary=summary)
    return Step(RunState.RELEASING, "Checking the release gates")


def _write(ctx: RunContext, path: str, text: str) -> Change | None:
    return ctx.bench.files.write(path, text, author=_WRITER)


def _markdown(ctx: RunContext, kind: str) -> str:
    artifact = ctx.journal.artifact(kind)
    return artifact.markdown if artifact else ""


def _criteria(ctx: RunContext, report: Report) -> list[CriterionResult]:
    return verify_criteria(ctx.project.requirements, ctx.project.acceptance, report)


def _add_pictures(ctx: RunContext, blueprint: Blueprint) -> dict[str, str]:
    """Screenshots taken by the browser tests, by title of the page."""
    found = {}
    changes = []
    for page, name in manual.picture_names(blueprint).items():
        source = pictures_dir(ctx.bench.files.root) / f"{name}.png"
        if source.is_file():
            path = f"docs/pictures/{name}.png"
            changes.append(ctx.bench.files.add_picture(path, source, author=_WRITER))
            found[page] = f"pictures/{name}.png"
    ctx.journal.file_changes(
        changes, origin="derived", reason="Screenshots of the browser tests",
        task_id=ctx.project.task_id("DOC-1"),
    )  # fmt: skip
    return found


# Release ------------------------------------------------------------------------------------------


def release(ctx: RunContext) -> Step:
    """Every gate must pass. A package is built anyway, but it says what it is."""
    project, journal = ctx.project, ctx.journal
    task_id = project.task_id("REL-1")
    if task_id:
        journal.set_task_status(task_id, TaskStatus.RUNNING)
    report = ctx.report or run_after_a_pause(ctx)
    passed = _check_gates(ctx, report)
    run = journal.run()
    target = ctx.settings.deliveries_dir / f"{project.blueprint.slug}-{run.id}.zip"
    package = build_package(ctx.bench.files, project.blueprint.slug, target)
    passed.append(verify_package(ctx.bench.tools.for_task(task_id), package, project.blueprint))
    package = _add_reports(ctx, run, passed, target)
    ready = all(gate.passed for gate in passed)
    _publish(ctx, run, passed, package, ready=ready)
    failed = [gate for gate in passed if not gate.passed]
    if task_id:
        status = TaskStatus.COMPLETED if ready else TaskStatus.FAILED
        reasons = "; ".join(f"{gate.title}: {gate.detail}" for gate in failed)
        summary = f"{len(passed) - len(failed)} of {len(passed)} gates passed"
        journal.set_task_status(task_id, status, summary=summary, error=reasons or None)
    name = project.blueprint.app_name
    if ready:
        return Step(RunState.COMPLETED, f"{name} is released: every gate passed")
    reasons = "; ".join(f"{gate.title.lower()} ({gate.detail})" for gate in failed)
    return Step(
        RunState.FAILED,
        f"{name} is not released: {len(failed)} gates failed. The package is partial",
        error=f"These gates failed: {reasons}",
        # Going back to the gates would change nothing. The work continues where it can improve.
        resume_state=RunState.TESTING,
    )


def _check_gates(ctx: RunContext, report: Report) -> list[Gate]:
    project, journal, files = ctx.project, ctx.journal, ctx.bench.files
    audit = journal.artifact("audit")
    checks = audit.data["checks"] if audit else []
    return [
        gates.work_gate(project.plan, journal.tasks()),
        gates.tests_gate(report),
        gates.criteria_gate(project.requirements, _criteria(ctx, report)),
        gates.audit_gate(journal.open_findings(), checks),
        gates.documents_gate(files),
        gates.integrity_gate(files, locked=files.locked),
    ]


def _add_reports(ctx: RunContext, run: Run, passed: list[Gate], target: Path) -> Package:
    """The report of the delivery travels inside it, so the package is built again with it."""
    project, journal = ctx.project, ctx.journal
    report = ctx.report or Report()
    limits = manual.limitations(project.requirements, _criteria(ctx, report))
    texts = {
        "docs/reports/DELIVERY.md": delivery_report(
            project.blueprint, run, passed, journal.tasks(), limits
        ),
        "docs/reports/EXECUTION_LOG.md": evidence.execution_log(run, journal.events()),
    }
    changes = [
        change
        for path, text in texts.items()
        if (change := ctx.bench.files.write(path, text, author=_WRITER))
    ]
    journal.file_changes(
        changes, origin="derived", reason="Reports of the delivery",
        task_id=project.task_id("REL-1"),
    )  # fmt: skip
    package = build_package(ctx.bench.files, project.blueprint.slug, target)
    journal.save_artifact(
        "delivery",
        "Delivery report",
        agent=_RELEASER,
        data={"gates": [gate.model_dump() for gate in passed], "sha256": package.sha256},
        markdown=texts["docs/reports/DELIVERY.md"],
    )
    return package


def _publish(
    ctx: RunContext, run: Run, passed: list[Gate], package: Package, *, ready: bool
) -> None:
    blueprint = ctx.project.blueprint
    ctx.journal.application(
        Application(
            project_id=run.project_id,
            name=blueprint.app_name,
            slug=blueprint.slug,
            version=f"0.{run.number}.0",
            summary=blueprint.summary,
            status="verified" if ready else "partial",
            technologies=list(STACK),
            gates=[gate.model_dump() for gate in passed],
            archive=package.path.name,
            sha256=package.sha256,
            size_bytes=package.size_bytes,
        )
    )


def _today() -> str:
    return dt.datetime.now().astimezone().date().isoformat()
