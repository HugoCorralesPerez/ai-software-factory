"""The command line, with a scripted model behind it."""

import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import create_autospec

import pytest

from ai_factory import cli
from ai_factory.config import Settings
from ai_factory.demo import DEMO_NAME, DEMO_SPECIFICATION
from ai_factory.domain.states import RunState
from ai_factory.orchestrator import engine
from ai_factory.orchestrator.context import Step
from ai_factory.orchestrator.service import RunService
from ai_factory.persistence.database import Database
from ai_factory.persistence.models import Project
from ai_factory.platform import Platform
from ai_factory.preferences import ModelPreferences, Preferences, save_preferences
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from tests.support.fakes import ScriptedProvider
from tests.support.librarian import Librarian
from tests.support.requirements import SPECIFICATION

type Command = Callable[..., object]


@pytest.fixture
def command(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Command:
    """Run ``ai-factory`` with some arguments and return what it leaves to the terminal."""
    monkeypatch.setenv("FACTORY_HOME", str(settings.home))

    def call(*arguments: str) -> object:
        monkeypatch.setattr(sys, "argv", ["ai-factory", *arguments])
        with pytest.raises(SystemExit) as end:
            cli.main()
        return end.value.code

    return call


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Database:
    """A platform whose model answers from a script and whose runs end after the plan."""
    database = Database(settings.database_url)
    database.migrate()
    save_preferences(database, Preferences(model=ModelPreferences(model="scripted-model")))

    def make(chosen: Settings) -> Platform:
        service = RunService(
            database,
            chosen,
            provider=lambda _name, _settings: ScriptedProvider(Librarian()),
            sandbox=lambda: create_autospec(Sandbox, instance=True),
            toolchain=lambda: create_autospec(Toolchain, instance=True),
        )
        return Platform(chosen, service=service)

    ending = Step(RunState.FAILED, "End of the test", error="It ends here")
    monkeypatch.setitem(engine.PHASES, RunState.DEVELOPING, lambda _: ending)
    monkeypatch.setattr(cli, "Platform", make)
    return database


def projects(database: Database) -> list[Project]:
    with database.read() as session:
        return session.query(Project).all()


def test_a_specification_file_becomes_a_run(
    command: Command, scripted: Database, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "small-library.md"
    file.write_text(SPECIFICATION, encoding="utf-8")
    assert command("run", str(file)) == 1
    printed = capsys.readouterr().out
    assert "Small library, run run_" in printed
    assert "with scripted-model" in printed
    assert "Architecture ready" in printed
    assert "FAILED after 0 min" in printed
    assert printed.rstrip().endswith("It ends here")
    assert [(p.name, p.specification) for p in projects(scripted)] == [
        ("Small library", SPECIFICATION)
    ]


def test_the_demonstration_uses_its_specification_as_it_is(
    command: Command, scripted: Database
) -> None:
    command("demo")
    demo = projects(scripted)[0]
    assert (demo.name, demo.specification, demo.is_demo) == (DEMO_NAME, DEMO_SPECIFICATION, True)


@pytest.mark.usefixtures("scripted")
def test_an_interruption_is_not_a_failure(
    command: Command, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def interrupt(*_: object) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_follow", interrupt)
    assert command("demo") == 130
    assert "It continues the next time" in capsys.readouterr().out


def test_mistakes_are_explained_in_one_line(command: Command, settings: Settings) -> None:
    assert command("run", "nothing.txt") == "Error: There is no file nothing.txt"
    running = Platform(settings)
    running.open()
    try:
        answer = str(command("demo"))
    finally:
        running.close()
    assert "Another AI Software Factory is already using" in answer


def test_the_doctor_says_what_is_missing(
    command: Command, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command("doctor") == 1
    printed = capsys.readouterr().out
    assert "✗ Language model" in printed
    assert "ai-factory setup" in printed
