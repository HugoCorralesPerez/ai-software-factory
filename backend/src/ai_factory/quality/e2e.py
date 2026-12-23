"""End-to-end tests: the application as it will be delivered, used from a real browser."""

import time
from pathlib import Path

import httpx2
from playwright.sync_api import Browser, Error

from ai_factory.domain.blueprint import Blueprint
from ai_factory.quality.browser import BrowserMissingError, Visitor, open_browser, visit
from ai_factory.quality.journeys import Journey, Scene, journeys
from ai_factory.quality.results import Case, CaseStatus, SuiteName, SuiteResult
from ai_factory.quality.running import DidNotStartError, RunningApplication, application
from ai_factory.workspace.tools import ProjectTools

_MAX_VISIBLE_TEXT = 1200


def pictures_dir(root: Path) -> Path:
    """Where the screenshots of the last execution are."""
    return root / ".sandbox" / "pictures"


def run_e2e(tools: ProjectTools, blueprint: Blueprint) -> SuiteResult:
    started = time.monotonic()
    pictures = pictures_dir(tools.root)
    for old in pictures.glob("*.png"):
        old.unlink()
    cases: list[Case] = []
    try:
        with open_browser() as browser, application(tools, "e2e") as app:
            app.start(tools.check_stop)
            for journey in journeys(blueprint):
                tools.check_stop()
                app.reset(tools.check_stop)
                cases.append(_travel(browser, app, blueprint, journey, pictures))
    except BrowserMissingError as error:
        return SuiteResult.not_run(SuiteName.E2E, str(error))
    except (DidNotStartError, httpx2.HTTPError) as error:
        return SuiteResult.error(SuiteName.E2E, f"The application stopped: {error}")
    duration = round((time.monotonic() - started) * 1000)
    return SuiteResult.from_cases(SuiteName.E2E, cases, duration_ms=duration)


def _travel(
    browser: Browser,
    app: RunningApplication,
    blueprint: Blueprint,
    journey: Journey,
    pictures: Path,
) -> Case:
    started = time.monotonic()
    message = seen = ""
    with visit(browser, app.base_url, journey.viewport) as visitor:
        try:
            journey.walk(Scene(blueprint, app, visitor))
            visitor.expect_no_problems()
            if journey.picture:
                visitor.picture(pictures / f"{journey.picture}.png")
        except (AssertionError, Error, httpx2.HTTPError) as error:
            message = _explain(error, visitor)
            seen = _look(visitor)
    return Case(
        suite=SuiteName.E2E,
        name=journey.name,
        status=CaseStatus.FAILED if message else CaseStatus.PASSED,
        file=journey.files[0],
        duration_ms=round((time.monotonic() - started) * 1000),
        message=message,
        details=f"What the page showed at that moment:\n{seen}" if seen else "",
        frames=tuple((path, 0) for path in reversed(journey.files)),
    )


def _explain(error: Exception, visitor: Visitor) -> str:
    """What went wrong, and the errors of the page that may be behind it."""
    text = error.message if isinstance(error, Error) else str(error)
    first = text.strip().partition("\n")[0]
    noticed = [problem for problem in dict.fromkeys(visitor.problems) if problem not in first]
    return "\n".join([first or type(error).__name__, *noticed[:5]])


def _look(visitor: Visitor) -> str:
    try:
        text = visitor.visible_text()
    except Error:
        return "(the page did not answer)"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)[:_MAX_VISIBLE_TEXT]
