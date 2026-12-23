"""SQLite access for several threads of one process."""

import secrets
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, event
from sqlalchemy.orm import Session

MIGRATIONS = Path(__file__).parent / "migrations"
_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


class _Sequence:
    """Numbers made of the time and some chance, which only grow.

    Several can be asked for in the same millisecond. They also have to come out in order, because
    the lists of the platform are sorted by them.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = 0

    def next(self) -> int:
        with self._lock:
            now = (int(time.time() * 1000) << 40) | secrets.randbits(40)
            self._last = max(now, self._last + 1)
            return self._last


_sequence = _Sequence()


def new_id(prefix: str) -> str:
    """Identifier that sorts by creation time, such as ``run_01jf3k...``."""
    value = _sequence.next()
    digits = ""
    for _ in range(18):
        value, index = divmod(value, 32)
        digits = _ALPHABET[index] + digits
    return f"{prefix}_{digits}"


class Database:
    def __init__(self, url: str) -> None:
        self.engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
        event.listen(self.engine, "connect", _configure_connection)
        event.listen(self.engine, "begin", _begin)

    def migrate(self) -> None:
        """Bring the schema to the latest version."""
        config = Config()
        config.set_main_option("script_location", str(MIGRATIONS))
        with self.engine.connect() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            connection.commit()

    @contextmanager
    def read(self) -> Iterator[Session]:
        with Session(self.engine, expire_on_commit=False) as session:
            yield session

    @contextmanager
    def write(self) -> Iterator[Session]:
        """One transaction: everything inside is stored, or nothing is."""
        bind = self.engine.execution_options(immediate=True)
        with Session(bind, expire_on_commit=False) as session, session.begin():
            yield session

    def close(self) -> None:
        self.engine.dispose()


def _configure_connection(connection: Any, _record: Any) -> None:
    # SQLAlchemy starts the transactions, so the driver must not do it by itself.
    connection.isolation_level = None
    for pragma in ("journal_mode=WAL", "synchronous=NORMAL", "foreign_keys=ON"):
        connection.execute(f"PRAGMA {pragma}")


def _begin(connection: Connection) -> None:
    # Writers take the lock from the start. Upgrading a read transaction later fails when another
    # thread has written in between, no matter how long the timeout is.
    immediate = connection.get_execution_options().get("immediate", False)
    connection.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")
