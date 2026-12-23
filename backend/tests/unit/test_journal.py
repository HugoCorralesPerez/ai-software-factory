import pytest
from sqlalchemy import select

from ai_factory.domain.errors import InvalidTransitionError
from ai_factory.domain.states import RunActivity, RunState, TaskStatus
from ai_factory.orchestrator.journal import MAX_STORED_OUTPUT, RunJournal
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Event, Finding, SandboxExecution, TestCase, TestRun
from ai_factory.sandbox.base import Execution, Outcome
from tests.support.records import add_run, task


@pytest.fixture
def journal(database: Database) -> RunJournal:
    return add_run(database, state=RunState.CREATED)


def events(database: Database, kind: str) -> list[Event]:
    with database.read() as session:
        return list(session.scalars(select(Event).where(Event.kind == kind).order_by(Event.seq)))


def test_phases_follow_the_state_machine(journal: RunJournal, database: Database) -> None:
    journal.move_to(RunState.ANALYZING, "Reading the specification")
    with pytest.raises(InvalidTransitionError):
        journal.move_to(RunState.COMPLETED, "Done!")
    assert journal.run().state == RunState.ANALYZING
    assert [e.data["to"] for e in events(database, "phase")] == ["analyzing"]


def test_a_change_of_phase_says_how_much_had_been_worked(
    journal: RunJournal, database: Database
) -> None:
    journal.set_active_time(12.5)
    journal.move_to(RunState.ANALYZING, "Reading the specification")
    journal.set_active_time(20)
    journal.move_to(RunState.FAILED, "The model is gone", error="Ollama is not reachable")
    journal.reopen()
    assert [e.data["worked"] for e in events(database, "phase")] == [12.5, 20, 20]


def test_the_time_of_work_is_saved_with_each_record(journal: RunJournal) -> None:
    journal.clock = lambda: 42.5
    result = Execution(("tool",), Outcome.EXITED, 0, "", "", 10, 20)
    journal.execution("Test", "seatbelt", result, task_id=None)
    assert journal.run().active_seconds == 42.5


def test_a_failed_run_remembers_where_it_was(journal: RunJournal) -> None:
    journal.move_to(RunState.ANALYZING, "Reading the specification")
    journal.move_to(RunState.FAILED, "The model is gone", error="Ollama is not reachable")
    run = journal.run()
    assert (run.state, run.activity) == (RunState.FAILED, RunActivity.FINISHED)
    assert (run.resume_state, run.error) == (RunState.ANALYZING, "Ollama is not reachable")
    assert run.finished_at is not None


def test_documents_are_versioned(journal: RunJournal) -> None:
    for text in ("first", "second"):
        journal.save_artifact(
            "requirements", "Requirements", agent="product_analyst", data={}, markdown=text
        )
    latest = journal.artifact("requirements")
    assert latest is not None
    assert (latest.version, latest.markdown) == (2, "second")


def test_an_unfinished_document_is_kept_but_not_announced(
    journal: RunJournal, database: Database
) -> None:
    for text, unfinished in (("one", True), ("one, two", True), ("one, two, three", False)):
        journal.save_artifact(
            "acceptance", "Tests", agent="qa", data={}, markdown=text, unfinished=unfinished
        )
        latest = journal.artifact("acceptance")
        assert latest is not None
        assert (latest.version, latest.markdown) == (0 if unfinished else 1, text)
    assert [e.message for e in events(database, "artifact")] == ["Tests"]


def test_task_lifecycle(journal: RunJournal, database: Database) -> None:
    journal.add_tasks([task("BE-1"), task("BE-2", 2)], [("BE-2", "BE-1")])
    first, second = journal.tasks()
    assert journal.dependencies() == {second.id: {first.id}}
    journal.set_task_status(first.id, TaskStatus.RUNNING)
    journal.set_task_status(first.id, TaskStatus.UNVERIFIED, summary="Two files")
    journal.set_task_status(first.id, TaskStatus.COMPLETED)
    done = journal.tasks()[0]
    assert (done.status, done.attempts, done.summary) == (TaskStatus.COMPLETED, 1, "Two files")
    assert done.started_at
    assert done.finished_at
    messages = [e.message for e in events(database, "task")]
    assert messages == [
        "BE-1 Task BE-1 started",
        "BE-1 Task BE-1 finished, waiting for verification",
        "BE-1 Task BE-1 completed and verified",
    ]


def test_interrupted_tasks_go_back_to_pending(journal: RunJournal) -> None:
    journal.add_tasks([task("BE-1"), task("BE-2", 2)], [])
    first, second = journal.tasks()
    journal.set_task_status(first.id, TaskStatus.RUNNING)
    journal.set_task_status(second.id, TaskStatus.UNVERIFIED)
    changed = journal.change_tasks(
        {TaskStatus.RUNNING}, TaskStatus.PENDING, reason="the platform restarted"
    )
    assert changed == 1
    assert [t.status for t in journal.tasks()] == [TaskStatus.PENDING, TaskStatus.UNVERIFIED]


def test_long_outputs_keep_their_beginning_and_end(journal: RunJournal, database: Database) -> None:
    text = "start" + "x" * (MAX_STORED_OUTPUT * 2) + "end"
    result = Execution(("tool",), Outcome.EXITED, 1, text, "", 10, 20)
    journal.execution("Test", "seatbelt", result, task_id=None)
    with database.read() as session:
        stored = session.scalars(select(SandboxExecution)).one().stdout
    assert stored.startswith("start")
    assert stored.endswith("end")
    assert "characters omitted" in stored
    assert len(stored) < MAX_STORED_OUTPUT + 100


def test_every_test_run_is_kept(journal: RunJournal) -> None:
    for failed in (1, 0):
        journal.test_run(
            TestRun(iteration=0, trigger="initial", passed=2 - failed, failed=failed, skipped=0),
            [TestCase(suite="api", name="works", status="failed" if failed else "passed")],
        )
    latest = journal.latest_test_run()
    assert latest is not None
    run, cases = latest
    assert (run.failed, run.passed, [case.status for case in cases]) == (0, 2, ["passed"])


def finding(title: str, *, source: str = "tool:x", line: int = 1) -> Finding:
    return Finding(
        agent="security_auditor", source=source, category="secrets", severity="high",
        title=title, description="", path="app/main.py", line=line,
    )  # fmt: skip


def test_findings_are_compared_with_the_previous_audit(
    journal: RunJournal, database: Database
) -> None:
    journal.replace_findings("security_auditor", [finding("one"), finding("two")])
    journal.replace_findings("security_auditor", [finding("two", line=7), finding("three")])
    assert [(f.title, f.line) for f in journal.open_findings()] == [("two", 7), ("three", 1)]
    with database.read() as session:
        found = {f.title: f.status for f in session.scalars(select(Finding))}
    assert found == {"one": "fixed", "two": "open", "three": "open"}


def test_what_an_audit_did_not_check_stays_as_it_was(journal: RunJournal) -> None:
    opinion, fact = finding("Unclear name", source="model"), finding("Open port")
    journal.replace_findings("security_auditor", [opinion, fact])
    journal.replace_findings("security_auditor", [], keep=("model",))
    assert [f.title for f in journal.open_findings()] == ["Unclear name"]


def test_approvals_pause_the_run(journal: RunJournal) -> None:
    journal.request_approval("requirements", "Please review the requirements")
    assert journal.run().activity == RunActivity.WAITING_APPROVAL
    approval = journal.approval("requirements")
    assert approval is not None
    assert approval.status == "pending"
