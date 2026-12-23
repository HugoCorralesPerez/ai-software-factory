"""A real browser that can see the generated application and nothing else.

The interface is code written by a model. It gets the same treatment as the rest of that code: no
network beyond the application itself, an empty environment and Chromium's own sandbox.
"""

import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import (
    Browser,
    ConsoleMessage,
    Error,
    Locator,
    Page,
    Request,
    Route,
    ViewportSize,
    expect,
    sync_playwright,
)
from playwright.sync_api import TimeoutError as TooSlowError

from ai_factory.domain.errors import FactoryError

DESKTOP = ViewportSize(width=1280, height=800)
PHONE = ViewportSize(width=390, height=844)
PATIENCE_MS = 5000
_BREATH_MS = 40
_QUIET_BREATHS = 3

# A failed request is judged by what the page tells the user, not by this line in the console.
_EXPECTED_NOISE = "Failed to load resource"

# What JavaScript writes when the data was not what the code expected.
_NONSENSE = re.compile(r"\bInvalid Date\b|\bNaN\b|\bundefined\b|\[object Object\]")


class BrowserMissingError(FactoryError):
    """There is no browser to run these tests with."""


def browser_version() -> str:
    """Version of the browser that will run the tests. Fails if there is none."""
    with open_browser() as browser:
        return browser.version


@contextmanager
def open_browser() -> Iterator[Browser]:
    with tempfile.TemporaryDirectory(prefix="browser-") as home, sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(
                chromium_sandbox=True,
                args=["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
                env={"HOME": home, "PATH": "/usr/bin:/bin"},
            )
        except Error as error:
            reason = error.message.strip().partition("\n")[0]
            raise BrowserMissingError(
                f"Chromium could not start ({reason}). "
                "Install it with 'playwright install --only-shell chromium'."
            ) from error
        try:
            yield browser
        finally:
            browser.close()


@contextmanager
def visit(browser: Browser, base_url: str, viewport: ViewportSize) -> Iterator["Visitor"]:
    """A person who opens the application for the first time."""
    context = browser.new_context(
        base_url=base_url,
        viewport=viewport,
        locale="en-US",
        reduced_motion="reduce",
        service_workers="block",
        accept_downloads=False,
    )
    try:
        yield Visitor(context.new_page(), base_url)
    finally:
        context.close()


class Visitor:
    """What a person can do in the application, and what they notice.

    Everything is found by its visible name, as a person or a screen reader would. The messages of
    the failures are written for whoever has to correct the page.
    """

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.problems: list[str] = []
        self.requests: list[Request] = []
        """Finished requests, the oldest first."""
        self._base_url = base_url
        self._pending: set[Request] = set()
        page.set_default_timeout(PATIENCE_MS)
        page.on("pageerror", lambda error: self.problems.append(f"Uncaught error: {error}"))
        page.on("console", self._listen)
        page.on("request", self._pending.add)
        page.on("requestfailed", self._pending.discard)
        page.on("requestfinished", self._finish)
        page.route("**/*", self._guard)

    def _listen(self, message: ConsoleMessage) -> None:
        if message.type == "error" and _EXPECTED_NOISE not in message.text:
            self.problems.append(f"Error in the console: {message.text[:400]}")

    def _finish(self, request: Request) -> None:
        self._pending.discard(request)
        self.requests.append(request)

    def _guard(self, route: Route) -> None:
        url = route.request.url
        if url.startswith(f"{self._base_url}/"):
            route.continue_()
        else:
            self.problems.append(f"The page asked for {url[:200]}, outside the application")
            route.abort()

    # Moving around ----------------------------------------------------------------------------

    def open(self, route: str, title: str) -> None:
        self.page.goto(route)
        self.expect_page(title)

    def follow(self, title: str) -> None:
        """Open a page from the main menu."""
        menu = self.page.get_by_role("navigation", name="Main")
        self._click(menu.get_by_role("link", name=title, exact=True), f"the link '{title}'")
        self.expect_page(title)

    def reload(self) -> None:
        self.page.reload()

    def expect_page(self, title: str) -> None:
        heading = self.page.get_by_role("heading", level=1, name=title, exact=True)
        self._see(heading, f"The page does not show its title '{title}'")
        self.settle()

    def settle(self) -> None:
        """Wait until the page has everything it asked for, and nothing it did asks for more."""
        quiet = 0
        for _ in range(PATIENCE_MS // _BREATH_MS):
            quiet = 0 if self._pending else quiet + 1
            if quiet == _QUIET_BREATHS:
                return
            self.page.wait_for_timeout(_BREATH_MS)
        waiting = ", ".join(sorted({request.url for request in self._pending}))
        raise AssertionError(f"The page keeps waiting for {waiting}")

    # Dialogs and forms ------------------------------------------------------------------------

    def press(self, name: str, *, inside: Locator | None = None) -> None:
        place = inside or self.page.get_by_role("main")
        button = place.get_by_role("button", name=name, exact=True)
        self._click(button.first, f"the button '{name}'")

    def dialog(self, title: str) -> Locator:
        found = self.page.get_by_role("dialog", name=title, exact=True)
        self._see(found, f"The dialog '{title}' did not open")
        return found

    def expect_closed(self, dialog: Locator, title: str) -> None:
        try:
            expect(dialog).to_have_count(0, timeout=PATIENCE_MS)
        except AssertionError:
            said = " / ".join(dialog.get_by_role("alert").all_inner_texts())
            reason = f". It says: {said}" if said else ""
            raise AssertionError(f"The dialog '{title}' stayed open{reason}") from None

    def fill(self, place: Locator, label: str, value: str | bool) -> None:
        control = place.get_by_label(label, exact=True)
        self._see(control, f"There is no field '{label}'")
        try:
            if isinstance(value, bool):
                control.set_checked(value)
            elif control.evaluate("element => element.tagName") == "SELECT":
                control.select_option(value)
            else:
                control.fill(value)
        except TooSlowError:
            raise AssertionError(f"The field '{label}' does not accept '{value}'") from None

    def expect_invalid(self, place: Locator, label: str) -> None:
        control = place.get_by_label(label, exact=True)
        try:
            expect(control).to_have_attribute("aria-invalid", "true", timeout=PATIENCE_MS)
        except AssertionError:
            raise AssertionError(f"The field '{label}' is not marked as invalid") from None

    # Reading ----------------------------------------------------------------------------------

    def records(self) -> Locator:
        """Rows of the records the page manages."""
        rows = self.page.get_by_role("main").locator("tbody tr")
        named = re.compile(r"^(Edit|Delete) ")
        return rows.filter(has=self.page.get_by_role("button", name=named))

    def expect_records(self, count: int, when: str) -> None:
        try:
            expect(self.records()).to_have_count(count, timeout=PATIENCE_MS)
        except AssertionError:
            found = self.records().count()
            raise AssertionError(
                f"{when}, the list has {found} records instead of {count}"
            ) from None

    def expect_text(self, text: str, when: str) -> None:
        main = self.page.get_by_role("main")
        try:
            expect(main).to_contain_text(text, timeout=PATIENCE_MS)
        except AssertionError:
            raise AssertionError(f"{when}, the page does not show '{text}'") from None

    def expect_alert(self, when: str, text: str = "") -> None:
        alert = self.page.get_by_role("alert").filter(has_text=text).first
        wanted = f"the message '{text}'" if text else "any error message"
        self._see(alert, f"{when}, the page does not show {wanted}")

    def expect_no_alert(self, when: str) -> None:
        alerts = self.page.get_by_role("alert")
        if alerts.count():
            text = " ".join(alerts.first.inner_text().split())
            raise AssertionError(f"{when}, the page shows an error: {text}")

    def expect_no_sideways_scroll(self) -> None:
        wide = self.page.evaluate(_WIDEST)
        if wide:
            raise AssertionError(f"The page is wider than the screen. The widest element is {wide}")

    def expect_no_problems(self) -> None:
        if self.problems:
            raise AssertionError("; ".join(dict.fromkeys(self.problems)))
        nonsense = _NONSENSE.search(self.visible_text())
        if nonsense:
            raise AssertionError(f"The page shows '{nonsense.group()}' where a value should be")

    def picture(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=path, animations="disabled")

    def visible_text(self) -> str:
        return self.page.locator("body").inner_text()

    def _click(self, target: Locator, description: str) -> None:
        try:
            target.click()
        except TooSlowError:
            raise AssertionError(f"There is no way to press {description}") from None

    @staticmethod
    def _see(target: Locator, complaint: str) -> None:
        try:
            expect(target).to_be_visible(timeout=PATIENCE_MS)
        except AssertionError:
            raise AssertionError(complaint) from None


_WIDEST = """() => {
  const limit = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth <= limit + 1) return "";
  // What is inside something that scrolls on its own does not make the page wider.
  const isContained = (element) => {
    let node = element;
    while (node && node !== document.body) {
      const floats = ["absolute", "fixed"].includes(getComputedStyle(node).position);
      const parent = floats ? node.offsetParent : node.parentElement;
      if (parent && getComputedStyle(parent).overflowX !== "visible") return true;
      node = parent;
    }
    return false;
  };
  let widest = null;
  for (const element of document.querySelectorAll("body *")) {
    const right = element.getBoundingClientRect().right;
    if (right > limit + 1 && (!widest || right > widest.right) && !isContained(element)) {
      widest = { element, right };
    }
  }
  if (!widest) return "unknown";
  const { element, right } = widest;
  const text = element.textContent.trim().slice(0, 40);
  const name = `<${element.tagName.toLowerCase()} class="${element.getAttribute("class") ?? ""}">`;
  return `${name} with the text "${text}", which ends at ${Math.round(right)} of ${limit} pixels`;
}"""
