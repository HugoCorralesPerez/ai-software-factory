"""The browser journeys pass on a good application and notice what component tests cannot see."""

from pathlib import Path

import pytest

from ai_factory.agents.profiles import PLATFORM
from ai_factory.quality import e2e
from ai_factory.quality.e2e import pictures_dir, run_e2e
from ai_factory.quality.failures import analyse
from ai_factory.quality.journeys import journeys
from ai_factory.quality.results import SuiteStatus
from ai_factory.quality.suites import run_build
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support import library

BLUEPRINT = library.load_blueprint()
FORM = "frontend/src/components/books/BookForm.tsx"
PAGE = "frontend/src/pages/BooksPage.tsx"
OVERVIEW = "frontend/src/pages/OverviewPage.tsx"


def test_the_reference_application_passes_every_journey(reference_tools: ProjectTools) -> None:
    assert run_build(reference_tools).status is SuiteStatus.PASSED
    result = run_e2e(reference_tools, BLUEPRINT)
    assert [(case.name, case.message) for case in result.failures] == []
    assert result.status is SuiteStatus.PASSED
    assert len(result.cases) == len(journeys(BLUEPRINT)) > 15
    pictures = {path.name for path in pictures_dir(reference_tools.root).glob("*.png")}
    assert {"books.png", "books-phone.png", "overview.png"} <= pictures


@pytest.mark.parametrize(
    ("path", "old", "new", "journey", "message"),
    [
        (
            FORM,
            "initial?.notes",
            "undefined",
            "Books: a book is edited without losing its other data",
            "'Notes' was stored as None",
        ),
        (
            PAGE,
            '<DataTable\n          caption="Books"',
            (
                '<div className="w-[900px]">wide</div>)}{books.data && (<DataTable\n'
                '          caption="Books"'
            ),
            "Books: fits the screen of a phone",
            "wider than the screen",
        ),
        (
            OVERVIEW,
            "label: item.author,",
            'label: "Somebody",',
            "Overview: shows the stored data",
            "does not show 'Name 1'",
        ),
        (
            OVERVIEW,
            "export function OverviewPage() {",
            (
                'void fetch("https://example.com/track").catch(() => null);\n\n'
                "export function OverviewPage() {"
            ),
            "Overview: opens from the menu before there is any data",
            "example.com",
        ),
        (
            OVERVIEW,
            "label: item.author,",
            'label: `${item.author} ${new Date("soon").toLocaleDateString()}`,',
            "Overview: shows the stored data",
            "The page shows 'Invalid Date'",
        ),
    ],
)
def test_a_defect_that_only_a_browser_notices(
    reference_tools: ProjectTools,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    old: str,
    new: str,
    journey: str,
    message: str,
) -> None:
    files = ProjectFiles(reference_tools.root)
    source = files.read(path)
    assert old in source
    files.write(path, source.replace(old, new, 1), author=PLATFORM)
    assert run_build(reference_tools).status is SuiteStatus.PASSED
    chosen = [item for item in journeys(BLUEPRINT) if item.name == journey]
    monkeypatch.setattr(e2e, "journeys", lambda _: chosen)
    result = run_e2e(reference_tools, BLUEPRINT)
    assert [case.name for case in result.failures] == [journey]
    assert message in result.failures[0].message
    failure = analyse(BLUEPRINT, files, result.failures)[0]
    assert path in failure.suspects
    assert "Books" in failure.explain() or "Overview" in failure.explain()


def test_pictures_live_outside_the_package(reference_tools: ProjectTools) -> None:
    pictures = pictures_dir(reference_tools.root)
    pictures.mkdir(parents=True)
    (pictures / "books.png").write_bytes(b"png")
    assert not any(".sandbox" in path for path in ProjectFiles(Path(reference_tools.root)).paths())
