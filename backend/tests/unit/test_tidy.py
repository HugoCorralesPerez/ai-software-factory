"""Mechanical corrections of the code a model writes."""

from pathlib import Path

import pytest

from ai_factory.agents.profiles import PLATFORM
from ai_factory.quality.tidy import Export, exports_of, tidy
from ai_factory.workspace.files import ProjectFiles

FORM = "frontend/src/components/categories/CategoryForm.tsx"


@pytest.fixture
def exports(tmp_path: Path) -> dict[str, Export]:
    files = ProjectFiles(tmp_path)
    for path, code in {
        "lib/form.ts": "export function useForm() {}\nexport function required() {}\n",
        "lib/format.ts": "export function today() {}\n",
        "api/types.ts": "export interface Category {}\nexport type CategoryInput = {};\n",
        "api/categories.ts": "export function useCategories() {}\n",
        "components/ui/index.ts": 'export {\n  type Option,\n  TextField,\n} from "./fields";\n',
        "components/ui/fields.tsx": "export function TextField() {}\nexport type Option = {};\n",
        "pages/HomePage.test.tsx": "export const notForOthers = 1;\n",
    }.items():
        files.write(f"frontend/src/{path}", code, author=PLATFORM)
    return exports_of(files)


def test_the_public_face_of_a_folder_is_what_counts(exports: dict[str, Export]) -> None:
    assert exports["TextField"] == Export("frontend/src/components/ui")
    assert exports["Option"] == Export("frontend/src/components/ui", is_type=True)
    assert exports["Category"] == Export("frontend/src/api/types", is_type=True)
    assert "notForOthers" not in exports


def test_a_name_the_project_offers_is_imported(exports: dict[str, Export]) -> None:
    code = (
        'import { useForm } from "../../lib/form";\n'
        'import { TextField } from "../ui";\n\n'
        "export function CategoryForm({ initial }: { initial?: Category }) {}\n"
    )
    problems = [
        "Line 4: Cannot find name 'Category'.",
        "Line 5: Cannot find name 'required'. Did you mean 'require'?",
        "Line 6: Cannot find name 'somethingElse'.",
    ]
    assert tidy(FORM, code, problems, exports) == (
        'import type { Category } from "../../api/types";\n'
        'import { required, useForm } from "../../lib/form";\n'
        'import { TextField } from "../ui";\n\n'
        "export function CategoryForm({ initial }: { initial?: Category }) {}\n"
    )


def test_an_import_nobody_uses_disappears(exports: dict[str, Export]) -> None:
    code = (
        'import { useCategories } from "../../api/categories";\n'
        'import {\n  SelectField,\n  TextField,\n} from "../ui";\n\n'
        "export const a = TextField;\n"
    )
    problems = [
        "Line 1: Identifier 'useCategories' is imported but never used. Consider removing it.",
        "Line 3: Type 'SelectField' is imported but never used. Consider removing it.",
    ]
    expected = 'import { TextField } from "../ui";\n\nexport const a = TextField;\n'
    assert tidy(FORM, code, problems, exports) == expected


def test_a_name_is_taken_from_the_module_that_has_it(exports: dict[str, Export]) -> None:
    code = 'import { today, useForm } from "../../lib/form";\n\nuseForm(today());\n'
    assert tidy(FORM, code, ["Line 1: whatever"], exports) == (
        'import { useForm } from "../../lib/form";\n'
        'import { today } from "../../lib/format";\n\n'
        "useForm(today());\n"
    )


def test_a_value_nobody_uses_disappears_whole(exports: dict[str, Export]) -> None:
    code = (
        "const OPTIONS = [\n"
        '  { value: "a", label: "A" },\n'
        "];\n"
        "\n"
        "export function CategoryForm() {\n"
        "  const months = useMonths();\n"
        "  const { data: rows = [], isLoading, error } = useCategories({ a: 1, b: 2 });\n"
        "  return rows ?? error;\n"
        "}\n"
    )
    problems = [
        "Line 1: Variable 'OPTIONS' is declared but never used. Unused variables should start…",
        "Line 6: Variable 'months' is declared but never used.",
        "Line 7: Variable 'isLoading' is declared but never used.",
    ]
    assert tidy(FORM, code, problems, exports) == (
        "\n"
        "export function CategoryForm() {\n"
        "  const { data: rows = [], error } = useCategories({ a: 1, b: 2 });\n"
        "  return rows ?? error;\n"
        "}\n"
    )


def test_types_and_functions_nobody_uses_disappear_too(exports: dict[str, Export]) -> None:
    code = (
        "interface Row {\n  id: number;\n}\n"
        "type Rows = Row[];\n"
        "function total(rows: number[]) {\n  return rows.length;\n}\n"
        "export const a = 1;\n"
    )
    problems = [
        "Line 1: Interface 'Row' is declared but never used.",
        "Line 4: Type 'Rows' is declared but never used.",
        "Line 5: Function 'total' is declared but never used.",
    ]
    assert tidy(FORM, code, problems, exports) == "export const a = 1;\n"


def test_what_needs_judgement_is_left_alone(exports: dict[str, Export]) -> None:
    code = (
        'import React from "react";\n\n'
        "export function CategoryForm() {\n"
        "  const [open, setOpen] = useState(false);\n"
        "  return open;\n"
        "}\n"
    )
    problems = [
        "Line 4: Variable 'setOpen' is declared but never used.",
        "Line 5: Type 'string' is not assignable to type 'number'.",
        "Line 6: Cannot find name 'inventedHelper'.",
    ]
    assert tidy(FORM, code, problems, exports) == code


def test_other_kinds_of_import_stay(exports: dict[str, Export]) -> None:
    code = 'import React from "react";\n\nexport const a = <TextField />;\n'
    fixed = tidy(FORM, code, ["Line 3: Cannot find name 'TextField'."], exports)
    assert fixed == (
        'import { TextField } from "../ui";\n'
        'import React from "react";\n\nexport const a = <TextField />;\n'
    )


def test_a_parenthesis_is_closed_with_a_parenthesis(exports: dict[str, Export]) -> None:
    code = "<DataTable\n  actions={(row) => (\n    <RowActions label={row.name} />\n  }}\n/>;\n"
    fixed = tidy(FORM, code, ["Line 4: ')' expected.", "Line 4: Identifier expected."], exports)
    assert fixed == code.replace("  }}\n", "  )}\n")
    assert tidy(FORM, code, ["Line 3: ')' expected."], exports) == code
