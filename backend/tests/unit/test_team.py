"""Analyst, architect and planner: what they accept from a model and what they do with it."""

import json
import re
from pathlib import Path

import pytest

from ai_factory.agents import architect, planner, product_analyst
from ai_factory.agents.workbench import ProjectBrief
from ai_factory.domain.errors import AgentOutputError
from ai_factory.domain.requirements import Priority, RequirementsSpec
from ai_factory.domain.technologies import other_technologies
from ai_factory.generator import conventions
from ai_factory.generator.scaffold import TEMPLATE_DIR
from ai_factory.generator.units import all_units
from ai_factory.persistence.database import Database
from tests.support import library
from tests.support.bench import make_bench
from tests.support.fakes import ScriptedProvider
from tests.support.requirements import PRODUCT, QUALITY, REQUIREMENTS, SPECIFICATION

BLUEPRINT = library.load_blueprint()
BRIEF = ProjectBrief(name="Library", specification=SPECIFICATION)


def test_the_analyst_must_cover_every_item_of_the_specification(
    database: Database, tmp_path: Path
) -> None:
    incomplete = PRODUCT.model_copy(
        update={"functional": [PRODUCT.functional[0], PRODUCT.functional[0]]}
    )
    provider = ScriptedProvider(
        [incomplete.model_dump_json(), PRODUCT.model_dump_json(), QUALITY.model_dump_json()]
    )
    spec = product_analyst.analyse(make_bench(database, provider, tmp_path), BRIEF)
    complaint = provider.requests[1].messages[-1].content
    assert "'See how much was spent on books each month' and no requirement covers it" in complaint
    assert "Write at least 2 different things" in complaint
    assert [c.id for c in spec.acceptance_criteria] == ["AC-1.1", "AC-1.2", "AC-2.1"]
    assert spec.acceptance_criteria[0].sentence == (
        "Given an author called Ursula, when the librarian registers a book of 12.50, "
        "then the book appears in the list."
    )


def test_the_specification_is_quoted_and_never_rewritten(
    database: Database, tmp_path: Path
) -> None:
    provider = ScriptedProvider([PRODUCT.model_dump_json(), QUALITY.model_dump_json()])
    product_analyst.analyse(make_bench(database, provider, tmp_path), BRIEF, feedback="Add loans")
    prompt = provider.requests[0].messages[0].content
    assert f"<specification>\n{SPECIFICATION.strip()}\n</specification>" in prompt
    assert "<customer_comment>\nAdd loans\n</customer_comment>" in prompt


def test_what_is_repeated_or_about_the_code_is_left_out(database: Database, tmp_path: Path) -> None:
    about_tests = PRODUCT.functional[1].model_copy(update={"title": "Include automated tests"})
    first = PRODUCT.functional[0]
    again = first.model_copy(update={"title": first.title.upper()})
    # Seen in a real run: "Filter by month" and "View transactions by month", checked alike.
    alike = first.model_copy(update={"title": "Keep the shelves in order"})
    confused = PRODUCT.model_copy(
        update={"functional": [*PRODUCT.functional, about_tests, again, alike]}
    )
    in_the_browser = QUALITY.ambiguities[0].model_copy(
        update={"assumption": "Data is stored in the local storage of the browser."}
    )
    filled = in_the_browser.model_copy(
        update={"assumption": "People add categories, starting from a small default set."}
    )
    wrong = QUALITY.model_copy(update={"ambiguities": [in_the_browser, filled]})
    provider = ScriptedProvider([d.model_dump_json() for d in (confused, wrong, QUALITY)])
    brief = ProjectBrief(name="Library", specification=f"{SPECIFICATION}* Automated tests.\n")
    spec = product_analyst.analyse(make_bench(database, provider, tmp_path), brief)
    complaints = provider.requests[2].messages[-1].content
    assert "never in the browser" in complaints
    assert "the application starts empty" in complaints
    assert [item.title for item in spec.functional] == [i.title for i in PRODUCT.functional]


def test_what_is_said_twice_is_written_once(database: Database, tmp_path: Path) -> None:
    case = QUALITY.edge_cases[0]
    shouted = case.model_copy(update={"situation": f"{case.situation.upper()}!"})
    insistent = QUALITY.model_copy(update={"edge_cases": [*QUALITY.edge_cases, shouted, case]})
    provider = ScriptedProvider([PRODUCT.model_dump_json(), insistent.model_dump_json()])
    spec = product_analyst.analyse(make_bench(database, provider, tmp_path), BRIEF)
    assert [c.situation for c in spec.edge_cases] == [c.situation for c in QUALITY.edge_cases]


def test_the_requirements_say_that_another_stack_was_replaced(
    database: Database, tmp_path: Path
) -> None:
    provider = ScriptedProvider([PRODUCT.model_dump_json(), QUALITY.model_dump_json()])
    brief = ProjectBrief(name="Library", specification=f"{SPECIFICATION}Use Vue.js and MongoDB.")
    spec = product_analyst.analyse(make_bench(database, provider, tmp_path), brief)
    assert "names Vue.js, MongoDB" in spec.ambiguities[0].question
    assert "React, TypeScript, FastAPI, SQLite" in spec.ambiguities[0].assumption
    assert len(spec.ambiguities) == len(QUALITY.ambiguities) + 1


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Use React, TypeScript, FastAPI and SQLite.", []),
        ("Built with django and postgresql", ["Django", "PostgreSQL"]),
        ("A Vue app with a Java server", ["Vue", "Java"]),
        ("JavaScript, a point of vue, swift payments and rust on old tools", []),
        ("Next.js, .NET or C#", ["Next.js", "C#", ".NET"]),
    ],
)
def test_other_technologies_are_noticed(text: str, names: list[str]) -> None:
    assert other_technologies(text) == names


def test_the_architect_builds_a_blueprint_in_three_steps(
    database: Database, tmp_path: Path
) -> None:
    provider = ScriptedProvider(
        [architect.example("data"), architect.example("reports"), architect.example("interface")]
    )
    bench = make_bench(database, provider, tmp_path)
    blueprint = architect.design(bench, BRIEF, REQUIREMENTS)
    assert blueprint.entities == BLUEPRINT.entities
    assert blueprint.reports == BLUEPRINT.reports
    assert blueprint.pages == BLUEPRINT.pages
    assert (blueprint.app_name, blueprint.slug) == ("Library Desk", "library-desk")


def test_the_design_cannot_move_the_data_to_the_browser(database: Database, tmp_path: Path) -> None:
    confused = json.loads(architect.example("interface"))
    confused["decisions"][0]["decision"] = "A SQLite file in the browser's local storage."
    confused["risks"] = ["Local storage is not encrypted."]
    steps = [architect.example(part) for part in ("data", "reports", "interface")]
    provider = ScriptedProvider([*steps[:2], json.dumps(confused), steps[2]])
    architect.design(make_bench(database, provider, tmp_path), BRIEF, REQUIREMENTS)
    complaint = provider.requests[3].messages[-1].content
    assert "The server keeps it in SQLite" in complaint
    assert "The risk 'Local storage is not encrypted.'" in complaint


def test_an_impossible_design_goes_back_with_the_reason(database: Database, tmp_path: Path) -> None:
    broken = json.loads(architect.example("data"))
    broken["entities"][1]["fields"][-1]["references"] = "Publisher"
    provider = ScriptedProvider(
        [
            json.dumps(broken),
            architect.example("data"),
            architect.example("reports"),
            architect.example("interface"),
        ]
    )
    architect.design(make_bench(database, provider, tmp_path), BRIEF, REQUIREMENTS)
    assert "must be one of the entities: Author, Book" in provider.requests[1].messages[-1].content


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Money: my <b>app</b>", "Money my b app b"),
        ("  ", "Application"),
        ("Fin_Track", "Fin Track"),
    ],
)
def test_application_names_are_safe_everywhere(raw: str, expected: str) -> None:
    assert architect.application_name(raw) == expected


# Planner ------------------------------------------------------------------------------------------


def plan_draft() -> dict[str, object]:
    work = [t for t in planner.outline_plan(BLUEPRINT).tasks if t.kind.is_development]
    return {"tasks": [{"task": t.key, "notes": f"Mind {t.key}."} for t in work]}


def test_every_agent_file_belongs_to_exactly_one_task() -> None:
    plan = planner.outline_plan(BLUEPRINT)
    planned = [path for task in plan.tasks for path in task.files]
    assert sorted(planned) == sorted(unit.path for unit in all_units(BLUEPRINT))
    assert plan.stages()[0] == ["FND-1"]
    assert plan.stages()[-1] == ["REL-1"]
    owner = plan.owner_of("backend/app/services/books.py")
    assert owner is not None
    assert owner.key == "BE-3"
    assert owner.depends_on == ["BE-1", "BE-2"]


def test_the_planner_adds_notes(database: Database, tmp_path: Path) -> None:
    provider = ScriptedProvider([json.dumps(plan_draft())])
    plan = planner.plan(make_bench(database, provider, tmp_path), BLUEPRINT, REQUIREMENTS)
    books = plan.task("BE-3")
    assert books is not None
    assert (books.notes, books.criteria) == ("Mind BE-3.", ["AC-1.1", "AC-1.2"])
    question = provider.requests[0].messages[0].content
    assert "Given a book without a title" in question
    assert "price (decimal" in question


def test_a_task_can_be_named_with_its_title(database: Database, tmp_path: Path) -> None:
    draft = {
        "tasks": [
            {
                "task": f"{task.key} {task.title}. {task.description}",
                "notes": f"{task.key}: Mind it.",
            }
            for task in planner.outline_plan(BLUEPRINT).tasks
            if task.kind.is_development
        ]
    }
    provider = ScriptedProvider([json.dumps(draft)])
    plan = planner.plan(make_bench(database, provider, tmp_path), BLUEPRINT, REQUIREMENTS)
    assert {task.notes for task in plan.tasks if task.kind.is_development} == {"Mind it."}


def test_only_missing_notes_are_worth_another_question(database: Database, tmp_path: Path) -> None:
    extra = plan_draft()
    invented = {"task": "BE-99", "notes": "Add a table of loans."}
    extra["tasks"] = [*extra["tasks"], invented]  # type: ignore[misc]
    incomplete = json.loads(json.dumps(plan_draft()).replace("Mind BE-4.", " "))
    provider = ScriptedProvider([json.dumps(incomplete), json.dumps(extra)])
    plan = planner.plan(make_bench(database, provider, tmp_path), BLUEPRINT, REQUIREMENTS)
    assert "Task BE-4 has no notes" in provider.requests[1].messages[-1].content
    assert plan.task("BE-99") is None
    assert all(task.notes for task in plan.tasks if task.kind.is_development)


def test_the_run_goes_on_without_the_planner_and_says_so(
    database: Database, tmp_path: Path
) -> None:
    bench = make_bench(database, ScriptedProvider(lambda _: "I would rather not"), tmp_path)
    plan = planner.plan(bench, BLUEPRINT, REQUIREMENTS)
    spending = plan.task("BE-4")
    assert spending is not None
    assert (spending.notes, spending.criteria) == ("", ["AC-2.1"])
    messages = [event.message for event in bench.journal.events()]
    assert any("without them" in message for message in messages)


def requirements_about(title: str, then: str, priority: str = "must") -> RequirementsSpec:
    draft = PRODUCT.model_copy(deep=True)
    item = draft.functional[0]
    item.title, item.priority = title, Priority(priority)
    item.acceptance_criteria = item.acceptance_criteria[:1]
    criterion = item.acceptance_criteria[0]
    criterion.given, criterion.when, criterion.then = "some data", "the librarian looks", then
    draft.functional = [item]
    return RequirementsSpec.from_drafts(draft, QUALITY)


@pytest.mark.parametrize(
    ("title", "then", "owners"),
    [
        ("Filter books by author", "only the books of that author appear", ["BE-3", "FE-2"]),
        ("Manage authors", "the author appears in the list", ["BE-2", "FE-3"]),
        ("Monthly acquisitions", "the total spent in the month is 30", ["BE-4", "FE-1"]),
        ("Works on phones", "nothing is cut", ["FE-1"]),
    ],
)
def test_criteria_go_to_the_tasks_they_talk_about(title: str, then: str, owners: list[str]) -> None:
    requirements = requirements_about(title, then)
    plan = planner.trace(planner.outline_plan(BLUEPRINT), BLUEPRINT, requirements)
    assert [task.key for task in plan.tasks if task.criteria] == owners


def test_a_task_is_as_important_as_what_it_serves() -> None:
    requirements = requirements_about("Manage authors", "the author appears", "could")
    plan = planner.trace(planner.outline_plan(BLUEPRINT), BLUEPRINT, requirements)
    priorities = {task.key: task.priority.value for task in plan.tasks}
    assert (priorities["BE-2"], priorities["FE-3"]) == ("could", "could")
    assert priorities["BE-1"] == "must"


def test_other_agents_do_give_up_when_a_model_never_answers_well(
    database: Database, tmp_path: Path
) -> None:
    bench = make_bench(database, ScriptedProvider(lambda _: "{}"), tmp_path)
    with pytest.raises(AgentOutputError):
        product_analyst.analyse(bench, BRIEF)


# What agents are told about the template -----------------------------------------------------------


def test_the_ui_kit_described_to_agents_is_the_one_that_exists() -> None:
    index = (TEMPLATE_DIR / "frontend/src/components/ui/index.ts").read_text()
    exported = {
        name.strip()
        for names in re.findall(r"^export \{([^}]+)\}", index, re.MULTILINE)
        for name in names.split(",")
        if name.strip() and not name.strip().startswith("type ")
    }
    text = f"{conventions.FORM_KIT}\n{conventions.PAGE_KIT}"
    assert {name for name in exported if not re.search(rf"\b{name}\b", text)} == set()
    described = re.findall(r"^- ([A-Z]\w+(?:, [A-Z]\w+)*)", text, re.MULTILINE)
    assert {name for item in described for name in item.split(", ")} <= exported


@pytest.mark.parametrize(
    ("text", "module"),
    [
        (conventions.FORMAT_HELPERS, "frontend/src/lib/format.ts"),
        (conventions.FORM_HELPERS, "frontend/src/lib/form.ts"),
        (conventions.BACKEND_CORE, "backend/app/core/types.py"),
        (conventions.BACKEND_CORE, "backend/app/core/errors.py"),
    ],
)
def test_the_helpers_described_to_agents_exist(text: str, module: str) -> None:
    source = (TEMPLATE_DIR / module).read_text()
    offered = re.findall(
        r"^(?:export function|def|class) ([A-Za-z]\w*)|^export const (\w+)|^([A-Z]\w+) =",
        source,
        re.MULTILINE,
    )
    names = {name for match in offered for name in match if name}
    ignored = {"AppError", "register_error_handlers"}
    missing = {name for name in names - ignored if not re.search(rf"\b{name}\b", text)}
    assert missing == set()
