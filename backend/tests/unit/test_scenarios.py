"""Scenarios are refused when they contradict the contract, and become readable tests otherwise."""

import ast
from typing import Any

import pytest

from ai_factory.domain.requirements import AcceptanceCriterion, FunctionalRequirement, Priority
from ai_factory.quality.rehearsal import review_acceptance, review_scenario
from ai_factory.quality.scenario_code import compile_acceptance
from ai_factory.quality.scenarios import (
    AcceptanceDraft,
    CheckDraft,
    InterfaceEvidenceDraft,
    ManualCheckDraft,
    ScenarioDraft,
    StepDraft,
    ValueDraft,
    describe_operations,
)
from tests.support import library

BLUEPRINT = library.load_blueprint()
AUTHOR: dict[str, Any] = {"name": "Ursula", "country": "US"}
BOOK: dict[str, Any] = {
    "title": "The Dispossessed", "status": "available", "price": 12.5,
    "acquired_on": "2026-03-10", "notes": None, "author_id": "$ursula",
}  # fmt: skip


def step(
    operation: str,
    values: dict[str, Any] | None = None,
    *,
    status: int = 200,
    record: str | None = None,
    save_as: str | None = None,
    checks: dict[str, Any] | None = None,
) -> StepDraft:
    return StepDraft(
        operation=operation,
        record=record,
        values=[ValueDraft(name=k, value=v) for k, v in (values or {}).items()],
        expect_status=status,
        save_as=save_as,
        checks=[CheckDraft(path=k, equals=v) for k, v in (checks or {}).items()],
    )


def scenario(*steps: StepDraft, criterion: str = "AC-1.1") -> ScenarioDraft:
    return ScenarioDraft(criterion=criterion, title="Spending of a month", steps=list(steps))


ADD_AUTHOR = step("create_author", AUTHOR, status=201, save_as="$ursula")
ADD_BOOK = step("create_book", BOOK, status=201, save_as="$book")
REPORT = step(
    "get_monthly_acquisitions",
    {"month": "2026-03"},
    checks={
        "total_spent": 12.5,
        "by_author[author=Ursula].total_spent": 12.5,
        "by_author.length": 1,
    },
)


def test_a_coherent_scenario_is_accepted() -> None:
    assert review_scenario(BLUEPRINT, scenario(ADD_AUTHOR, ADD_BOOK, REPORT)) == []


OTHER_BOOK = step(
    "create_book", BOOK | {"title": "Lavinia", "price": 20, "acquired_on": "2026-04-01"}, status=201
)
CREATE_TWO = [ADD_AUTHOR, ADD_BOOK, OTHER_BOOK]


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        ([step("add_author", AUTHOR, status=201)], "no such operation. Use: create_author"),
        (
            [step("create_author", {"country": "US"}, status=201)],
            "answers 422, not 201, because 'name' is required",
        ),
        ([step("create_author", {**AUTHOR, "age": 3}, status=201)], "'age' is not a field"),
        (
            [step("create_author", AUTHOR, status=422)],
            "answers 201, not 422, because the data is valid",
        ),
        (
            [ADD_AUTHOR, step("create_author", AUTHOR, status=201)],
            "answers 409, not 201, because an author with the same name",
        ),
        ([ADD_BOOK], "$ursula has not been saved"),
        (
            [ADD_AUTHOR, step("create_book", {**BOOK, "status": "sold"}, status=201)],
            "must be one of",
        ),
        (
            [ADD_AUTHOR, step("create_book", {**BOOK, "price": -1}, status=201)],
            "must be at least 0",
        ),
        (
            [ADD_AUTHOR, step("create_book", {**BOOK, "price": 1.234}, status=201)],
            "more than two decimals",
        ),
        (
            [ADD_AUTHOR, step("create_book", {**BOOK, "acquired_on": "2026-02-30"}, status=201)],
            "must be a date that exists",
        ),
        (
            [ADD_AUTHOR, step("get_book", record="$ursula", checks={"title": "x"})],
            "$ursula is a record of Author, not of Book",
        ),
        ([step("get_book", checks={"title": "x"})], "'record' must say"),
        (
            [ADD_AUTHOR, ADD_BOOK, step("delete_author", record="$ursula", status=204)],
            "answers 409, not 204, because there are books",
        ),
        ([step("list_books", {"year": 2026}, checks={"length": 0})], "'year' is not a parameter"),
        ([*CREATE_TWO, step("list_books", checks={"length": 1})], "the contract gives 2, not 1"),
        (
            [*CREATE_TWO, step("list_books", checks={"[0].title": "The Dispossessed"})],
            "the contract gives 'Lavinia'",
        ),
        (
            [
                *CREATE_TWO,
                step("list_books", {"acquired_on_to": "2026-03-31"}, checks={"[0].price": 20}),
            ],
            "gives 12.5, not 20",
        ),
        (
            [*CREATE_TWO, step("list_books", checks={"title": "Lavinia"})],
            "write [0].name or [field=value].name",
        ),
        ([step("get_monthly_acquisitions", checks={"total_spent": 0})], "'month' is required"),
        (
            [step("get_monthly_acquisitions", {"month": "March"}, checks={"total_spent": 0})],
            "must be a month",
        ),
        ([step("get_collection_value", checks={"total": 1})], "the report has no 'total'"),
        (
            [step("get_monthly_acquisitions", {"month": "2026-03"}, checks={"by_author": 1})],
            "it is a list",
        ),
        (
            [
                step(
                    "get_monthly_acquisitions",
                    {"month": "2026-03"},
                    checks={"by_author[name=x].total_spent": 1},
                )
            ],
            "its items have no 'name'",
        ),
        ([ADD_AUTHOR], "it proves nothing"),
    ],
)
def test_contradictions_with_the_contract_are_refused(
    steps: list[StepDraft], expected: str
) -> None:
    assert expected in "\n".join(review_scenario(BLUEPRINT, scenario(*steps)))


@pytest.mark.parametrize(
    "steps",
    [
        [step("create_author", {"name": " "}, status=422)],
        [step("create_book", {**BOOK, "author_id": 5}, status=422)],
        [ADD_AUTHOR, step("create_author", AUTHOR, status=409)],
        [ADD_AUTHOR, ADD_BOOK, step("create_book", {**BOOK, "price": 3}, status=409)],
        [ADD_AUTHOR, ADD_BOOK, step("delete_author", record="$ursula", status=409)],
        [
            ADD_AUTHOR,
            step("delete_author", record="$ursula", status=204),
            step("get_author", record="$ursula", status=404),
        ],
        [
            ADD_AUTHOR,
            step(
                "update_author",
                {"name": " Ursula K. "},
                record="$ursula",
                checks={"name": "Ursula K.", "country": None},
            ),
        ],
        [
            *CREATE_TWO,
            step(
                "list_books",
                {"title_contains": "LAV"},
                checks={"length": 1, "[0].author_id": "$ursula"},
            ),
        ],
        [*CREATE_TWO, step("list_books", {"status": "lost"}, checks={"length": 0})],
        [step("list_books", {"status": "sold"}, status=422)],
        [step("get_book", record="999999", status=404)],
        [step("get_monthly_acquisitions", {"month": "2026-13"}, status=422)],
    ],
)
def test_what_the_contract_says_is_accepted(steps: list[StepDraft]) -> None:
    assert review_scenario(BLUEPRINT, scenario(*steps)) == []


def test_one_mistake_is_reported_once() -> None:
    faulty = step("create_author", {"name": ""}, status=201, save_as="$ursula")
    issues = review_scenario(BLUEPRINT, scenario(faulty, ADD_BOOK, REPORT))
    assert len(issues) == 1


def test_every_criterion_needs_one_kind_of_proof() -> None:
    draft = AcceptanceDraft(
        scenarios=[scenario(ADD_AUTHOR, ADD_BOOK, REPORT)],
        interface=[InterfaceEvidenceDraft(criterion="AC-1.2", tests=["shows a chart", "invented"])],
        manual=[
            ManualCheckDraft(criterion="AC-1.1", reason="Needs a person"),
            ManualCheckDraft(criterion="AC-9.9", reason="Does not exist"),
        ],
    )
    issues = "\n".join(
        review_acceptance(BLUEPRINT, draft, ["AC-1.1", "AC-1.2", "AC-1.3"], ["shows a chart"])
    )
    assert "AC-1.3 has no proof yet" in issues
    assert "AC-9.9 is not one of the criteria" in issues
    assert "no interface test called 'invented'" in issues
    assert [item.criterion for item in draft.manual] == ["AC-9.9"]


def test_a_rejection_has_no_values_to_check() -> None:
    """Seen in a real run: a right scenario sent back because it also checked the refused value."""
    check = CheckDraft(path="name", equals="")
    refused = {"operation": "create_author", "record": None, "save_as": None, "checks": [check]}
    assert StepDraft(values=[], expect_status=422, **refused).checks == []
    assert StepDraft(values=[], expect_status=201, **refused).checks == [check]


def compiled(*scenarios: ScenarioDraft) -> str:
    requirement = FunctionalRequirement(
        id="FR-1", title='Monthly "spending"', description="", priority=Priority.MUST
    )
    criterion = AcceptanceCriterion(
        id="AC-1.1",
        requirement_id="FR-1",
        given='a book called "x"',
        when="the month ends",
        then="it counts",
    )
    return compile_acceptance(BLUEPRINT, requirement, [criterion], list(scenarios))


def test_scenarios_become_readable_tests() -> None:
    update = step("update_book", {**BOOK, "price": 20}, record="$book", checks={"price": 20})
    lookup = step(
        "list_books", {"author_id": "$ursula"}, checks={"[id=$book].notes": None, "length": 1}
    )
    missing = step("delete_book", record="999999", status=404)
    code = compiled(
        scenario(ADD_AUTHOR, ADD_BOOK, update, lookup, missing),
        scenario(ADD_AUTHOR, ADD_BOOK, REPORT),
    )
    ast.parse(code)
    for line in (
        "def test_ac_1_1_spending_of_a_month(client: TestClient) -> None:",
        "def test_ac_1_1_spending_of_a_month_again(client: TestClient) -> None:",
        'ursula_id = response.json()["id"]',
        '"author_id": ursula_id',
        'response = client.put(f"/api/books/{book_id}", json=',
        'params={"author_id": ursula_id}',
        'assert pick(response.json(), f"[id={book_id}].notes") is None',
        'client.delete("/api/books/999999")',
        'assert pick(response.json(), "total_spent") == pytest.approx(12.5)',
    ):
        assert line in code


def test_only_the_records_that_are_needed_are_saved() -> None:
    """Seen in a real run: the linter found variables that no step used."""
    code = compiled(scenario(ADD_AUTHOR, ADD_BOOK, REPORT))
    assert "ursula_id = response" in code
    assert "book_id = response" not in code


def test_the_contract_is_described_with_its_rules() -> None:
    text = describe_operations(BLUEPRINT)
    assert "status (available | borrowed | lost)" in text
    assert "author_id (id of an Author)" in text
    assert "list_books (filters: status, author_id" in text
    assert "get_monthly_acquisitions(month: month)" in text
    assert "by_author: list of { author, book_count, total_spent }" in text


@pytest.mark.parametrize("name", ["AC-1.1", "AC-1.1 Given an author", " AC-1.1: the price"])
def test_a_criterion_can_be_named_with_its_sentence(name: str) -> None:
    assert ManualCheckDraft(criterion=name, reason="Only a person can say").criterion == "AC-1.1"
    assert ManualCheckDraft(criterion="FR-1", reason="Not a criterion").criterion == "FR-1"
