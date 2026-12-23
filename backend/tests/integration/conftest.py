"""Fixtures for tests that run real tools in the real sandbox."""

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


@pytest.fixture
def make_tools(toolchain: Toolchain, sandbox: Sandbox) -> Callable[[Path], ProjectTools]:
    def make(root: Path) -> ProjectTools:
        return ProjectTools(root=root, sandbox=sandbox, toolchain=toolchain, limits=Limits())

    return make
