"""The checks applied to every file an agent writes, measured against known good and bad code."""

from collections.abc import Callable
from pathlib import Path

import pytest

from ai_factory.agents.profiles import PLATFORM
from ai_factory.generator.units import FileUnit, all_units
from ai_factory.quality.inspection import check_file, check_source, format_file
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support import library

pytestmark = [pytest.mark.sandbox, pytest.mark.toolchain]

BLUEPRINT = library.load_blueprint()
UNITS = {unit.path: unit for unit in all_units(BLUEPRINT)}


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> ProjectFiles:
    return library.write_project(tmp_path_factory.mktemp("library") / "project")


@pytest.fixture
def tools(project: ProjectFiles, make_tools: Callable[[Path], ProjectTools]) -> ProjectTools:
    return make_tools(project.root)


@pytest.mark.parametrize("path", UNITS)
def test_hand_written_code_is_accepted(path: str, tools: ProjectTools) -> None:
    unit = UNITS[path]
    assert check_source(unit, library.reference_code(path)) == []
    assert check_file(tools, BLUEPRINT, unit) == []


BACKEND_DEFECTS = [
    ("models/books.py", "Mapped[str | None] = mapped_column(Text)", "Mapped[str]", "notes must be optional"),
    ("models/books.py", '__tablename__ = "books"', '__tablename__ = "book"', '__tablename__ must be "books"'),
    ("models/books.py", '__table_args__ = (UniqueConstraint("title", "author_id"),)', "", "UniqueConstraint on author_id, title"),
    ("models/books.py", 'ForeignKey("authors.id"), index=True', "index=True", "author_id must reference authors.id"),
    ("models/authors.py", "(String(120), unique=True)", "(String(120))", "name must be unique"),
    ("models/books.py", "Numeric(12, 2)", "String(12, 2)", "price holds a decimal: its type must be Numeric(12, 2)"),
    ("models/books.py", "acquired_on: Mapped[dt.date]", "acquired_on: Mapped[dt.datetime]", "acquired_on holds a date"),
    ("schemas/books.py", "    author_id: int\n", "", "Missing fields: author_id"),
    ("schemas/books.py", "from_attributes=True", "str_strip_whitespace=True", "from_attributes"),
    ("schemas/authors.py", "country: str | None = Field(default=None, max_length=60)", "country: str", "country must be optional"),
    ("schemas/books.py", '"available", "borrowed"', '"free", "borrowed"', "rejects valid data"),
    ("services/books.py", "title_contains: str | None = None,", "", "does not accept the agreed arguments"),
    ("services/books.py", 'raise NotFoundError("Book not found")', "return None", "must raise NotFoundError"),
    ("services/books.py", "Book.acquired_on >= acquired_on_from", "Book.bought_on >= acquired_on_from", "bought_on"),
    ("services/reports/collection_value.py", "total or Decimal(0)", "total", "fails on an empty database"),
    ("services/books.py", "return list(db.scalars(query))", "return []", "must return the stored records"),
    ("services/reports/monthly_acquisitions.py", "author=name", "author=name.title", "when there are records"),
    ("services/reports/monthly_acquisitions.py", ".join(Book, Book.author_id == Author.id)", "", "cartesian product"),
    ("services/authors.py", "def delete_author", "def remove_author", "must define the function delete_author"),
    ("services/authors.py", "from sqlalchemy import select", "from sqlalchemy import selekt", "cannot be imported"),
    ("services/books.py", "db.add(book)\n    db.commit()\n    return book", "db.add(book)\n    db.commit()\n    return db.get(Book, 0)", "must return the stored Book, not NoneType"),
    ("services/books.py", "db.add(book)\n    db.commit()", "db.add(book)\n    db.flush()", "create_book does not store the record"),
    ("services/books.py", "book = Book(**data.model_dump())", 'book = Book(**data.model_dump(), number=1)', "create_book fails with valid data"),
    ("services/books.py", "    for name, value in data.model_dump().items():\n        setattr(book, name, value)", "    book.title = data.title", "update_book received"),
    ("services/books.py", "db.delete(get_book(db, book_id))\n    db.commit()", "db.delete(get_book(db, book_id))", "delete_book does not delete the record"),
]  # fmt: skip


@pytest.mark.parametrize(("name", "good", "bad", "expected"), BACKEND_DEFECTS)
def test_backend_defects_are_explained(
    name: str,
    good: str,
    bad: str,
    expected: str,
    tmp_path: Path,
    make_tools: Callable[[Path], ProjectTools],
) -> None:
    files = library.write_project(tmp_path / "project")
    unit = UNITS[f"backend/app/{name}"]
    code = files.read(unit.path)
    assert good in code
    files.write(unit.path, code.replace(good, bad), author=PLATFORM)
    problems = check_file(make_tools(files.root), BLUEPRINT, unit)
    assert expected in "\n".join(problems)


FRONTEND_DEFECTS = [
    ("pages/BooksPage.tsx", "book.title }", "book.name }", "Property 'name' does not exist"),
    ("components/books/BookForm.tsx", 'price: Number(values.price),', 'price: values.price,', "not assignable to type 'number'"),
    ("pages/AuthorsPage.tsx", "const deleteAuthor", "const unused = 1;\n  const deleteAuthor", "unused"),
    ("pages/OverviewPage.tsx", 'import { useState } from "react";', "", "useState"),
    ("pages/OverviewPage.tsx", 'title="Spending by author"', 'title="Spending"', "a bar chart with that exact title"),
    ("pages/BooksPage.tsx", "formatDate", "formatMonth", "'acquired_on' is a day"),
    ("pages/BooksPage.tsx", 'label="Status"', 'label="State"', 'No control has label="Status"'),
    ("pages/BooksPage.tsx", "<FilterBar>", '<StatCard label="Books" value="3" />\n      <FilterBar>', "The design of this page has no StatCard"),
    ("components/books/BookForm.tsx", 'label="Price"', 'label="Cost"', 'No control has label="Price"'),
]  # fmt: skip


@pytest.mark.parametrize(("name", "good", "bad", "expected"), FRONTEND_DEFECTS)
def test_frontend_defects_are_explained(
    name: str,
    good: str,
    bad: str,
    expected: str,
    tmp_path: Path,
    make_tools: Callable[[Path], ProjectTools],
) -> None:
    files = library.write_project(tmp_path / "project")
    unit = UNITS[f"frontend/src/{name}"]
    code = files.read(unit.path)
    assert good in code
    files.write(unit.path, code.replace(good, bad), author=PLATFORM)
    problems = check_file(make_tools(files.root), BLUEPRINT, unit)
    assert expected in "\n".join(problems)


def test_a_file_can_be_checked_before_the_rest_exists(
    tmp_path: Path, make_tools: Callable[[Path], ProjectTools]
) -> None:
    files = library.write_project(tmp_path / "project", with_units=False)
    tools = make_tools(files.root)
    for path in ("backend/app/models/authors.py", "frontend/src/components/authors/AuthorForm.tsx"):
        files.write(path, library.reference_code(path), author=PLATFORM)
        assert check_file(tools, BLUEPRINT, UNITS[path]) == []


def test_formatting_fixes_layout_and_import_order(
    tmp_path: Path, make_tools: Callable[[Path], ProjectTools]
) -> None:
    files = library.write_project(tmp_path / "project")
    tools = make_tools(files.root)
    python = UNITS["backend/app/models/authors.py"]
    react = UNITS["frontend/src/components/authors/AuthorForm.tsx"]
    messy = library.reference_code(python.path).replace("    ", "        ")
    old = "\nfrom enum import Enum\n\nclass Genre(str, Enum):\n    POETRY = 'poetry'\n"
    files.write(python.path, "import json\n" + messy.replace('"', "'") + old, author=PLATFORM)
    files.write(
        react.path, library.reference_code(react.path).replace("\n  ", "\n"), author=PLATFORM
    )
    format_file(tools, python)
    format_file(tools, react)
    assert "import json" not in files.read(python.path)
    assert "class Genre(StrEnum):" in files.read(python.path)
    assert files.read(react.path) == library.reference_code(react.path)


@pytest.mark.parametrize(
    ("path", "line", "expected"),
    [
        ("backend/app/services/books.py", "import os", "operating system"),
        ("backend/app/services/books.py", "import requests", "not a dependency"),
        ("backend/app/services/books.py", "eval('1')", "Dynamic code"),
        ("backend/app/services/books.py", 'db.execute(text("DELETE FROM books"))', "raw SQL"),
        ("backend/app/services/books.py", "x = 1  # noqa", "silencing"),
        ("backend/app/services/books.py", "return None  # placeholder", "unfinished"),
        ("backend/app/services/books.py", "raise NotImplementedError", "unfinished"),
        ("frontend/src/pages/BooksPage.tsx", "// TODO: show the chart", "unfinished"),
        ("frontend/src/pages/BooksPage.tsx", "{/* Placeholder for the list */}", "unfinished"),
        ("backend/app/services/books.py", "query.where(a == b & c >= d)", "and_(first, second)"),
        (
            "backend/app/services/books.py",
            "query.where((a == b) & (c >= d))",
            "and_(first, second)",
        ),
        ("frontend/src/pages/BooksPage.tsx", "const x: any = 1;", "'any'"),
        ("frontend/src/pages/BooksPage.tsx", 'import x from "lodash";', "may not be imported"),
        ("frontend/src/pages/BooksPage.tsx", "<p dangerouslySetInnerHTML={x} />", "raw HTML"),
        ("frontend/src/pages/BooksPage.tsx", 'await fetch("/api/books");', "hooks of src/api"),
    ],
)
def test_forbidden_constructs_are_rejected(path: str, line: str, expected: str) -> None:
    unit: FileUnit = UNITS[path]
    assert any(expected in problem for problem in check_source(unit, f"{line}\n"))
