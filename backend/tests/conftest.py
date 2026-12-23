"""Fixtures shared by unit and integration tests."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from ai_factory.config import Settings
from ai_factory.persistence.database import Database


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    database = Database(f"sqlite:///{tmp_path / 'factory.db'}")
    database.migrate()
    yield database
    database.close()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Configuration that never touches the data of the developer's own platform."""
    settings = Settings(_env_file=None, home=tmp_path / "home")
    settings.prepare()
    return settings
