"""The queue of runs: starting, stopping, deciding and coming back after a restart."""

import threading
import time
from collections.abc import Callable, Iterator
from unittest.mock import create_autospec

import pytest

from ai_factory.config import Settings
from ai_factory.domain.errors import ConflictError, InvalidTransitionError
from ai_factory.domain.states import RunActivity, RunState, TaskStatus
from ai_factory.orchestrator import engine
from ai_factory.orchestrator.context import RunContext, Step
from ai_factory.orchestrator.engine import granted_options
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.orchestrator.service import RunService
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Project, Run
from ai_factory.preferences import (
    ModelPreferences,
    Permissions,
    Preferences,
    RunOptions,
    save_preferences,
)
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from tests.support.fakes import ScriptedProvider
from tests.support.librarian import Librarian
from tests.support.records import add_run, task

type MakeService = Callable[..., RunService]


@pytest.fixture
def make_service(database: Database, settings: Settings) -> Iterator[MakeService]:
    save_preferences(database, Preferences(model=ModelPreferences(model="scripted-model")))
    services = []

    def make(model: Librarian | None = None, *, external: bool = False) -> RunService:
        provider = ScriptedProvider(model or Librarian(), external=external)
        service = RunService(
            database,
            settings,
            provider=lambda _name, _settings: provider,
            sandbox=lambda: create_autospec(Sandbox, instance=True),
            toolchain=lambda: create_autospec(Toolchain, instance=True),
        )
        services.append(service)
        return service

    yield make
    for service in services:
        service.close()


@pytest.fixture
def project(database: Database) -> str:
    with database.write() as session:
        project = Project(name="Library Desk", specification="Build a library application.")
        session.add(project)
        session.flush()
        return project.id


@pytest.fixture
def ends_at_planning(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop before development, which needs the real tools and has its own tests."""
    ending = Step(RunState.FAILED, "End of the test", error="End of the test")
    monkeypatch.setitem(engine.PHASES, RunState.DEVELOPING, lambda _: ending)


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline, "It never happened"
        time.sleep(0.01)


def settled(journal: RunJournal) -> Callable[[], bool]:
    busy = {RunActivity.QUEUED.value, RunActivity.RUNNING.value}
    return lambda: journal.run().activity not in busy


@pytest.mark.usefixtures("ends_at_planning")
def test_a_run_goes_through_its_phases_in_the_background(
    make_service: MakeService, database: Database, project: str
) -> None:
    service = make_service()
    service.open()
    journal = RunJournal(database, service.create(project).id)
    wait_until(settled(journal))
    run = journal.run()
    assert (run.state, run.error) == (RunState.FAILED, "End of the test")
    phases = [event.data["to"] for event in journal.events() if event.kind == "phase"]
    assert phases == [
        "analyzing",
        "requirements_ready",
        "designing",
        "architecture_ready",
        "planning",
        "developing",
        "failed",
    ]
    assert [journal.artifact(kind) is not None for kind in ("requirements", "architecture")]
    assert service.create(project).number == 2


@pytest.mark.usefixtures("ends_at_planning")
def test_a_person_reviews_the_requirements(
    make_service: MakeService, database: Database, project: str
) -> None:
    model = Librarian()
    service = make_service(model)
    service.open()
    journal = RunJournal(database, service.create(project, review_requirements=True).id)
    wait_until(settled(journal))
    assert journal.run().activity == RunActivity.WAITING_APPROVAL

    service.decide(journal.run_id, approved=False, comment="Add loans")
    wait_until(settled(journal))
    second = journal.artifact("requirements")
    assert second is not None
    assert second.version == 2
    assert journal.run().activity == RunActivity.WAITING_APPROVAL
    assert model.asked == ["product", "qualities"] * 2

    service.decide(journal.run_id, approved=True)
    wait_until(settled(journal))
    assert journal.run().state == RunState.FAILED
    assert journal.artifact("plan") is not None
    with pytest.raises(ConflictError):
        service.decide(journal.run_id, approved=True)


def test_a_run_is_cancelled_while_the_model_answers(
    make_service: MakeService, database: Database, project: str
) -> None:
    model, asked, answer = Librarian(), threading.Event(), threading.Event()

    def hold(_: str) -> None:
        asked.set()
        answer.wait(timeout=10)

    model.before_answering = hold
    service = make_service(model)
    service.open()
    journal = RunJournal(database, service.create(project).id)
    asked.wait(timeout=10)
    service.cancel(journal.run_id)
    wait_until(settled(journal))
    answer.set()
    run = journal.run()
    assert (run.state, run.resume_state) == (RunState.CANCELLED, RunState.ANALYZING)
    with pytest.raises(InvalidTransitionError):
        service.cancel(journal.run_id)


def test_a_run_is_cancelled_before_its_turn(
    make_service: MakeService, database: Database, project: str
) -> None:
    service = make_service()
    run = service.create(project)
    service.cancel(run.id)
    service.open()
    time.sleep(0.05)
    assert RunJournal(database, run.id).run().state == RunState.CANCELLED


@pytest.mark.usefixtures("ends_at_planning")
def test_resuming_grants_the_limits_again(make_service: MakeService, database: Database) -> None:
    journal = add_run(database, state=RunState.TESTING)
    journal.add_tasks([task("BE-1"), task("QA-2", 2, phase=RunState.TESTING)], [])
    for failed in journal.tasks():
        journal.set_task_status(failed.id, TaskStatus.FAILED, error="It broke")
    journal.move_to(RunState.FAILED, "It failed", error="It broke")
    service = make_service()
    service.resume(journal.run_id)
    run = journal.run()
    assert (run.state, run.activity) == (RunState.TESTING, RunActivity.QUEUED)
    assert (run.error, run.finished_at) == (None, None)
    limits = RunOptions.model_validate(run.options).limits
    granted = granted_options(run).limits
    assert granted.model_calls == 2 * limits.model_calls
    assert granted.parallel_tasks == limits.parallel_tasks
    assert [t.status for t in journal.tasks()] == [TaskStatus.UNVERIFIED, TaskStatus.PENDING]
    with pytest.raises(ConflictError):
        service.resume(journal.run_id)


@pytest.mark.parametrize("resume", [True, False])
def test_what_a_crash_left_half_done(
    make_service: MakeService,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
    *,
    resume: bool,
) -> None:
    seen: list[str] = []

    def finish(ctx: RunContext) -> Step:
        seen.append(ctx.journal.run_id)
        return Step(RunState.FAILED, "End of the test", error="End of the test")

    monkeypatch.setitem(engine.PHASES, RunState.PLANNING, finish)
    save_preferences(
        database,
        Preferences(
            model=ModelPreferences(model="scripted-model"),
            permissions=Permissions(resume_on_start=resume),
        ),
    )
    crashed = add_run(database, state=RunState.PLANNING, activity=RunActivity.RUNNING)
    finished = add_run(database, state=RunState.COMPLETED, activity=RunActivity.FINISHED)
    service = make_service()
    service.open()
    if resume:
        wait_until(lambda: seen == [crashed.run_id])
    else:
        assert crashed.run().activity == RunActivity.INTERRUPTED
        service.resume(crashed.run_id)
        wait_until(lambda: seen == [crashed.run_id])
    assert finished.run().activity == RunActivity.FINISHED


def test_closing_the_platform_leaves_the_run_ready_to_continue(
    make_service: MakeService, database: Database, project: str
) -> None:
    model, asked = Librarian(), threading.Event()

    def hold(_: str) -> None:
        asked.set()
        time.sleep(0.5)

    model.before_answering = hold
    service = make_service(model)
    service.open()
    journal = RunJournal(database, service.create(project).id)
    asked.wait(timeout=10)
    service.close()
    run = journal.run()
    assert (run.state, run.activity) == (RunState.ANALYZING, RunActivity.INTERRUPTED)


def test_nothing_starts_without_what_it_needs(
    make_service: MakeService, database: Database, project: str
) -> None:
    with pytest.raises(ConflictError, match="outside this machine"):
        make_service(external=True).create(project)
    save_preferences(database, Preferences())
    with pytest.raises(ConflictError, match="No model"):
        make_service().create(project)
    with database.read() as session:
        assert session.query(Run).count() == 0
