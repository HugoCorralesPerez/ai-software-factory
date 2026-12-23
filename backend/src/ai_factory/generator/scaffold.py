"""Assemble the parts of a generated project that do not need an agent."""

import html
import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from ai_factory.domain.blueprint import Blueprint
from ai_factory.generator import python_code, python_tests, typescript_code, typescript_tests

TEMPLATE_DIR = Path(__file__).parent / "template"

# Hues that keep enough contrast and personality in both light and dark themes.
_ACCENT_HUES = (28, 145, 165, 200, 240, 262, 290, 330, 355)


class Origin(StrEnum):
    """Who is responsible for the content of a file."""

    TEMPLATE = "template"
    DERIVED = "derived"
    AGENT = "agent"


@dataclass(frozen=True)
class GeneratedFile:
    path: str
    content: str
    origin: Origin


def template_files(blueprint: Blueprint) -> list[GeneratedFile]:
    """Files every application shares, with its name and accent colour filled in."""
    files: list[GeneratedFile] = []
    for source in sorted(TEMPLATE_DIR.rglob("*")):
        if source.is_dir() or "__pycache__" in source.parts:
            continue
        relative = source.relative_to(TEMPLATE_DIR)
        # Dotfiles are stored with a "dot-" prefix so that no tool of this repository obeys them.
        target = relative.with_name(relative.name.replace("dot-", ".", 1))
        content = _fill(source.read_text(encoding="utf-8"), blueprint, target.suffix)
        files.append(GeneratedFile(target.as_posix(), content, Origin.TEMPLATE))
    return files


def _fill(text: str, blueprint: Blueprint, suffix: str) -> str:
    name = html.escape(blueprint.app_name) if suffix == ".html" else blueprint.app_name
    return (
        text.replace("__APP_NAME__", name)
        .replace("__APP_SLUG__", blueprint.slug)
        .replace("__ACCENT_HUE__", str(accent_hue(blueprint.slug)))
    )


def accent_hue(slug: str) -> int:
    """Stable colour for an application, so that two products do not look the same."""
    return _ACCENT_HUES[sum(slug.encode()) % len(_ACCENT_HUES)]


def derived_files(blueprint: Blueprint) -> list[GeneratedFile]:
    """Files that follow from the blueprint: HTTP layer, API client, navigation and tests."""
    contents = {
        "docs/contract.json": json.dumps(blueprint.model_dump(mode="json"), indent=2) + "\n",
        "backend/app/models/__init__.py": python_code.models_package(blueprint),
        "backend/app/schemas/__init__.py": '"""Request and response schemas."""\n',
        "backend/app/services/__init__.py": '"""Business logic."""\n',
        "backend/app/routers/__init__.py": python_code.routers_package(blueprint),
        "backend/tests/factories.py": python_tests.factories(blueprint),
        "backend/tests/unit/__init__.py": "",
        "backend/tests/api/__init__.py": "",
        "frontend/src/lib/config.ts": typescript_code.config(blueprint),
        "frontend/src/api/types.ts": typescript_code.types(blueprint),
        "frontend/src/App.tsx": typescript_code.app(blueprint),
        "frontend/src/App.test.tsx": typescript_tests.navigation_tests(blueprint),
        "frontend/src/test/samples.ts": typescript_tests.sample_records(blueprint),
    }
    for entity in blueprint.entities:
        resource = entity.resource
        contents[f"backend/app/routers/{resource}.py"] = python_code.router(entity)
        contents[f"backend/tests/unit/test_{resource}_schemas.py"] = python_tests.schema_tests(
            entity
        )
        contents[f"backend/tests/api/test_{resource}.py"] = python_tests.api_tests(
            blueprint, entity
        )
        contents[f"frontend/src/api/{resource}.ts"] = typescript_code.resource_client(
            blueprint, entity
        )
    for page in blueprint.pages:
        contents[f"frontend/src/pages/{page.component}.test.tsx"] = typescript_tests.page_tests(
            blueprint, page
        )
    if blueprint.reports:
        contents |= {
            "backend/app/schemas/reports.py": python_code.report_schemas(blueprint),
            "backend/app/services/reports/__init__.py": '"""Report calculations."""\n',
            "backend/app/routers/reports.py": python_code.reports_router(blueprint),
            "backend/tests/api/test_reports.py": python_tests.report_tests(blueprint),
            "frontend/src/api/reports.ts": typescript_code.reports_client(blueprint),
        }
    return [
        GeneratedFile(path, content, Origin.DERIVED) for path, content in sorted(contents.items())
    ]
