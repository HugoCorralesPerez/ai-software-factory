"""Pytest plugin that reports every test as JSON. Runs inside the sandbox.

Usage: PYTHONPATH=<this directory> FACTORY_REPORT=<file> pytest -p factory_report

This file only depends on pytest, never on the platform.
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest


class JsonReport:
    def __init__(self, target: Path) -> None:
        self._target = target
        self._tests: dict[str, dict[str, Any]] = {}
        self._errors: list[dict[str, str]] = []

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if report.failed:
            self._errors.append({"file": report.nodeid, "details": str(report.longrepr)})

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        file, line, _ = report.location
        test = self._tests.setdefault(
            report.nodeid,
            {
                "file": file,
                "name": report.nodeid.partition("::")[2],
                "status": "passed",
                "seconds": 0.0,
                "message": "",
                "details": "",
                "line": (line or 0) + 1,
                "frames": [],
            },
        )
        test["seconds"] += report.duration
        if report.skipped:
            test["status"] = "skipped"
            test["message"] = str(report.longrepr)
        elif report.failed:
            test["status"] = "failed"
            crash = getattr(report.longrepr, "reprcrash", None)
            test["message"] = crash.message if crash else str(report.longrepr)
            test["details"] = _details(report.longrepr)
            test["frames"] = _frames(report.longrepr)

    def pytest_sessionfinish(self) -> None:
        content = {"tests": list(self._tests.values()), "errors": self._errors}
        self._target.write_text(json.dumps(content), encoding="utf-8")


def _tracebacks(representation: Any) -> list[tuple[Any, str]]:
    """Each traceback of an error with the sentence that links it to the next one."""
    chain = getattr(representation, "chain", None)
    if chain:
        return [(traceback, description or "") for traceback, _, description in chain]
    traceback = getattr(representation, "reprtraceback", None)
    return [(traceback, "")] if traceback else []


def _location(entry: Any) -> Any:
    """Where an entry happened, if it was in a file of the project."""
    location = getattr(entry, "reprfileloc", None)
    return location if location and not Path(location.path).is_absolute() else None


def _frames(representation: Any) -> list[list[Any]]:
    """Files and lines of the project the error went through, the deepest one last."""
    locations = [
        _location(entry)
        for traceback, _ in _tracebacks(representation)
        for entry in traceback.reprentries
    ]
    return [[location.path, location.lineno] for location in locations if location]


def _details(representation: Any) -> str:
    """The traceback without the steps inside libraries, which nobody here can change."""
    lines: list[str] = []
    for traceback, description in _tracebacks(representation):
        for entry in traceback.reprentries:
            location = _location(entry)
            if location:
                lines += [f"{location.path}:{location.lineno}: {location.message}", *entry.lines]
            elif entry is traceback.reprentries[-1]:
                lines += [line for line in entry.lines if line.startswith("E")]
        if description:
            lines.append(description)
    return "\n".join(lines) or str(representation)


def pytest_configure(config: pytest.Config) -> None:
    target = os.environ.get("FACTORY_REPORT")
    if target:
        config.pluginmanager.register(JsonReport(Path(target)), "factory-json-report")
