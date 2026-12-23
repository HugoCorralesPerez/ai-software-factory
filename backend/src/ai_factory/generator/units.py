"""The files agents write, and the ones the platform derives.

A *unit* is one file with one purpose. Keeping units small is what makes generation work with
modest local models: each call has a narrow goal, a precise contract and its own checks.
"""

from dataclasses import dataclass
from enum import StrEnum

from ai_factory.domain.blueprint import Blueprint, Entity, Page, Report


class UnitKind(StrEnum):
    MODEL = "model"
    SCHEMAS = "schemas"
    SERVICE = "service"
    REPORT = "report"
    FORM = "form"
    PAGE = "page"

    @property
    def is_backend(self) -> bool:
        return self in {UnitKind.MODEL, UnitKind.SCHEMAS, UnitKind.SERVICE, UnitKind.REPORT}


@dataclass(frozen=True)
class FileUnit:
    kind: UnitKind
    source: str
    """Resource, report or page the file is about."""
    path: str

    @property
    def language(self) -> str:
        return "python" if self.kind.is_backend else "tsx"


def model_unit(entity: Entity) -> FileUnit:
    return FileUnit(UnitKind.MODEL, entity.resource, f"backend/app/models/{entity.resource}.py")


def schemas_unit(entity: Entity) -> FileUnit:
    return FileUnit(UnitKind.SCHEMAS, entity.resource, f"backend/app/schemas/{entity.resource}.py")


def service_unit(entity: Entity) -> FileUnit:
    return FileUnit(UnitKind.SERVICE, entity.resource, f"backend/app/services/{entity.resource}.py")


def report_unit(report: Report) -> FileUnit:
    return FileUnit(UnitKind.REPORT, report.name, f"backend/app/services/reports/{report.name}.py")


def form_unit(entity: Entity) -> FileUnit:
    path = f"frontend/src/components/{entity.resource}/{entity.name}Form.tsx"
    return FileUnit(UnitKind.FORM, entity.resource, path)


def page_unit(page: Page) -> FileUnit:
    return FileUnit(UnitKind.PAGE, page.name, f"frontend/src/pages/{page.component}.tsx")


def backend_units(entity: Entity) -> list[FileUnit]:
    return [model_unit(entity), schemas_unit(entity), service_unit(entity)]


def page_units(blueprint: Blueprint, page: Page) -> list[FileUnit]:
    """Files needed for one page: its form, when it manages a resource, and the page itself."""
    entity = blueprint.entity(page.managed_resource) if page.managed_resource else None
    return [*([form_unit(entity)] if entity else []), page_unit(page)]


def all_units(blueprint: Blueprint) -> list[FileUnit]:
    """Every agent-written file, in an order that respects dependencies."""
    units: list[FileUnit] = []
    for entity in blueprint.creation_order:
        units.extend(backend_units(entity))
    units.extend(report_unit(report) for report in blueprint.reports)
    for page in blueprint.pages:
        units.extend(page_units(blueprint, page))
    return units


def unit_for(blueprint: Blueprint, path: str) -> FileUnit | None:
    return next((unit for unit in all_units(blueprint) if unit.path == path), None)
