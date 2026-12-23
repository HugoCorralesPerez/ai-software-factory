"""Turning an architect's draft into a blueprint: what is normalised and what is sent back."""

from typing import Any

import pytest

from ai_factory.domain.blueprint import (
    Blueprint,
    DataModelDraft,
    DecisionDraft,
    EntityDraft,
    FieldDraft,
    FieldType,
    FilterDraft,
    InterfaceDraft,
    Match,
    PageDraft,
    ReportDraft,
    ReportFieldDraft,
    ReportItemFieldDraft,
    ReportParamDraft,
    ReportsDraft,
    Review,
    WidgetDraft,
    build_entities,
    build_pages,
    build_reports,
    normalise_currency,
)


def field(name: str, type_: str = "string", **overrides: Any) -> FieldDraft:
    values: dict[str, Any] = {
        "name": name,
        "type": type_,
        "required": True,
        "unique": False,
        "description": f"The {name}",
        "enum_values": [],
        "references": None,
        "minimum": None,
        "maximum": None,
        "max_length": None,
    }
    return FieldDraft(**(values | overrides))


def entity(name: str, *fields: FieldDraft, **overrides: Any) -> EntityDraft:
    values: dict[str, Any] = {
        "name": name,
        "description": f"A {name}",
        "fields": list(fields),
        "unique_together": [],
        "operations": ["create", "update", "delete"],
        "filters": [],
    }
    return EntityDraft(**(values | overrides))


def review_entities(*entities: EntityDraft) -> tuple[list[Any], Review]:
    review = Review()
    return build_entities(DataModelDraft(entities=list(entities)), review), review


def test_names_are_normalised_and_system_fields_dropped() -> None:
    entities, review = review_entities(
        entity("Categories", field("id", "integer"), field("Display Name"), field("created_at"))
    )
    assert review.ok
    assert entities[0].name == "Category"
    assert entities[0].resource == "categories"
    assert [f.name for f in entities[0].fields] == ["display_name"]
    assert len(review.notes) == 2


def test_references_are_resolved_and_ordered() -> None:
    entities, review = review_entities(
        entity(
            "Transaction",
            field("amount", "decimal"),
            field("category", "reference", references="categories"),
        ),
        entity("Category", field("name")),
    )
    assert review.ok
    reference = entities[0].field("category_id")
    assert reference is not None
    assert reference.references == "Category"
    blueprint = Blueprint(app_name="App", slug="app", summary="An app", entities=entities)
    assert [e.name for e in blueprint.creation_order] == ["Category", "Transaction"]
    assert blueprint.referencing(entities[1])[0][0].name == "Transaction"


def test_an_integer_that_is_really_a_reference_becomes_one() -> None:
    entities, _ = review_entities(
        entity("Category", field("name")),
        entity("Transaction", field("amount", "decimal"), field("category_id", "integer")),
    )
    category_id = entities[1].field("category_id")
    assert category_id is not None
    assert category_id.type is FieldType.REFERENCE


@pytest.mark.parametrize(
    ("bad", "fragment"),
    [
        (field("owner_id", "reference", references="User"), "must be one of the entities"),
        (field("kind", "enum", enum_values=["only"]), "at least two"),
        (field("kind", "enum", enum_values=["food", "home"], unique=True), "one record for each"),
        (field("class"), "not a usable field name"),
        (field("amount", "decimal", minimum=10, maximum=1), "minimum"),
    ],
)
def test_problems_only_the_author_can_solve_are_reported(bad: FieldDraft, fragment: str) -> None:
    _, review = review_entities(entity("Thing", field("name"), bad))
    assert any(fragment in issue for issue in review.issues)


@pytest.mark.parametrize(
    ("looked_at", "complaint"),
    [
        (entity("Month", field("month", "month")), "only holds a month"),
        (entity("SpendingChart", field("amount", "decimal")), "works out from the other records"),
        (entity("Balance", field("amount", "decimal")), "works out from the other records"),
    ],
)
def test_what_people_only_look_at_is_not_stored(looked_at: EntityDraft, complaint: str) -> None:
    budget = entity("Budget", field("month", "month"), field("amount", "decimal"))
    _, review = review_entities(budget, looked_at)
    assert len(review.issues) == 1
    assert complaint in review.issues[0]


def test_a_summary_that_somebody_writes_is_stored() -> None:
    _, review = review_entities(entity("BookSummary", field("content", "text")))
    assert review.ok


def test_circular_references_are_rejected() -> None:
    _, review = review_entities(
        entity("Author", field("name"), field("book", "reference", references="Book")),
        entity("Book", field("title"), field("author", "reference", references="Author")),
    )
    assert any("circle" in issue for issue in review.issues)


def test_filters_match_the_field_type() -> None:
    entities, review = review_entities(
        entity(
            "Expense",
            field("note"),
            field("spent_on", "date"),
            filters=[
                FilterDraft(field="spent_on", match="from"),
                FilterDraft(field="spent_on", match="to"),
                FilterDraft(field="note", match="from"),
                FilterDraft(field="missing", match="equals"),
            ],
        )
    )
    assert [f.param for f in entities[0].filters] == ["spent_on_from", "spent_on_to", "note"]
    assert any("missing" in issue for issue in review.issues)


def test_endpoints_follow_the_supported_operations() -> None:
    entities, _ = review_entities(entity("Tag", field("name"), operations=["create"]))
    blueprint = Blueprint(app_name="App", slug="app", summary="An app", entities=entities)
    assert [(e.method, e.path, e.status) for e in blueprint.endpoints] == [
        ("GET", "/api/tags", 200),
        ("GET", "/api/tags/{tag_id}", 200),
        ("POST", "/api/tags", 201),
    ]


def summary_report(name: str = "Monthly Summary") -> ReportDraft:
    return ReportDraft(
        name=name,
        description="Totals for one month",
        params=[],
        fields=[ReportFieldDraft(name="total", type="decimal", description="Sum", item_fields=[])],
    )


def widget(kind: str, source: str) -> WidgetDraft:
    return WidgetDraft(kind=kind, title=f"{source} {kind}", source=source, description="Shows it")


def page(name: str, route: str, *widgets: WidgetDraft) -> PageDraft:
    return PageDraft(
        name=name, route=route, title=name, purpose="Lets people work", widgets=list(widgets)
    )


def interface(*pages: PageDraft) -> InterfaceDraft:
    return InterfaceDraft(
        overview="A small web application",
        currency=None,
        pages=list(pages),
        decisions=[
            DecisionDraft(title="Storage", decision="Use SQLite", rationale="Single user app")
        ],
        risks=[],
    )


def test_reports_and_pages_are_cross_checked() -> None:
    entities, _ = review_entities(entity("Expense", field("note")))
    review = Review()
    reports = build_reports(ReportsDraft(reports=[summary_report()]), entities, review)
    assert reports[0].path == "/api/reports/monthly-summary"

    pages = build_pages(
        interface(
            page("Dashboard", "/", widget("stat", "monthly_summary")),
            page("ExpensesPage", "/expenses", widget("form", "Expense")),
        ),
        entities,
        reports,
        review,
    )
    assert review.ok, review.issues
    assert [p.component for p in pages] == ["DashboardPage", "ExpensesPage"]
    assert pages[1].managed_resource == "expenses"
    # A form without its table would leave created records invisible.
    assert "table" in [w.kind.value for w in pages[1].widgets]


def test_a_report_that_only_lists_records_is_left_out() -> None:
    entities, _ = review_entities(entity("Expense", field("note"), field("amount", "decimal")))
    items = [
        ReportItemFieldDraft(name=name, type=type_, description="A column")
        for name, type_ in [("id", "integer"), ("note", "string"), ("amount", "decimal")]
    ]
    listing = summary_report("Expenses")
    listing.fields = [
        ReportFieldDraft(name="expenses", type="list", description="All of them", item_fields=items)
    ]
    review = Review()
    assert build_reports(ReportsDraft(reports=[listing]), entities, review) == []
    assert review.ok
    assert review.notes == ["Report 'expenses' removed: the application already lists them."]

    build_reports(ReportsDraft(reports=[summary_report("Expenses")]), entities, review)
    assert "a report must compute something" in review.issues[0]


def test_uncovered_resources_and_reports_are_sent_back() -> None:
    entities, _ = review_entities(entity("Expense", field("note")))
    review = Review()
    reports = build_reports(ReportsDraft(reports=[summary_report()]), entities, review)
    build_pages(
        interface(page("Home", "/", widget("table", "expenses"))), entities, reports, review
    )
    assert any("No page manages 'expenses'" in issue for issue in review.issues)
    assert any("not shown on any page" in issue for issue in review.issues)


def test_charts_need_a_report_behind_them() -> None:
    entities, _ = review_entities(entity("Expense", field("note")))
    review = Review()
    build_pages(interface(page("Home", "/", widget("bar_chart", "expenses"))), entities, [], review)
    assert any("must take its data from a report" in issue for issue in review.issues)


def test_filters_of_a_report_are_not_needed() -> None:
    entities, _ = review_entities(entity("Expense", field("note")))
    review = Review()
    reports = build_reports(ReportsDraft(reports=[summary_report()]), entities, review)
    home = page(
        "Home", "/", widget("filters", "monthly_summary"), widget("stat", "monthly_summary")
    )
    pages = build_pages(
        interface(home, page("Expenses", "/expenses", widget("form", "Expense"))),
        entities,
        reports,
        review,
    )
    assert review.ok, review.issues
    assert [w.kind.value for w in pages[0].widgets] == ["stat"]


def test_figures_for_each_item_need_a_list() -> None:
    """Seen in a real design: the state of "each budget" as a single object."""
    entities, _ = review_entities(entity("Category", field("name")))
    report = summary_report("Budget status")
    name = ReportFieldDraft(name="category_name", type="string", description="It", item_fields=[])
    report.fields.append(name)
    review = Review()
    build_reports(ReportsDraft(reports=[report]), entities, review)
    assert "Put total, category_name in the item_fields" in review.issues[0]


def test_nobody_has_to_know_the_id_of_a_record() -> None:
    """Seen in a real design: a page where people had to type the number of a category."""
    entities, _ = review_entities(entity("Category", field("name")))
    report = summary_report("Budget status")
    report.params.append(
        ReportParamDraft(name="category_id", type="integer", required=True, description="Which one")
    )
    review = Review()
    build_reports(ReportsDraft(reports=[report]), entities, review)
    assert len(review.issues) == 1
    assert "asks for one category in 'category_id'. Remove this parameter" in review.issues[0]


def test_identical_copies_are_left_out() -> None:
    """Seen in a real design: the same entity, word for word, six times."""
    budget = entity("Budget", field("amount", "decimal"))
    review = Review()
    built = build_entities(DataModelDraft(entities=[budget, budget, budget]), review)
    assert review.ok, review.issues
    assert [item.name for item in built] == ["Budget"]
    assert review.notes == ["Left out entities written more than once with the same words."]
    another = entity("Budget", field("limit", "decimal"))
    _, review = review_entities(budget, another)
    assert review.issues == ["Entity 'Budget' is defined more than once."]


def test_a_page_that_repeats_another_is_left_out() -> None:
    """Seen in a real design: "Dashboard" and "Summary" with the same three figures."""
    entities, _ = review_entities(entity("Expense", field("note")))
    review = Review()
    reports = build_reports(ReportsDraft(reports=[summary_report()]), entities, review)
    figure, chart = widget("stat", "monthly_summary"), widget("bar_chart", "monthly_summary")
    pages = build_pages(
        interface(
            page("Dashboard", "/", figure),
            page("Summary", "/summary", figure),
            page("Charts", "/charts", figure, chart),
            page("List", "/list", widget("table", "Expense")),
            page("Expenses", "/expenses", widget("form", "Expense"), widget("table", "Expense")),
        ),
        entities,
        reports,
        review,
    )
    assert review.ok, review.issues
    assert [page.name for page in pages] == ["Dashboard", "Charts", "Expenses"]
    assert "List removed: Expenses already shows all of it." in review.notes


def test_a_figure_cannot_be_null() -> None:
    """Seen in a real design. The contract has no nulls, so the application would answer 500."""
    entities, _ = review_entities(entity("Category", field("name")))
    report = summary_report()
    report.description = "What was spent. When there is no budget, budget is null."
    review = Review()
    build_reports(ReportsDraft(reports=[report]), entities, review)
    assert "every figure always has a value" in review.issues[0]


def test_the_filters_of_a_resource_always_have_a_place() -> None:
    entities, _ = review_entities(
        entity("Expense", field("note"), filters=[FilterDraft(field="note", match=Match.CONTAINS)])
    )
    review = Review()
    pages = build_pages(
        interface(page("Expenses", "/", widget("form", "Expense"), widget("table", "Expense"))),
        entities,
        [],
        review,
    )
    assert [w.kind for w in pages[0].widgets] == ["filters", "form", "table"]
    assert review.notes == ["Expenses: added the filters of expenses."]


@pytest.mark.parametrize(
    ("raw", "expected", "noted"),
    [("eur", "EUR", False), (None, None, False), ("none", None, False), ("euros", None, True)],
)
def test_only_real_currency_codes_are_kept(
    raw: str | None, expected: str | None, noted: bool
) -> None:
    review = Review()
    assert normalise_currency(raw, review) == expected
    assert bool(review.notes) is noted
