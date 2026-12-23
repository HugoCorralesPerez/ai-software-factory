"""Fixtures for tests that run real tools in the real sandbox."""

import shutil
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from ai_factory.config import Settings
from ai_factory.domain.errors import ToolchainMissingError
from ai_factory.preferences import Limits
from ai_factory.sandbox import select_sandbox
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.toolchain import Toolchain, ToolchainManager
from ai_factory.workspace.tools import ProjectTools
from tests.support import library

type MakeTools = Callable[[Path], ProjectTools]


@pytest.fixture(scope="session")
def toolchain() -> Toolchain:
    """The toolchain of this machine; it is too large to install for every test run."""
    try:
        return ToolchainManager(Settings().home).current()
    except ToolchainMissingError:
        pytest.skip("Toolchain not installed: run 'ai-factory toolchain build'")


@pytest.fixture(scope="session")
def sandbox() -> Sandbox:
    if sys.platform != "darwin":
        pytest.skip("No isolation backend for this system")
    return select_sandbox()


@pytest.fixture(scope="session")
def make_tools(toolchain: Toolchain, sandbox: Sandbox) -> MakeTools:
    def make(root: Path) -> ProjectTools:
        return ProjectTools(root=root, sandbox=sandbox, toolchain=toolchain, limits=Limits())

    return make


@pytest.fixture(scope="session")
def pristine(make_tools: MakeTools, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The reference application with the format of the project. Nobody writes in it."""
    root = tmp_path_factory.mktemp("pristine") / "project"
    library.write_project(root)
    tools = make_tools(root)
    tools.ruff("Format", "check", "--fix", "--quiet", ".")
    tools.ruff("Format", "format", "--quiet", ".")
    source = tools.frontend / "src"
    tools.node("Format", "prettier", ["--write", "src", "--log-level", "warn"], writable=[source])
    return root


@pytest.fixture
def reference_tools(pristine: Path, make_tools: MakeTools, tmp_path: Path) -> ProjectTools:
    """A copy of the reference application to spoil, and the tools to test it."""
    root = tmp_path / "project"
    shutil.copytree(pristine, root, symlinks=True)
    return make_tools(root)
