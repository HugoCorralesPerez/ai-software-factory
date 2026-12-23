"""Take the pictures of docs/assets from the platform that is running on this computer.

Nothing is prepared for the photo: they show the runs that the database really has. The picture of
the monitor needs a run in progress, and the one of the application needs a verified one.

Usage, from backend/:  uv run python ../scripts/take-screenshots.py [name ...]
"""

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
from playwright.sync_api import Page, sync_playwright

ASSETS = Path(__file__).parents[1] / "docs" / "assets"
BASE = f"http://127.0.0.1:{os.environ.get('FACTORY_PORT', '8400')}"
SIZE = {"width": 1440, "height": 900}

Shot = Callable[[Page, httpx2.Client], None]


def visit(page: Page, path: str) -> None:
    page.goto(path)
    page.locator("main h1").first.wait_for()
    page.get_by_label("Loading").first.wait_for(state="detached")
    page.wait_for_timeout(900)  # the entrance animations


def latest(items: list[dict[str, Any]], what: str, **wanted: str) -> dict[str, Any]:
    for item in items:
        if all(item[key] == value for key, value in wanted.items()):
            return item
    raise LookupError(f"There is no {what} to show")


def finished_run(api: httpx2.Client) -> str:
    return str(latest(api.get("/runs").json(), "completed run", state="completed")["id"])


def dashboard(page: Page, _: httpx2.Client) -> None:
    visit(page, "/")


def new_project(page: Page, _: httpx2.Client) -> None:
    visit(page, "/new?demo")


def monitor(page: Page, api: httpx2.Client) -> None:
    run = latest(api.get("/runs").json(), "run in progress", activity="running")
    visit(page, f"/monitor/{run['id']}")


def agents(page: Page, _: httpx2.Client) -> None:
    visit(page, "/agents")


def testing(page: Page, _: httpx2.Client) -> None:
    visit(page, "/testing")


def results(page: Page, api: httpx2.Client) -> None:
    visit(page, f"/runs/{finished_run(api)}/results")


def architecture(page: Page, api: httpx2.Client) -> None:
    visit(page, f"/runs/{finished_run(api)}/architecture")


def tasks(page: Page, api: httpx2.Client) -> None:
    visit(page, f"/runs/{finished_run(api)}/tasks")


def application(page: Page, api: httpx2.Client) -> None:
    """The generated application itself, as "Try it" starts it, with what somebody typed in it."""
    chosen = latest(api.get("/applications").json(), "verified application", status="verified")
    page.goto(api.post(f"/applications/{chosen['id']}/preview", timeout=90).json()["url"])
    page.locator("main h1").first.wait_for()
    page.wait_for_timeout(1500)


SHOTS: dict[str, Shot] = {
    "dashboard": dashboard,
    "new-project": new_project,
    "monitor": monitor,
    "agents": agents,
    "testing": testing,
    "results": results,
    "architecture": architecture,
    "tasks": tasks,
    "application": application,
}


def main() -> None:
    names = sys.argv[1:] or list(SHOTS)
    ASSETS.mkdir(parents=True, exist_ok=True)
    with httpx2.Client(base_url=f"{BASE}/api/v1") as api, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(
            base_url=BASE, viewport=SIZE, device_scale_factor=1.5, color_scheme="dark", locale="en-US"
        )
        for name in names:
            page = context.new_page()
            try:
                SHOTS[name](page, api)
                page.screenshot(path=ASSETS / f"{name}.png")
                sys.stdout.write(f"{name}.png\n")
            except LookupError as error:
                sys.stdout.write(f"{name}: {error}\n")
            finally:
                page.close()
        browser.close()


if __name__ == "__main__":
    main()
