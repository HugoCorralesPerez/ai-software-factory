"""Imports that a Python file forgot, when there is only one place they can come from.

The counterpart of ``tidy`` for the backend. What is left over, and the order, are matters for Ruff.
"""

import re

from ai_factory.workspace.files import ProjectFiles

_SOURCES = "backend/app/"
_OFFERED = re.compile(r"^(?:class|def) (\w+)|^([A-Z]\w+) = ", re.MULTILINE)
_MISSING = re.compile(r"Undefined name `(\w+)`")

_PACKAGES = {
    "decimal": ("ROUND_HALF_UP", "Decimal"),
    "typing": ("Annotated", "Any", "Literal", "Self"),
    "pydantic": ("BaseModel", "ConfigDict", "Field", "field_validator", "model_validator"),
    "sqlalchemy": (
        *("CheckConstraint", "ForeignKey", "Numeric", "String", "Text", "UniqueConstraint"),
        *("and_", "case", "desc", "extract", "func", "literal", "or_", "select"),
    ),
    "sqlalchemy.orm": (
        *("Mapped", "Session", "aliased", "joinedload", "mapped_column", "relationship"),
        "selectinload",
    ),
}
_ALIASES = {"dt": "import datetime as dt"}


def modules_of(files: ProjectFiles) -> dict[str, str]:
    """Module that offers each name. A name that two modules offer is nobody's."""
    found = {name: package for package, names in _PACKAGES.items() for name in names}
    repeated: set[str] = set()
    for path in files.paths():
        if not path.startswith(_SOURCES) or not path.endswith(".py"):
            continue
        module = path.removeprefix("backend/").removesuffix(".py").replace("/", ".")
        for names in _OFFERED.findall(files.read(path)):
            name = names[0] or names[1]
            if name in found and found[name] != module:
                repeated.add(name)
            found[name] = module
    return {name: module for name, module in found.items() if name not in repeated}


def add_missing_imports(code: str, problems: list[str], modules: dict[str, str]) -> str:
    """The same code with the imports that the linter misses. Ruff puts them in their place."""
    statements = []
    for name in dict.fromkeys(_MISSING.findall("\n".join(problems))):
        if name in _ALIASES:
            statements.append(_ALIASES[name])
        elif name in modules:
            statements.append(f"from {modules[name]} import {name}")
    if not statements:
        return code
    lines = code.splitlines(keepends=True)
    first = next((i for i, line in enumerate(lines) if line.startswith(("import ", "from "))), None)
    if first is None:
        return code
    return "".join([*lines[:first], *(f"{line}\n" for line in statements), *lines[first:]])
