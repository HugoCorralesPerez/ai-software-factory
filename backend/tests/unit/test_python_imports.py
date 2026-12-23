"""Imports that a model forgot in the backend."""

from pathlib import Path

import pytest

from ai_factory.agents.profiles import PLATFORM
from ai_factory.quality.python_imports import add_missing_imports, modules_of
from ai_factory.workspace.files import ProjectFiles


@pytest.fixture
def modules(tmp_path: Path) -> dict[str, str]:
    files = ProjectFiles(tmp_path)
    for path, code in {
        "app/core/errors.py": "class NotFoundError(Exception):\n    pass\n",
        "app/core/types.py": "Month = Annotated[str, 1]\n\n\ndef month_of(date):\n    pass\n",
        "app/models/books.py": "class Book(Base):\n    pass\n",
        "app/schemas/books.py": "class BookRead(BaseModel):\n    pass\n\n\nclass Page:\n    pass\n",
        "app/schemas/authors.py": "class Page:\n    pass\n",
        "tests/test_books.py": "class OnlyForTests:\n    pass\n",
    }.items():
        files.write(f"backend/{path}", code, author=PLATFORM)
    return modules_of(files)


def test_the_project_and_its_packages_offer_names(modules: dict[str, str]) -> None:
    assert modules["Decimal"] == "decimal"
    assert modules["Session"] == "sqlalchemy.orm"
    assert modules["Month"] == modules["month_of"] == "app.core.types"
    assert modules["Book"] == "app.models.books"
    assert not {"Page", "OnlyForTests"} & modules.keys()


def test_forgotten_imports_are_added(modules: dict[str, str]) -> None:
    code = '"""Books."""\n\nfrom app.models.books import Book\n\nprice: Decimal\n'
    problems = [
        "Line 5: Undefined name `Decimal` (F821)",
        "Line 8: Undefined name `Decimal` (F821)",
        "Line 9: Undefined name `dt` (F821)",
        "The module cannot be imported:\nNameError: name 'Decimal' is not defined",
    ]
    assert add_missing_imports(code, problems, modules) == (
        '"""Books."""\n\n'
        "from decimal import Decimal\nimport datetime as dt\nfrom app.models.books import Book\n\n"
        "price: Decimal\n"
    )


def test_what_nobody_offers_goes_back_to_the_author(modules: dict[str, str]) -> None:
    code = "from app.models.books import Book\n\nloan = Loan()\n"
    assert add_missing_imports(code, ["Line 3: Undefined name `Loan` (F821)"], modules) == code
    assert add_missing_imports(code, ["Line 3: Something else (E1)"], modules) == code
