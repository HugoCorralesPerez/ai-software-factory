"""The reference application, written by hand, that every generator and check is measured against."""

from pathlib import Path

from ai_factory.agents.profiles import PLATFORM
from ai_factory.domain.blueprint import Blueprint
from ai_factory.generator import scaffold
from ai_factory.generator.units import all_units
from ai_factory.workspace.files import ProjectFiles

REFERENCE = scaffold.TEMPLATE_DIR.parent / "reference" / "library"


def load_blueprint() -> Blueprint:
    return Blueprint.model_validate_json((REFERENCE / "blueprint.json").read_text())


def reference_code(path: str) -> str:
    """Hand-written content of an agent-owned file."""
    return (REFERENCE / path).read_text()


def write_project(root: Path, *, with_units: bool = True) -> ProjectFiles:
    """Template, derived files and, unless told otherwise, the code an agent would write."""
    root.mkdir(parents=True, exist_ok=True)
    files = ProjectFiles(root)
    blueprint = load_blueprint()
    for file in [*scaffold.template_files(blueprint), *scaffold.derived_files(blueprint)]:
        files.write(file.path, file.content, author=PLATFORM)
    if with_units:
        for unit in all_units(blueprint):
            files.write(unit.path, reference_code(unit.path), author=PLATFORM)
    return files
