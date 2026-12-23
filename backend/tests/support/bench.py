"""A workbench whose model says what the test wants."""

from pathlib import Path
from unittest.mock import create_autospec

from ai_factory.agents.gateway import ModelGateway
from ai_factory.agents.workbench import Workbench
from ai_factory.persistence.database import Database
from ai_factory.preferences import RunOptions
from ai_factory.sandbox.base import never_stop
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support.fakes import ScriptedProvider
from tests.support.records import add_run


def make_bench(
    database: Database,
    provider: ScriptedProvider,
    root: Path,
    *,
    tools: ProjectTools | None = None,
    options: RunOptions | None = None,
) -> Workbench:
    options = options or RunOptions()
    journal = add_run(database, options=options)
    gateway = ModelGateway(
        provider,
        "scripted-model",
        options,
        journal,
        check_stop=never_stop,
        external_allowed=False,
    )
    return Workbench(
        gateway=gateway,
        journal=journal,
        files=ProjectFiles(root),
        tools=tools or create_autospec(ProjectTools, instance=True),
    )
