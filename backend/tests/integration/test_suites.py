"""The suites say the truth: a correct application passes and each defect is caught and located."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from ai_factory.agents.profiles import PLATFORM
from ai_factory.quality.failures import analyse
from ai_factory.quality.results import Report, SuiteName, SuiteStatus
from ai_factory.quality.suites import run_code_suites, run_frontend, run_pytest
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support import library

BLUEPRINT = library.load_blueprint()
MakeTools = Callable[[Path], ProjectTools]


@dataclass
class Workspace:
    files: ProjectFiles
    tools: ProjectTools


@pytest.fixture(scope="module")
def formatted(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("formatted") / "project"


@pytest.fixture
def workspace(formatted: Path, make_tools: MakeTools, tmp_path: Path) -> Iterator[Workspace]:
    """The reference application with the format of the project, fresh for each test."""
    tools = make_tools(formatted)
    if not formatted.exists():
        library.write_project(formatted)
        tools.ruff("Format", "check", "--fix", "--quiet", ".")
        tools.ruff("Format", "format", "--quiet", ".")
        source = tools.frontend / "src"
        tools.node(
            "Format", "prettier", ["--write", "src", "--log-level", "warn"], writable=[source]
        )
    files = ProjectFiles(formatted)
    before = {path: files.read(path) for path in files.paths()}
    yield Workspace(files, tools)
    for path in files.paths():
        files.restore(path, before.get(path))


def edit(files: ProjectFiles, path: str, old: str, new: str) -> None:
    source = files.read(path)
    assert source.count(old) >= 1, f"{old!r} is not in {path}"
    files.write(path, source.replace(old, new, 1), author=PLATFORM)


def test_the_reference_application_passes_every_suite(workspace: Workspace) -> None:
    results = {suite.name: suite for suite in run_code_suites(workspace.tools, workspace.files)}
    acceptance = results.pop(SuiteName.ACCEPTANCE)
    assert acceptance.status is SuiteStatus.NOT_RUN
    failures = [case for suite in results.values() for case in suite.failures]
    assert failures == []
    assert {suite.status for suite in results.values()} == {SuiteStatus.PASSED}
    assert (results[SuiteName.BACKEND].coverage or 0) > 80
    assert (results[SuiteName.FRONTEND].coverage or 0) > 60


BOOKS = "backend/app/services/books.py"
BOOK_SCHEMAS = "backend/app/schemas/books.py"
BOOK_MODEL = "backend/app/models/books.py"
AUTHORS = "backend/app/services/authors.py"
MONTHLY = "backend/app/services/reports/monthly_acquisitions.py"
FORM = "frontend/src/components/books/BookForm.tsx"
PAGE = "frontend/src/pages/BooksPage.tsx"
OVERVIEW = "frontend/src/pages/OverviewPage.tsx"


@pytest.mark.parametrize(
    ("path", "old", "new"),
    [
        (BOOKS, "Book.acquired_on <= acquired_on_to", "Book.acquired_on < acquired_on_to"),
        (BOOKS, "Book.status == status", "Book.status != status"),
        (BOOKS, "Book.acquired_on.desc()", "Book.acquired_on.asc()"),
        (BOOKS, "    db.commit()\n", ""),
        (BOOKS, 'raise NotFoundError("Book not found")', "return Book()"),
        (BOOK_SCHEMAS, "Field(ge=0, ", "Field("),
        (BOOK_SCHEMAS, "max_length=160", "max_length=200"),
        (BOOK_MODEL, '    __table_args__ = (UniqueConstraint("title", "author_id"),)\n', ""),
        (AUTHORS, "order_by(Author.name)", "order_by(Author.id)"),
        (AUTHORS, "db.delete(get_author(db, author_id))", "db.delete(None)"),
        (MONTHLY, "sum(item.book_count for item in by_author)", "rows[0][1]"),
        (MONTHLY, "month_range(month)", "month_range()"),
    ],
)
def test_backend_defects_are_caught_and_located(
    workspace: Workspace, path: str, old: str, new: str
) -> None:
    edit(workspace.files, path, old, new)
    results = run_pytest(workspace.tools, workspace.files)
    failures = analyse(BLUEPRINT, workspace.files, Report(tuple(results)).failures)
    assert failures, "the defect went unnoticed"
    assert all(path in failure.suspects for failure in failures)
    assert all(failure.test_source in failure.explain() for failure in failures)


@pytest.mark.parametrize(
    ("path", "old", "new"),
    [
        (PAGE, "New book", "Add a book"),
        (PAGE, 'title="Books"', 'title="Library"'),
        (OVERVIEW, 'label="Spent this month"', 'label="Spending"'),
        (PAGE, "label={book.title}", "label={book.name}"),
        (FORM, 'label="Price"', 'label="Cost"'),
    ],
)
def test_frontend_defects_are_caught_and_located(
    workspace: Workspace, path: str, old: str, new: str
) -> None:
    edit(workspace.files, path, old, new)
    results = run_frontend(workspace.tools, workspace.files)
    failures = analyse(BLUEPRINT, workspace.files, Report(tuple(results)).failures)
    assert failures, "the defect went unnoticed"
    assert all(path in failure.suspects for failure in failures)
