"""A run with everything real except the model."""

from collections.abc import Callable
from pathlib import Path
from unittest.mock import create_autospec

from ai_factory.config import Settings
from ai_factory.llm.base import CompletionRequest
from ai_factory.orchestrator.context import RunContext
from ai_factory.orchestrator.engine import build_context
from ai_factory.orchestrator.journal import RunJournal
from ai_factory.orchestrator.stop import StopSignal
from ai_factory.persistence.database import Database
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain
from tests.support.fakes import ScriptedProvider


def make_context(
    database: Database,
    settings: Settings,
    journal: RunJournal,
    model: Callable[[CompletionRequest], str],
    *,
    sandbox: Sandbox | None = None,
    toolchain: Toolchain | None = None,
) -> RunContext:
    """What the run service builds for a run. Called again, it is a restart of the platform."""
    return build_context(
        database,
        settings,
        journal,
        provider=ScriptedProvider(model),
        external_allowed=False,
        sandbox=sandbox or create_autospec(Sandbox, instance=True),
        toolchain=toolchain or create_autospec(Toolchain, instance=True),
        stop=StopSignal(limit_minutes=30, used_seconds=journal.run().active_seconds),
    )


def project_dir(ctx: RunContext) -> Path:
    return ctx.bench.files.root
