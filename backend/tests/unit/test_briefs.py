"""The order for each file says all that its author cannot guess, and nothing else."""

from pathlib import Path

import pytest

from ai_factory.agents.briefs import unit_brief
from ai_factory.domain.blueprint import Blueprint
from ai_factory.generator.units import FileUnit, UnitKind, all_units
from tests.support import library
from tests.support.requirements import REQUIREMENTS

BLUEPRINT = library.load_blueprint()
UNITS = all_units(BLUEPRINT)


def brief_of(blueprint: Blueprint, unit: FileUnit, root: Path) -> str:
    return unit_brief(blueprint, REQUIREMENTS, library.write_project(root), unit)


def page_brief(blueprint: Blueprint, name: str, root: Path) -> str:
    pages = [u for u in all_units(blueprint) if u.kind is UnitKind.PAGE and u.source == name]
    return brief_of(blueprint, pages[0], root)


@pytest.mark.parametrize("unit", UNITS, ids=lambda unit: unit.path)
def test_every_brief_fits_in_a_small_context(unit: FileUnit, tmp_path: Path) -> None:
    brief = brief_of(BLUEPRINT, unit, tmp_path)
    assert 200 < len(brief) < 9_000


def test_a_service_only_hears_about_its_own_special_cases(tmp_path: Path) -> None:
    services = {u.source: u for u in UNITS if u.kind is UnitKind.SERVICE}
    books = brief_of(BLUEPRINT, services["books"], tmp_path / "books")
    authors = brief_of(BLUEPRINT, services["authors"], tmp_path / "authors")
    assert "- a repeated book: it is rejected" in books
    assert "a month without purchases" not in books
    assert "Special cases" not in authors


def test_a_parameter_without_filter_has_its_own_control(tmp_path: Path) -> None:
    brief = page_brief(BLUEPRINT, "Overview", tmp_path)
    assert 'TextField type="month" with label "Month"' in brief
    assert "starts as currentMonth()" in brief


def test_a_parameter_that_is_also_a_filter_is_not_asked_twice(tmp_path: Path) -> None:
    data = BLUEPRINT.model_dump(exclude_computed_fields=True)
    book = next(entity for entity in data["entities"] if entity["name"] == "Book")
    month = {"name": "month", "type": "month", "description": "Month of the purchase"}
    book["fields"].append({**book["fields"][0], **month, "unique": False})
    book["filters"].append({"field": "month", "match": "equals"})
    books = next(page for page in data["pages"] if page["name"] == "Books")
    stat = {"kind": "stat", "title": "Spent", "description": "Total of the month"}
    books["widgets"].append({**stat, "source": "monthly_acquisitions"})
    brief = page_brief(Blueprint.model_validate(data), "Books", tmp_path)
    assert "month: it is filters.month, so it has no control of its own" in brief
    assert "in the actions of PageHeader. It starts" not in brief


def test_a_chart_says_where_its_points_are(tmp_path: Path) -> None:
    data = BLUEPRINT.model_dump(exclude_computed_fields=True)
    overview = next(page for page in data["pages"] if page["name"] == "Overview")
    chart = {"kind": "bar_chart", "title": "Books and value", "description": "Both figures."}
    overview["widgets"].append({**chart, "source": "collection_value"})
    brief = page_brief(Blueprint.model_validate(data), "Overview", tmp_path)
    assert "in the selected month. One for each item of data.by_author" in brief
    assert "Both figures. The answer has no list" in brief
    assert '{ label: "Total value", value: data.total_value }' in brief
