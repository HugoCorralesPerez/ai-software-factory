"""The suites say the truth: a correct application passes and each defect is caught and located."""

import pytest

from ai_factory.agents.profiles import PLATFORM
from ai_factory.quality.failures import analyse
from ai_factory.quality.results import Report, SuiteName, SuiteStatus
from ai_factory.quality.suites import run_code_suites, run_frontend, run_pytest
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support import library

BLUEPRINT = library.load_blueprint()


def edit(files: ProjectFiles, path: str, old: str, new: str) -> None:
    source = files.read(path)
    assert source.count(old) >= 1, f"{old!r} is not in {path}"
    files.write(path, source.replace(old, new, 1), author=PLATFORM)


def test_the_reference_application_passes_every_suite(reference_tools: ProjectTools) -> None:
    results = {
        suite.name: suite
        for suite in run_code_suites(reference_tools, ProjectFiles(reference_tools.root), BLUEPRINT)
    }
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
    reference_tools: ProjectTools, path: str, old: str, new: str
) -> None:
    files = ProjectFiles(reference_tools.root)
    edit(files, path, old, new)
    results = run_pytest(reference_tools, files)
    failures = analyse(BLUEPRINT, files, Report(tuple(results)).failures)
    assert failures, "the defect went unnoticed"
    assert all(path in failure.suspects for failure in failures)
    assert all(failure.test_source in failure.explain() for failure in failures)


def test_an_error_inside_a_file_accuses_only_that_file(reference_tools: ProjectTools) -> None:
    files = ProjectFiles(reference_tools.root)
    edit(files, MONTHLY, "month_range(month)", "month_range()")
    failures = analyse(BLUEPRINT, files, Report(tuple(run_pytest(reference_tools, files))).failures)
    assert {failure.suspects for failure in failures} == {(MONTHLY,)}


@pytest.mark.parametrize(
    ("path", "old", "new"),
    [
        (PAGE, "New book", "Add a book"),
        (PAGE, 'title="Books"', 'title="Library"'),
        (OVERVIEW, 'label="Spent this month"', 'label="Spending"'),
        (PAGE, "label={book.title}", "label={book.name}"),
        (FORM, 'label="Price"', 'label="Cost"'),
        (PAGE, "<FilterBar>", '<StatCard label="Books" value="3" />\n      <FilterBar>'),
    ],
)
def test_frontend_defects_are_caught_and_located(
    reference_tools: ProjectTools, path: str, old: str, new: str
) -> None:
    files = ProjectFiles(reference_tools.root)
    edit(files, path, old, new)
    results = run_frontend(reference_tools, files, BLUEPRINT)
    failures = analyse(BLUEPRINT, files, Report(tuple(results)).failures)
    assert failures, "the defect went unnoticed"
    assert all(path in failure.suspects for failure in failures)
