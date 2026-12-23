import pytest

from ai_factory.domain import naming


@pytest.mark.parametrize(
    ("raw", "resource"),
    [
        ("Transaction", "transactions"),
        ("transactions", "transactions"),
        ("Category", "categories"),
        ("budget category", "budget_categories"),
        ("MonthlyBudget", "monthly_budgets"),
        ("Person", "people"),
        ("Address", "addresses"),
        ("Tax", "taxes"),
        ("Status", "statuses"),
        ("Day", "days"),
        ("news", "news"),
    ],
)
def test_resource_names_are_plural_and_stable(raw: str, resource: str) -> None:
    assert naming.plural_snake(raw) == resource
    assert naming.plural_snake(resource) == resource


@pytest.mark.parametrize(
    ("raw", "singular"),
    [("Categories", "category"), ("Boxes", "box"), ("Classes", "class"), ("Status", "status")],
)
def test_singularize(raw: str, singular: str) -> None:
    assert naming.singular_snake(raw) == singular


def test_case_conversions_agree_on_word_boundaries() -> None:
    for spelling in ("monthlySummary", "MonthlySummary", "monthly summary", "monthly-summary"):
        assert naming.to_snake(spelling) == "monthly_summary"
        assert naming.to_pascal(spelling) == "MonthlySummary"
        assert naming.to_camel(spelling) == "monthlySummary"
        assert naming.to_kebab(spelling) == "monthly-summary"


def test_labels_hide_the_id_suffix() -> None:
    assert naming.humanize("category_id") == "Category"
    assert naming.humanize("id") == "Id"


def test_slug_is_bounded_and_never_empty() -> None:
    assert naming.slugify("Personal Finance!") == "personal-finance"
    assert naming.slugify("¿?") == "app"
    assert len(naming.slugify("word " * 40)) <= 48
