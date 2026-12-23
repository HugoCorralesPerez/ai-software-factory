"""Does the finished application work as a whole, outside its test suites?

The frontend compiled for production is served by the real server, with a real database file, in
its own process. That is how it will be delivered.
"""

import re
import time
from collections.abc import Callable

import httpx2

from ai_factory.domain.blueprint import Blueprint
from ai_factory.quality.results import Case, CaseStatus, SuiteName, SuiteResult
from ai_factory.quality.running import (
    DidNotStartError,
    RunningApplication,
    application,
    create_samples,
)
from ai_factory.workspace.tools import ProjectTools

_ASSET = re.compile(r'(?:src|href)="(/assets/[^"]+)"')


SURVIVES = "Data survives a restart"


def run_smoke(tools: ProjectTools, blueprint: Blueprint) -> SuiteResult:
    started = time.monotonic()
    with application(tools, "smoke") as app:
        cases = [_attempt("The application starts and answers", app.start)]
        if cases[0].status is CaseStatus.PASSED:
            checks: list[tuple[str, Callable[[], None]]] = [
                ("It serves the compiled interface", lambda: _interface(app.client)),
                ("Every page opens from its address", lambda: _addresses(app.client, blueprint)),
                ("Unknown API addresses answer in JSON", lambda: _unknown(app.client)),
                (SURVIVES, lambda: _persistence(app, blueprint)),
            ]
            cases += [_attempt(name, check) for name, check in checks]
    duration = round((time.monotonic() - started) * 1000)
    return SuiteResult.from_cases(SuiteName.SMOKE, cases, duration_ms=duration)


def _attempt(name: str, check: Callable[[], None]) -> Case:
    started = time.monotonic()
    message = ""
    try:
        check()
    except (AssertionError, DidNotStartError, httpx2.HTTPError) as error:
        message = str(error) or type(error).__name__
    return Case(
        suite=SuiteName.SMOKE,
        name=name,
        status=CaseStatus.FAILED if message else CaseStatus.PASSED,
        duration_ms=round((time.monotonic() - started) * 1000),
        message=message[:600],
        details=message,
    )


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _interface(client: httpx2.Client) -> None:
    index = client.get("/")
    _expect(index.status_code == 200, f"GET / answered {index.status_code}")
    _expect('id="root"' in index.text, "The page has no place for the application")
    assets = _ASSET.findall(index.text)
    _expect(bool(assets), "The page loads no compiled code")
    for asset in assets:
        status = client.get(asset).status_code
        _expect(status == 200, f"GET {asset} answered {status}")


def _addresses(client: httpx2.Client, blueprint: Blueprint) -> None:
    for page in blueprint.pages:
        response = client.get(page.route)
        served = response.status_code == 200 and 'id="root"' in response.text
        _expect(served, f"GET {page.route} answered {response.status_code}")


def _unknown(client: httpx2.Client) -> None:
    response = client.get("/api/this-does-not-exist")
    kind = response.headers.get("content-type", "")
    _expect(response.status_code == 404, f"It answered {response.status_code}")
    _expect(kind.startswith("application/json"), f"It answered with {kind or 'no type'}")


def _persistence(app: RunningApplication, blueprint: Blueprint) -> None:
    created = create_samples(blueprint, app.client)
    app.restart()
    for entity in blueprint.entities:
        stored = app.client.get(entity.path).json()
        _expect(created[entity.resource] in stored, f"The {entity.label.lower()} was lost")
