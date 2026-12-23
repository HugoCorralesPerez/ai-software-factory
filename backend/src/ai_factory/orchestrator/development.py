"""Development: the tasks of the plan, in the order their dependencies allow."""

from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from ai_factory.agents.developers import write_file
from ai_factory.agents.profiles import PLATFORM
from ai_factory.documents.markdown import plural
from ai_factory.domain.errors import AgentOutputError, FactoryError
from ai_factory.domain.plan import TaskKind
from ai_factory.domain.states import RunState, TaskStatus
from ai_factory.generator.scaffold import GeneratedFile, derived_files, template_files
from ai_factory.orchestrator.context import RunContext, Step
from ai_factory.persistence.models import Task
from ai_factory.quality.inspection import check_file, check_source
from ai_factory.workspace.files import digest


def develop(ctx: RunContext) -> Step:
    _reopen_outdated_tasks(ctx)
    _run_tasks(ctx, _DO)
    tasks = ctx.journal.tasks(phase=RunState.DEVELOPING.value)
    unfinished = [task for task in tasks if not TaskStatus(task.status).satisfies_dependents]
    if unfinished:
        failed = [task for task in unfinished if task.status == TaskStatus.FAILED.value]
        reasons = "; ".join(f"{task.key} {task.title}: {task.error}" for task in failed)
        message = f"{plural(len(unfinished), 'task')} could not be finished"
        return Step(RunState.FAILED, message, error=f"{message}. {reasons}")
    return Step(RunState.TESTING, "The code is written. Now it has to prove that it works")


def _reopen_outdated_tasks(ctx: RunContext) -> None:
    """After a pause the platform may be a newer version, with stricter checks than yesterday.

    A wrong file that was accepted then makes the files that use it fail, whoever writes them.
    """
    for task in ctx.journal.tasks(phase=RunState.DEVELOPING.value):
        ctx.stop.check()
        if task.status != TaskStatus.UNVERIFIED.value:
            continue
        if outdated := [path for path in task.files if not _would_be_accepted(ctx, task, path)]:
            ctx.journal.set_task_status(task.id, TaskStatus.PENDING)
            ctx.journal.event(
                "task",
                f"{task.key} is open again: {', '.join(outdated)} does not pass the checks now",
                level="warning",
                agent=task.agent,
                task_id=task.id,
            )


def _would_be_accepted(ctx: RunContext, task: Task, path: str) -> bool:
    files, unit = ctx.bench.files, ctx.project.unit(path)
    if not files.exists(path):
        return False
    tools = ctx.bench.tools.for_task(task.id)
    return not (
        check_source(unit, files.read(path)) or check_file(tools, ctx.project.blueprint, unit)
    )


def _run_tasks(ctx: RunContext, do: Callable[[RunContext, Task], str]) -> None:
    """Run every pending task whose dependencies are ready, several at once if allowed."""
    waits = ctx.journal.dependencies()
    running: dict[Future[None], str] = {}
    with ThreadPoolExecutor(ctx.options.limits.parallel_tasks, "task") as pool:
        try:
            while True:
                ctx.stop.check()
                tasks = {t.id: t for t in ctx.journal.tasks(phase=RunState.DEVELOPING.value)}
                _block_orphans(ctx, tasks, waits)
                ready = [
                    task
                    for task in tasks.values()
                    if task.status == TaskStatus.PENDING.value
                    and task.id not in running.values()
                    and all(
                        TaskStatus(tasks[d].status).satisfies_dependents
                        for d in waits.get(task.id, set())
                        if d in tasks
                    )
                ]
                for task in ready[: ctx.options.limits.parallel_tasks - len(running)]:
                    running[pool.submit(_attempt, ctx, task, do)] = task.id
                if not running:
                    return
                finished, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in finished:
                    running.pop(future)
                    future.result()
        except BaseException:
            # The other tasks see the same signal in their next check, or finish on their own.
            for future in running:
                future.cancel()
            raise


def _block_orphans(ctx: RunContext, tasks: dict[str, Task], waits: dict[str, set[str]]) -> None:
    """Mark the tasks that will never start because something they need has failed."""
    lost = {TaskStatus.FAILED.value, TaskStatus.BLOCKED.value}
    for task in tasks.values():
        needed = [tasks[d] for d in waits.get(task.id, set()) if d in tasks]
        broken = sorted(other.key for other in needed if other.status in lost)
        if task.status == TaskStatus.PENDING.value and broken:
            reason = f"It needs {', '.join(broken)}, which could not be finished"
            ctx.journal.set_task_status(task.id, TaskStatus.BLOCKED, error=reason)
            task.status = TaskStatus.BLOCKED.value


def _attempt(ctx: RunContext, task: Task, do: Callable[[RunContext, Task], str]) -> None:
    limit = ctx.options.limits.attempts_per_task
    for number in range(1, limit + 1):
        ctx.journal.set_task_status(task.id, TaskStatus.RUNNING)
        try:
            summary = do(ctx, task)
        except AgentOutputError as error:
            if number < limit:
                ctx.journal.event(
                    "task",
                    f"{task.key} did not pass its checks. Starting again",
                    level="warning",
                    agent=task.agent,
                    task_id=task.id,
                    data={"issues": error.issues[:10]},
                )
                continue
            reason = "; ".join([str(error), *error.issues[:3]])
            ctx.journal.set_task_status(task.id, TaskStatus.FAILED, error=reason)
        else:
            # Its files compile and respect their contract. Only the tests will say that they work.
            written_by_agent = task.kind != TaskKind.FOUNDATION.value
            status = TaskStatus.UNVERIFIED if written_by_agent else TaskStatus.COMPLETED
            ctx.journal.set_task_status(task.id, status, summary=summary)
        return


def _do(ctx: RunContext, task: Task) -> str:
    if task.kind == TaskKind.FOUNDATION.value:
        return lay_foundation(ctx, task)
    return _write_files(ctx, task)


_DO = _do


def lay_foundation(ctx: RunContext, task: Task) -> str:
    """Create everything that does not need an agent, and make it read-only for all of them."""
    files, tools = ctx.bench.files, ctx.bench.tools.for_task(task.id)
    blueprint = ctx.project.blueprint
    generated: list[GeneratedFile] = [*template_files(blueprint), *derived_files(blueprint)]
    before = {f.path: files.read(f.path) if files.exists(f.path) else None for f in generated}
    for file in generated:
        files.write(file.path, file.content, author=PLATFORM)
    results = [
        tools.ruff("Format the project", "check", "--fix", "--quiet", "--exit-zero", "."),
        tools.ruff("Format the project", "format", "--quiet", "."),
        tools.node(
            "Format the project",
            "prettier",
            ["--write", "src", "--log-level", "warn"],
            writable=[tools.frontend / "src"],
        ),
    ]
    broken = next((result for result in results if not result.ok), None)
    if broken is not None:
        raise FactoryError(f"The project could not be prepared: {broken.output[:500]}")
    for origin in ("template", "derived"):
        changes = [
            files.describe(file.path, before[file.path], author=PLATFORM)
            for file in generated
            if file.origin == origin
        ]
        reason = f"Files of the {origin}" if origin == "template" else "Derived from the blueprint"
        ctx.journal.file_changes(
            [change for change in changes if change], origin=origin, reason=reason, task_id=task.id
        )
    files.lock([file.path for file in generated])
    return f"{len(generated)} files prepared and protected"


def _write_files(ctx: RunContext, task: Task) -> str:
    bench, project = ctx.bench, ctx.project
    known = ctx.journal.latest_hashes()
    written = []
    for path in task.files:
        recorded = known.get(path)
        if (
            recorded
            and bench.files.exists(path)
            and digest(bench.files.read(path)) == recorded[1]
            and _would_be_accepted(ctx, task, path)
        ):
            continue  # accepted before an interruption or an earlier attempt
        original = bench.files.read(path) if bench.files.exists(path) else None
        try:
            change = write_file(bench, project.order(project.unit(path)))
        except BaseException:
            bench.files.restore(path, original)
            raise
        if change is not None:
            bench.journal.file_change(change, origin="agent", reason=task.title, task_id=task.id)
        written.append(path.rpartition("/")[2])
    return f"Wrote {', '.join(written)}" if written else "Its files were already written"
