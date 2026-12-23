"""Tables. Everything a person may want to know about a run is a row in one of these."""

import datetime as dt
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, MetaData, String, Text, UniqueConstraint
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from ai_factory.persistence.database import new_id


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class UtcDateTime(TypeDecorator[dt.datetime]):
    """Aware datetimes in Python, UTC in a database that has no time zones."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> dt.datetime | None:  # noqa: ARG002
        if value is None:
            return None
        if value.tzinfo is None:
            msg = "Naive datetimes are not stored"
            raise ValueError(msg)
        return value.astimezone(dt.UTC).replace(tzinfo=None)  # type: ignore[no-any-return]

    def process_result_value(self, value: Any, dialect: Dialect) -> dt.datetime | None:  # noqa: ARG002
        return value.replace(tzinfo=dt.UTC) if value is not None else None


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        dt.datetime: UtcDateTime,
        dict[str, Any]: JSON,
        list[Any]: JSON,
        list[str]: JSON,
    }


def _key(prefix: str) -> Mapped[str]:
    return mapped_column(String(40), primary_key=True, default=lambda: new_id(prefix))


def _run_key() -> Mapped[str]:
    return mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)


def _task_key() -> Mapped[str | None]:
    return mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), index=True)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = _key("prj")
    name: Mapped[str] = mapped_column(String(120))
    specification: Mapped[str] = mapped_column(Text)
    """Exactly what the user wrote. Never rewritten."""
    technologies: Mapped[list[str]] = mapped_column(default=list)
    constraints: Mapped[str] = mapped_column(Text, default="")
    acceptance_criteria: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (UniqueConstraint("project_id", "number"),)

    id: Mapped[str] = _key("run")
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int]
    state: Mapped[str] = mapped_column(String(30), index=True)
    activity: Mapped[str] = mapped_column(String(30), index=True)
    resume_state: Mapped[str | None] = mapped_column(String(30))
    """Phase to go back to when a failed or cancelled run is resumed."""
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120))
    options: Mapped[dict[str, Any]] = mapped_column(default=dict)
    iteration: Mapped[int] = mapped_column(default=0)
    """How many times the correction loop has run."""
    grants: Mapped[int] = mapped_column(default=1)
    """How many times its limits were granted: once, plus one for each time a person resumes it."""
    active_seconds: Mapped[float] = mapped_column(default=0.0)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)
    started_at: Mapped[dt.datetime | None]
    finished_at: Mapped[dt.datetime | None]


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (UniqueConstraint("run_id", "key"),)

    id: Mapped[str] = _key("tsk")
    run_id: Mapped[str] = _run_key()
    key: Mapped[str] = mapped_column(String(20))
    """Short name used by people and documents, such as ``BE-2``."""
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    agent: Mapped[str] = mapped_column(String(40), index=True)
    phase: Mapped[str] = mapped_column(String(30))
    kind: Mapped[str] = mapped_column(String(30))
    subject: Mapped[str] = mapped_column(String(120), default="")
    """Resource, report or page the work is about."""
    priority: Mapped[str] = mapped_column(String(10), default="must")
    status: Mapped[str] = mapped_column(String(20), index=True)
    files: Mapped[list[str]] = mapped_column(default=list)
    criteria: Mapped[list[str]] = mapped_column(default=list)
    attempts: Mapped[int] = mapped_column(default=0)
    summary: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)
    started_at: Mapped[dt.datetime | None]
    finished_at: Mapped[dt.datetime | None]


class TaskDependency(Base):
    __tablename__ = "task_dependencies"

    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )
    depends_on_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )


class Event(Base):
    """Append-only log. The sequence number is what clients use to follow a run live."""

    __tablename__ = "events"
    __table_args__ = {"sqlite_autoincrement": True}  # noqa: RUF012

    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[str] = _run_key()
    task_id: Mapped[str | None] = _task_key()
    at: Mapped[dt.datetime] = mapped_column(default=utcnow)
    kind: Mapped[str] = mapped_column(String(40))
    level: Mapped[str] = mapped_column(String(10), default="info")
    agent: Mapped[str | None] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Artifact(Base):
    """Document produced by a phase. A new version never replaces an old one."""

    __tablename__ = "artifacts"
    __table_args__ = (UniqueConstraint("run_id", "kind", "version"),)

    id: Mapped[str] = _key("art")
    run_id: Mapped[str] = _run_key()
    kind: Mapped[str] = mapped_column(String(40))
    version: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    agent: Mapped[str] = mapped_column(String(40))
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    markdown: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class FileChange(Base):
    __tablename__ = "file_changes"

    id: Mapped[str] = _key("chg")
    run_id: Mapped[str] = _run_key()
    task_id: Mapped[str | None] = _task_key()
    path: Mapped[str] = mapped_column(String(300), index=True)
    action: Mapped[str] = mapped_column(String(10))
    origin: Mapped[str] = mapped_column(String(10))
    agent: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text, default="")
    content_hash: Mapped[str] = mapped_column(String(64))
    diff: Mapped[str] = mapped_column(Text, default="")
    lines_added: Mapped[int] = mapped_column(default=0)
    lines_removed: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class ModelCall(Base):
    """One request to a language model, kept whole: the prompt is part of the evidence."""

    __tablename__ = "model_calls"

    id: Mapped[str] = _key("llm")
    run_id: Mapped[str] = _run_key()
    task_id: Mapped[str | None] = _task_key()
    agent: Mapped[str] = mapped_column(String(40), index=True)
    purpose: Mapped[str] = mapped_column(String(200))
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120))
    attempt: Mapped[int] = mapped_column(default=1)
    system: Mapped[str] = mapped_column(Text)
    messages: Mapped[list[Any]] = mapped_column(default=list)
    response: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20))
    issues: Mapped[list[str]] = mapped_column(default=list)
    prompt_tokens: Mapped[int] = mapped_column(default=0)
    completion_tokens: Mapped[int] = mapped_column(default=0)
    duration_ms: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class SandboxExecution(Base):
    __tablename__ = "sandbox_executions"

    id: Mapped[str] = _key("exe")
    run_id: Mapped[str] = _run_key()
    task_id: Mapped[str | None] = _task_key()
    purpose: Mapped[str] = mapped_column(String(120))
    command: Mapped[str] = mapped_column(Text)
    backend: Mapped[str] = mapped_column(String(20))
    outcome: Mapped[str] = mapped_column(String(20))
    exit_code: Mapped[int | None]
    duration_ms: Mapped[int]
    peak_memory_mb: Mapped[int]
    stdout: Mapped[str] = mapped_column(Text, default="")
    stderr: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class TestRun(Base):
    __tablename__ = "test_runs"
    __test__ = False  # not a test, whatever pytest thinks of the name

    id: Mapped[str] = _key("tst")
    run_id: Mapped[str] = _run_key()
    iteration: Mapped[int]
    trigger: Mapped[str] = mapped_column(String(30))
    passed: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)
    skipped: Mapped[int] = mapped_column(default=0)
    backend_coverage: Mapped[float | None]
    frontend_coverage: Mapped[float | None]
    suites: Mapped[list[Any]] = mapped_column(default=list)
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[dt.datetime | None]


class TestCase(Base):
    __tablename__ = "test_cases"
    __table_args__ = (Index("ix_test_cases_test_run_id_status", "test_run_id", "status"),)
    __test__ = False

    id: Mapped[str] = _key("cas")
    test_run_id: Mapped[str] = mapped_column(ForeignKey("test_runs.id", ondelete="CASCADE"))
    suite: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(Text)
    file: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(10))
    duration_ms: Mapped[int] = mapped_column(default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[str] = mapped_column(Text, default="")
    criteria: Mapped[list[str]] = mapped_column(default=list)


class FixAttempt(Base):
    __tablename__ = "fix_attempts"

    id: Mapped[str] = _key("fix")
    run_id: Mapped[str] = _run_key()
    task_id: Mapped[str | None] = _task_key()
    iteration: Mapped[int]
    signature: Mapped[str] = mapped_column(String(64), index=True)
    agent: Mapped[str] = mapped_column(String(40))
    path: Mapped[str] = mapped_column(String(300))
    failure: Mapped[str] = mapped_column(Text)
    """Original error, as reported by the tool. Kept even after it is fixed."""
    diagnosis: Mapped[str] = mapped_column(Text, default="")
    outcome: Mapped[str] = mapped_column(String(20))
    result: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[str] = _key("fnd")
    run_id: Mapped[str] = _run_key()
    agent: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(40))
    """``tool:<name>`` for verified facts, ``model`` for an opinion with quoted evidence."""
    category: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    path: Mapped[str] = mapped_column(String(300), default="")
    line: Mapped[int | None]
    evidence: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="open")
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class Approval(Base):
    """A decision only a person can take."""

    __tablename__ = "approvals"

    id: Mapped[str] = _key("apr")
    run_id: Mapped[str] = _run_key()
    subject: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)
    decided_at: Mapped[dt.datetime | None]


class Application(Base):
    """A packaged result of a run, complete or partial."""

    __tablename__ = "applications"

    id: Mapped[str] = _key("app")
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), unique=True)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(60))
    version: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20))
    """``verified`` when every release gate passed, ``partial`` otherwise."""
    technologies: Mapped[list[str]] = mapped_column(default=list)
    gates: Mapped[list[Any]] = mapped_column(default=list)
    archive: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int]
    created_at: Mapped[dt.datetime] = mapped_column(default=utcnow)


class Preference(Base):
    __tablename__ = "preferences"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict[str, Any]]
    updated_at: Mapped[dt.datetime] = mapped_column(default=utcnow, onupdate=utcnow)
