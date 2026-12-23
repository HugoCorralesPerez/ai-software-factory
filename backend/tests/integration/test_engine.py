"""Whole runs with real files, tools, tests, browser and database. Only the model is a script."""

import json
import zipfile

import pytest

from ai_factory.agents.profiles import AgentRole
from ai_factory.config import Settings
from ai_factory.domain.states import RunActivity, RunState, TaskStatus
from ai_factory.orchestrator.context import RunContext
from ai_factory.orchestrator.engine import RunEngine
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Application
from ai_factory.preferences import Limits, RunOptions
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from tests.support import library
from tests.support.librarian import Librarian
from tests.support.platform import make_context
from tests.support.records import add_run

AUTHORS = "backend/app/services/authors.py"
BOOKS_TABLE = "backend/app/models/books.py"


class Factory:
    """Starts runs and starts them again, as the platform does after a restart."""

    def __init__(
        self, database: Database, settings: Settings, sandbox: Sandbox, toolchain: Toolchain
    ) -> None:
        self.database, self.settings = database, settings
        self.sandbox, self.toolchain = sandbox, toolchain

    def context(self, journal: RunJournal, model: Librarian) -> RunContext:
        return make_context(
            self.database,
            self.settings,
            journal,
            model,
            sandbox=self.sandbox,
            toolchain=self.toolchain,
        )

    def work(self, journal: RunJournal, model: Librarian) -> RunContext:
        ctx = self.context(journal, model)
        RunEngine(ctx).execute()
        return ctx

    def application(self) -> Application:
        with self.database.read() as session:
            return session.query(Application).one()


@pytest.fixture
def factory(
    database: Database, settings: Settings, sandbox: Sandbox, toolchain: Toolchain
) -> Factory:
    return Factory(database, settings, sandbox, toolchain)


def test_a_run_survives_a_defect_and_a_restart(factory: Factory) -> None:
    """The first version of a service sorts wrongly, and the platform closes half way."""

    def write(path: str, times: int) -> str:
        code = library.reference_code(path)
        return code.replace("Author.name", "Author.id") if (path, times) == (AUTHORS, 0) else code

    model = Librarian(write)
    journal = add_run(factory.database)
    ctx = factory.context(journal, model)
    model.before_answering = lambda _: ctx.stop.interrupt() if len(model.written) == 9 else None
    RunEngine(ctx).execute()
    run = journal.run()
    assert (run.state, run.activity) == (RunState.DEVELOPING, RunActivity.INTERRUPTED)
    assert TaskStatus.RUNNING not in {task.status for task in journal.tasks()}

    # Meanwhile the platform was updated, and a table that it accepted would not pass today.
    files, wrong = ctx.bench.files, library.reference_code(BOOKS_TABLE).replace("Numeric", "String")
    change = files.write(BOOKS_TABLE, wrong, author=AgentRole.BACKEND_DEVELOPER)
    assert change is not None
    journal.file_change(change, origin="agent", reason="Older rules", task_id=None)

    model.before_answering = lambda _: None
    ctx = factory.work(journal, model)
    run = journal.run()
    assert (run.state, run.error) == (RunState.COMPLETED, None)
    # One file was being written during the interruption, and another had to be corrected.
    assert sorted(model.written.values())[-4:] == [1, 2, 2, 2]
    assert (model.written[AUTHORS], model.written[BOOKS_TABLE]) == (2, 2)

    assert {task.status for task in journal.tasks()} == {TaskStatus.COMPLETED}
    assert [(a.path, a.outcome) for a in journal.fix_attempts()] == [(AUTHORS, "fixed")]
    application = factory.application()
    assert (application.status, application.name) == ("verified", "Library Desk")
    assert all(gate["passed"] for gate in application.gates)

    with zipfile.ZipFile(factory.settings.deliveries_dir / application.archive) as package:
        names = {name.partition("/")[2] for name in package.namelist()}
        delivery = package.read("library-desk/docs/reports/DELIVERY.md").decode()
    assert {"README.md", "docs/USER_GUIDE.md", "frontend/dist/index.html", AUTHORS} <= names
    assert not any("node_modules" in name or ".sandbox" in name for name in names)
    assert "verified" in delivery.lower()


def test_an_application_with_a_defect_is_never_called_done(factory: Factory) -> None:
    """The model insists on the same mistake, so the package is partial and says why."""

    def write(path: str, _: int) -> str:
        return library.reference_code(path).replace("order_by(Author.name", "order_by(Author.id")

    limits = Limits(fix_iterations=2, attempts_per_failure=1)
    journal = add_run(factory.database, options=RunOptions(limits=limits))
    factory.work(journal, Librarian(write))
    run = journal.run()
    assert (run.state, run.resume_state) == (RunState.FAILED, RunState.TESTING)
    assert "tests" in (run.error or "").lower()

    status = {task.key: task.status for task in journal.tasks()}
    assert status["BE-2"] == TaskStatus.FAILED
    assert status["REL-1"] == TaskStatus.FAILED
    assert status["BE-3"] == TaskStatus.COMPLETED
    application = factory.application()
    assert application.status == "partial"
    failed = [gate["key"] for gate in application.gates if not gate["passed"]]
    assert "tests" in failed
    assert "package" not in failed


def test_a_task_that_cannot_be_finished_stops_the_run(factory: Factory) -> None:
    def write(path: str, _: int) -> str:
        return "def nothing() -> None: ..." if path == AUTHORS else library.reference_code(path)

    limits = Limits(attempts_per_answer=1, attempts_per_task=2)
    journal = add_run(factory.database, options=RunOptions(limits=limits))
    model = Librarian(write)
    factory.work(journal, model)
    run = journal.run()
    assert (run.state, run.resume_state) == (RunState.FAILED, RunState.DEVELOPING)
    status = {task.key: task.status for task in journal.tasks()}
    assert (status["BE-1"], status["BE-2"]) == (TaskStatus.UNVERIFIED, TaskStatus.FAILED)
    assert status["BE-3"] == TaskStatus.BLOCKED
    assert model.written[AUTHORS] == 2
    assert json.dumps(run.error).count("BE-2") == 1
