"""The user guide only talks about what is really on the screen."""

import json
from pathlib import Path
from typing import Any

from ai_factory.agents.documentation_engineer import write_guide
from ai_factory.documents.manual import derived_guide
from ai_factory.persistence.database import Database
from tests.support import library
from tests.support.bench import make_bench
from tests.support.fakes import ScriptedProvider
from tests.support.requirements import REQUIREMENTS

BLUEPRINT = library.load_blueprint()


def draft(*extra: dict[str, Any], **changes: Any) -> str:
    tasks = [
        {"title": task.title, "page": task.page, "steps": task.steps}
        for task in derived_guide(BLUEPRINT).tasks
    ]
    guide = {"introduction": "Keep your books in order.", "good_to_know": []}
    return json.dumps({**guide, "tasks": [*tasks, *extra], **changes})


def test_an_explanation_about_something_that_does_not_exist_is_left_out(
    database: Database, tmp_path: Path
) -> None:
    page = f"**{BLUEPRINT.pages[0].title}** page"
    good = {"title": "Find a book", "page": page, "steps": ["Open **Books**."]}
    invented = {**good, "title": "Export your books", "steps": ["Press **Export**."]}
    nowhere = {**good, "title": "Change the colours", "page": "Preferences"}
    notes = ["**Export** is slow.", "A book with loans stays."]
    provider = ScriptedProvider([draft(good, invented, nowhere, good_to_know=notes)])
    guide = write_guide(make_bench(database, provider, tmp_path), BLUEPRINT, REQUIREMENTS)
    assert guide is not None
    assert len(provider.requests) == 1
    assert (guide.tasks[-1].title, guide.tasks[-1].page) == (
        "Find a book",
        BLUEPRINT.pages[0].title,
    )
    assert guide.good_to_know == ["A book with loans stays."]


def test_every_page_needs_an_explanation(database: Database, tmp_path: Path) -> None:
    page = BLUEPRINT.pages[0].title
    only = [{"title": "Look around", "page": page, "steps": ["Press **Export**."]}] * 3
    provider = ScriptedProvider([draft(tasks=only), draft()])
    guide = write_guide(make_bench(database, provider, tmp_path), BLUEPRINT, REQUIREMENTS)
    asked_again = provider.requests[1].messages[-1].content
    assert "**Export** is not a page, button or field" in asked_again
    assert f"No task explains the page '{page}'" in asked_again
    assert guide is not None
    assert {task.page for task in guide.tasks} == {page.title for page in BLUEPRINT.pages}
