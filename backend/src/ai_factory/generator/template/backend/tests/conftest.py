"""Fixtures: every test gets the real application on top of an empty in-memory database."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, StaticPool
from sqlalchemy.orm import Session

import app.models  # noqa: F401 - registers every model on Base
from app.core.database import Base, build_engine, get_db
from app.main import app


@pytest.fixture
def engine() -> Iterator[Engine]:
    engine = build_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Session for tests that call services directly."""
    with Session(engine, expire_on_commit=False) as db:
        yield db


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    def get_test_db() -> Iterator[Session]:
        # One session per request, exactly like the real dependency.
        with Session(engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    # Without entering the lifespan, so tests never touch the real database file. An unexpected
    # exception makes the test fail with its own traceback.
    yield TestClient(app)
    app.dependency_overrides.clear()
