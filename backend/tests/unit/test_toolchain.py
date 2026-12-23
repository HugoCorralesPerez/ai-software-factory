"""Which versions of Node the pinned packages accept."""

import inspect
import json
import sys
from pathlib import Path

import pytest

from ai_factory.documents import manual
from ai_factory.sandbox.toolchain import (
    NODE_MANIFEST,
    SUPPORTED_NODE,
    python_programs,
    supports_node,
)


@pytest.mark.parametrize(
    "version", ["22.22.2", "22.30.0", "24.15.0", "26.0.0", "26.15.1", "27.1.0"]
)
def test_supported(version: str) -> None:
    assert supports_node(version)


@pytest.mark.parametrize(
    "version", ["20.19.0", "22.12.0", "22.22.1", "23.11.0", "24.14.9", "25.9.0"]
)
def test_not_supported(version: str) -> None:
    assert not supports_node(version)


def test_the_documents_and_the_template_say_the_same() -> None:
    engines = json.loads(NODE_MANIFEST.read_text())["engines"]
    assert engines["node"] == "^22.22.2 || ^24.15.0 || >=26.0.0"
    assert SUPPORTED_NODE in (NODE_MANIFEST.parents[1] / "Makefile").read_text()
    assert SUPPORTED_NODE in inspect.getsource(manual)


def test_the_interpreter_behind_a_launcher_can_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path))
    assert python_programs() == (tmp_path / "bin",)

    interpreter = tmp_path / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()
    assert python_programs() == (tmp_path / "bin", interpreter)
