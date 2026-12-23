"""Everything known about the application a run is building."""

from dataclasses import dataclass, field

from ai_factory.agents.developers import Order
from ai_factory.domain.blueprint import Blueprint
from ai_factory.domain.plan import Plan
from ai_factory.domain.requirements import RequirementsSpec
from ai_factory.generator.units import FileUnit, unit_for
from ai_factory.quality.acceptance import AcceptancePlan


@dataclass
class Project:
    requirements: RequirementsSpec
    blueprint: Blueprint
    plan: Plan
    task_ids: dict[str, str]
    """Database id of each planned task, by key."""
    acceptance: AcceptancePlan = field(default_factory=AcceptancePlan)

    def task_id(self, key: str) -> str | None:
        return self.task_ids.get(key)

    def owner_id(self, path: str) -> str | None:
        """Id of the task responsible for a file."""
        owner = self.plan.owner_of(path)
        return self.task_id(owner.key) if owner else None

    def order(self, unit: FileUnit) -> Order:
        owner = self.plan.owner_of(unit.path)
        return Order(
            blueprint=self.blueprint,
            requirements=self.requirements,
            unit=unit,
            notes=owner.notes if owner else "",
            criteria=tuple(owner.criteria) if owner else (),
            task_id=self.task_id(owner.key) if owner else None,
        )

    def unit(self, path: str) -> FileUnit:
        unit = unit_for(self.blueprint, path)
        if unit is None:
            raise ValueError(f"No agent writes {path}")
        return unit
