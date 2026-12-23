"""What a developer agent answers, checked and stored with the real tools."""

from collections.abc import Callable
from pathlib import Path

import pytest

from ai_factory.agents.developers import Order, write_file
from ai_factory.generator.units import all_units
from ai_factory.persistence.database import Database
from ai_factory.workspace.files import ProjectFiles
from ai_factory.workspace.tools import ProjectTools
from tests.support import library
from tests.support.bench import make_bench
from tests.support.fakes import ScriptedProvider
from tests.support.requirements import REQUIREMENTS

pytestmark = [pytest.mark.sandbox, pytest.mark.toolchain]

FORM = "frontend/src/components/authors/AuthorForm.tsx"
MODEL = "backend/app/models/books.py"
BLUEPRINT = library.load_blueprint()


@pytest.fixture
def project(tmp_path: Path) -> ProjectFiles:
    return library.write_project(tmp_path / "project")


def careless(code: str) -> str:
    """The same component as somebody writes it without looking at the imports."""
    types = 'import type { Author, AuthorInput } from "../../api/types";\n'
    form = "firstError, "
    assert types in code
    assert form in code
    return (
        code.replace(types, 'import { useAuthors } from "../../api/authors";\n')
        .replace(form, "", 1)
        .replace(
            "interface AuthorFormProps",
            'const OPTIONS = [\n  { value: "a", label: "A" },\n];\n\ninterface AuthorFormProps',
        )
        .replace("  const form = useForm({", "  const today = 1;\n  const form = useForm({")
    )


def test_careless_imports_do_not_cost_an_answer(
    project: ProjectFiles, database: Database, make_tools: Callable[[Path], ProjectTools]
) -> None:
    good = project.read(FORM)
    provider = ScriptedProvider([f"```tsx\n{careless(good)}```"])
    bench = make_bench(database, provider, project.root, tools=make_tools(project.root))
    unit = next(unit for unit in all_units(BLUEPRINT) if unit.path == FORM)

    write_file(bench, Order(blueprint=BLUEPRINT, requirements=REQUIREMENTS, unit=unit))

    assert len(provider.requests) == 1
    assert project.read(FORM) == good


def test_nor_do_they_in_the_backend(
    project: ProjectFiles, database: Database, make_tools: Callable[[Path], ProjectTools]
) -> None:
    good = project.read(MODEL)
    forgetful = good.replace("from decimal import Decimal\n", "").replace("Numeric, ", "")
    assert forgetful != good
    provider = ScriptedProvider([f"```python\n{forgetful}```"])
    bench = make_bench(database, provider, project.root, tools=make_tools(project.root))
    unit = next(unit for unit in all_units(BLUEPRINT) if unit.path == MODEL)

    write_file(bench, Order(blueprint=BLUEPRINT, requirements=REQUIREMENTS, unit=unit))

    assert len(provider.requests) == 1
    assert project.read(MODEL) == good


def test_a_mistake_is_explained_to_the_author(
    project: ProjectFiles, database: Database, make_tools: Callable[[Path], ProjectTools]
) -> None:
    good = project.read(FORM)
    wrong = good.replace("name: values.name.trim()", "nombre: values.name.trim()")
    assert wrong != good
    provider = ScriptedProvider([f"```tsx\n{wrong}```", f"```tsx\n{good}```"])
    bench = make_bench(database, provider, project.root, tools=make_tools(project.root))
    unit = next(unit for unit in all_units(BLUEPRINT) if unit.path == FORM)

    write_file(bench, Order(blueprint=BLUEPRINT, requirements=REQUIREMENTS, unit=unit))

    assert len(provider.requests) == 2
    complaint = provider.requests[1].messages[-1].content
    assert "nombre" in complaint
    assert "| " in complaint
    assert "nombre: values.name.trim()," in complaint
    assert project.read(FORM) == good
