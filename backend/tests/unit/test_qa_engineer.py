"""The QA Engineer writes proofs that hold, and doubts its own sums before blaming the code."""

import json
from pathlib import Path

import pytest

from ai_factory.agents import qa_engineer
from ai_factory.domain.requirements import AcceptanceCriterion
from ai_factory.persistence.database import Database
from ai_factory.quality.acceptance import (
    AcceptancePlan,
    Verdict,
    interface_tests,
    verify_criteria,
)
from ai_factory.quality.failures import Failure
from ai_factory.quality.rehearsal import (
    RESTART,
    missing_figures,
    needs_scenario,
    review_acceptance,
)
from ai_factory.quality.results import Case, CaseStatus, Report, SuiteName, SuiteResult
from ai_factory.quality.scenario_code import compile_acceptance, locate_check, scenario_tests
from ai_factory.quality.scenarios import (
    AcceptanceDraft,
    InterfaceEvidenceDraft,
    ManualCheckDraft,
)
from tests.support import library
from tests.support.bench import make_bench
from tests.support.fakes import ScriptedProvider
from tests.support.requirements import REQUIREMENTS

BLUEPRINT = library.load_blueprint()
EXAMPLE = AcceptanceDraft.model_validate(qa_engineer.EXAMPLE)
SPENDING = REQUIREMENTS.functional[1]


def spending_draft(total: float = 12.5) -> str:
    text = json.dumps(qa_engineer.EXAMPLE).replace("AC-9.1", "AC-2.1")
    draft = json.loads(text.replace('"equals": 12.5', f'"equals": {total}'))
    draft["interface"] = []
    return json.dumps(draft)


def test_the_example_shown_to_the_model_follows_its_own_rules() -> None:
    tests = list(interface_tests(BLUEPRINT))
    assert review_acceptance(BLUEPRINT, EXAMPLE, ["AC-9.1", "AC-9.2"], tests) == []


def test_scenarios_come_back_reviewed(database: Database, tmp_path: Path) -> None:
    wrong = spending_draft().replace("create_book", "add_book")
    provider = ScriptedProvider([wrong, spending_draft()])
    bench = make_bench(database, provider, tmp_path)
    draft = qa_engineer.write_scenarios(bench, BLUEPRINT, REQUIREMENTS, SPENDING)
    assert [s.criterion for s in draft.scenarios] == ["AC-2.1"]
    assert "there is no such operation" in provider.requests[1].messages[-1].content
    prompt = provider.requests[0].messages[0].content
    assert "AC-2.1" in prompt
    assert "AC-1.1" not in prompt


def test_a_criterion_without_a_valid_test_is_declared_unproved(
    database: Database, tmp_path: Path
) -> None:
    provider = ScriptedProvider(lambda _: spending_draft().replace("total_spent", "grand_total"))
    bench = make_bench(database, provider, tmp_path)
    draft = qa_engineer.write_scenarios(bench, BLUEPRINT, REQUIREMENTS, SPENDING)
    assert draft.scenarios == []
    assert [m.criterion for m in draft.manual] == ["AC-2.1"]


def test_only_what_is_left_has_to_be_answered_again(database: Database, tmp_path: Path) -> None:
    requirements = REQUIREMENTS.model_copy(deep=True)
    first = requirements.criteria_for(SPENDING.id)[0]
    second = first.model_copy(update={"id": "AC-2.9", "then": "the page shows a chart"})
    requirements.acceptance_criteria.append(second)
    label = next(iter(interface_tests(BLUEPRINT)))
    rest = {
        "scenarios": [],
        "interface": [{"criterion": "AC-2.9", "tests": [label]}],
        "manual": [],
    }
    provider = ScriptedProvider([spending_draft(), json.dumps(rest)])
    bench = make_bench(database, provider, tmp_path)
    draft = qa_engineer.write_scenarios(bench, BLUEPRINT, requirements, SPENDING)
    [question] = provider.requests[1].messages
    assert "AC-2.9 has no proof yet" in question.content
    assert "AC-2.1" not in question.content
    assert [s.criterion for s in draft.scenarios] == ["AC-2.1"]
    assert [i.criterion for i in draft.interface] == ["AC-2.9"]


def test_an_interface_test_does_not_prove_a_figure(database: Database, tmp_path: Path) -> None:
    requirements = REQUIREMENTS.model_copy(deep=True)
    criterion = requirements.criteria_for(SPENDING.id)[0]
    criterion.then = "the total of March is 12.5"
    label = next(iter(interface_tests(BLUEPRINT)))
    easy = json.dumps(
        {
            "scenarios": [],
            "interface": [{"criterion": criterion.id, "tests": [label]}],
            "manual": [],
        }
    )
    provider = ScriptedProvider([easy, spending_draft()])
    bench = make_bench(database, provider, tmp_path)
    draft = qa_engineer.write_scenarios(bench, BLUEPRINT, requirements, SPENDING)
    assert "Prove it with a scenario" in provider.requests[1].messages[-1].content
    assert [s.criterion for s in draft.scenarios] == [criterion.id]

    stubborn = make_bench(database, ScriptedProvider(lambda _: easy), tmp_path)
    draft = qa_engineer.write_scenarios(stubborn, BLUEPRINT, requirements, SPENDING)
    assert draft.interface == []
    assert [m.criterion for m in draft.manual] == [criterion.id]


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        ("the page shows a balance of 700", True),
        ("the system shows an error and keeps the form open", True),
        ("the transaction is saved with that category", True),
        ("the list shows no transactions", True),
        ("the form shows a list of categories to choose from", False),
        ("the page asks for a confirmation", False),
        ("the transactions and budgets are still there", False),
    ],
)
def test_what_the_interface_cannot_prove(outcome: str, expected: bool) -> None:
    criterion = REQUIREMENTS.acceptance_criteria[0].model_copy(update={"then": outcome})
    assert needs_scenario(criterion) is expected


@pytest.mark.parametrize(
    ("outcome", "missing"),
    [
        ("the page shows 12.5 spent", []),
        ("the page shows 1,200 spent", ["1200"]),
        ("the list shows no books", ["0"]),
        ("the book is no longer in the list", []),
        ("the book is saved with the date 2026-03-10", []),
    ],
)
def test_a_scenario_checks_the_figures_of_its_criterion(outcome: str, missing: list[str]) -> None:
    criterion = REQUIREMENTS.acceptance_criteria[0].model_copy(update={"then": outcome})
    issues = missing_figures(criterion, EXAMPLE.scenarios[0])
    assert [issue.split(" expects ")[1].split(",")[0] for issue in issues] == missing


def test_an_excuse_is_doubted_once(database: Database, tmp_path: Path) -> None:
    requirements = REQUIREMENTS.model_copy(deep=True)
    criterion = requirements.criteria_for(SPENDING.id)[0]
    criterion.then = "the total of March is 12.5"
    excuse = {"criterion": criterion.id, "reason": "It is only on the screen"}
    said = json.dumps({"scenarios": [], "interface": [], "manual": [excuse]})
    provider = ScriptedProvider(lambda _: said)
    bench = make_bench(database, provider, tmp_path)
    draft = qa_engineer.write_scenarios(bench, BLUEPRINT, requirements, SPENDING)
    assert len(provider.requests) == 2
    assert [m.reason for m in draft.manual] == ["It is only on the screen"]


def test_good_proofs_are_not_asked_for_again(database: Database, tmp_path: Path) -> None:
    known = AcceptanceDraft.model_validate_json(spending_draft())
    provider = ScriptedProvider([])
    bench = make_bench(database, provider, tmp_path)
    draft = qa_engineer.write_scenarios(bench, BLUEPRINT, REQUIREMENTS, SPENDING, known=known)
    assert draft == known
    assert provider.requests == []


def test_the_whole_application_proves_that_data_survives() -> None:
    labels = interface_tests(BLUEPRINT)
    assert labels[RESTART] == ("::Data survives a restart",)
    phone = [name for name in labels if name.endswith("fits the screen of a phone")]
    assert len(phone) == len(BLUEPRINT.pages)


def test_the_second_calculation_is_blind(database: Database, tmp_path: Path) -> None:
    provider = ScriptedProvider(['{"calculation": "One book: 12.5", "value": 12.5}'])
    bench = make_bench(database, provider, tmp_path)
    scenario = AcceptanceDraft.model_validate_json(spending_draft(total=99.25)).scenarios[0]
    value = qa_engineer.recalculate(bench, BLUEPRINT, scenario, 2, "total_spent")
    prompt = provider.requests[0].messages[0].content
    assert value == 12.5
    assert "`total_spent` in the answer to request 3" in prompt
    assert "price=12.5" in prompt
    assert "99.25" not in prompt


def test_a_diagnosis_can_only_point_at_a_suspect(database: Database, tmp_path: Path) -> None:
    def answer(file: str) -> str:
        return json.dumps(
            {"file": file, "cause": "It sorts by id", "change": "Sort the authors by name"}
        )

    service, schemas = "backend/app/services/authors.py", "backend/app/schemas/authors.py"
    provider = ScriptedProvider([answer("backend/tests/api/test_authors.py"), answer(service)])
    library.write_project(tmp_path / "project")
    bench = make_bench(database, provider, tmp_path / "project")
    case = Case(SuiteName.BACKEND, "test_order", CaseStatus.FAILED, message="wrong order")
    draft = qa_engineer.diagnose(bench, [Failure(case, (service, schemas))], [service, schemas])
    assert draft.file == service
    assert "'file' must be one of" in provider.requests[1].messages[-1].content


@pytest.mark.parametrize(
    ("fragment", "expected"),
    [
        ("create_book", None),
        ("response.status_code == 200", (2, None)),
        ('"total_spent") ==', (2, 0)),
        ("author=Ursula", (2, 1)),
    ],
)
def test_a_failing_line_leads_back_to_its_check(
    fragment: str, expected: tuple[int, int | None] | None
) -> None:
    criterion = AcceptanceCriterion(
        id="AC-9.1", requirement_id="FR-2", given="Given data", when="it asks", then="it answers"
    )
    source = compile_acceptance(BLUEPRINT, SPENDING, [criterion], EXAMPLE.scenarios)
    lines = [n for n, line in enumerate(source.splitlines(), 1) if fragment in line]
    name = scenario_tests(EXAMPLE.scenarios)[0]
    assert (locate_check(source, name, lines[-1]) if lines else None) == expected


def test_criteria_are_judged_only_by_tests_that_ran() -> None:
    labels = interface_tests(BLUEPRINT)
    label = next(name for name in labels if "asks before deleting a book" in name)
    plan = AcceptancePlan(
        drafts={
            "FR-1": AcceptanceDraft(
                scenarios=[],
                interface=[InterfaceEvidenceDraft(criterion="AC-1.1", tests=[label])],
                manual=[ManualCheckDraft(criterion="AC-1.2", reason="Only a person can judge it")],
            ),
            "FR-2": AcceptanceDraft.model_validate_json(spending_draft()),
        }
    )
    component, journey = (test.split("::") for test in labels[label])
    passed = Case(SuiteName.FRONTEND, component[1], CaseStatus.PASSED, file=component[0])
    report = Report((SuiteResult.from_cases(SuiteName.FRONTEND, [passed], duration_ms=1),))
    evidence = plan.evidence(BLUEPRINT)
    results = verify_criteria(REQUIREMENTS, plan, report.with_criteria(evidence))
    assert [(r.criterion, r.verdict) for r in results] == [
        ("AC-1.1", Verdict.VERIFIED),
        ("AC-1.2", Verdict.UNVERIFIED),
        ("AC-2.1", Verdict.UNVERIFIED),
    ]
    assert [r.reason for r in results[1:]] == ["Only a person can judge it", "No test proves it"]

    # What happens in the browser with the real server has the last word.
    failed = Case(
        SuiteName.E2E, journey[1], CaseStatus.FAILED, file=journey[0], message="It is there"
    )
    report = report.updated([SuiteResult.from_cases(SuiteName.E2E, [failed], duration_ms=1)])
    result = verify_criteria(REQUIREMENTS, plan, report.with_criteria(evidence))[0]
    assert (result.verdict, result.reason) == (Verdict.FAILED, "It is there")
