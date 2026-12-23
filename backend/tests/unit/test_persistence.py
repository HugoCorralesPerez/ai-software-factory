import datetime as dt
import threading
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.exc import IntegrityError, StatementError

from ai_factory.persistence.database import Database, new_id
from ai_factory.persistence.models import Base, Event, Project, Run
from ai_factory.preferences import Preferences, load_preferences, save_preferences


def test_migrations_produce_exactly_the_declared_tables(database: Database) -> None:
    with database.engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []


def test_migrating_twice_is_harmless(database: Database) -> None:
    database.migrate()


def test_identifiers_are_unique_and_sort_by_creation() -> None:
    first = new_id("run")
    threading.Event().wait(0.002)
    later = [new_id("run") for _ in range(500)]
    assert len(set(later)) == 500
    assert [first, *later] == sorted([first, *later]), "also those of the same millisecond"


def test_datetimes_come_back_in_utc(database: Database) -> None:
    madrid = dt.timezone(dt.timedelta(hours=2))
    with database.write() as session:
        session.add(
            Project(
                id="p",
                name="x",
                specification="y",
                created_at=dt.datetime(2026, 7, 1, 12, tzinfo=madrid),
            )
        )
    with database.read() as session:
        project = session.get_one(Project, "p")
    assert project.created_at == dt.datetime(2026, 7, 1, 10, tzinfo=dt.UTC)


def test_naive_datetimes_are_refused(database: Database) -> None:
    with pytest.raises(StatementError), database.write() as session:
        session.add(Project(name="x", specification="y", created_at=dt.datetime(2026, 7, 1)))  # noqa: DTZ001


def test_a_failed_write_leaves_nothing_behind(database: Database) -> None:
    def write_and_fail() -> None:
        with database.write() as session:
            session.add(Project(id="p", name="x", specification="y"))
            session.flush()
            raise RuntimeError

    with pytest.raises(RuntimeError):
        write_and_fail()
    with database.read() as session:
        assert session.get(Project, "p") is None


def test_foreign_keys_are_enforced(database: Database) -> None:
    with pytest.raises(IntegrityError), database.write() as session:
        session.add(
            Run(
                project_id="missing",
                number=1,
                state="created",
                activity="idle",
                provider="",
                model="",
            )
        )


def test_many_threads_can_write_at_once(database: Database) -> None:
    with database.write() as session:
        session.add(Project(id="p", name="x", specification="y"))
        session.flush()
        session.add(
            Run(
                id="r",
                project_id="p",
                number=1,
                state="created",
                activity="idle",
                provider="",
                model="",
            )
        )
    errors: list[Exception] = []

    def work(name: int) -> None:
        try:
            for step in range(25):
                with database.write() as session:
                    session.add(Event(run_id="r", kind="test", message=f"{name}:{step}"))
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    with database.read() as session:
        assert session.query(Event).count() == 200


def test_preferences_survive_a_restart(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'preferences.db'}"
    first = Database(url)
    first.migrate()
    assert load_preferences(first) == Preferences()
    changed = Preferences()
    changed.limits.fix_iterations = 7
    changed.permissions.external_providers = True
    save_preferences(first, changed)
    first.close()
    assert load_preferences(Database(url)) == changed
