"""What a developer agent reads when its file has problems."""

import pytest

from ai_factory.quality.explanations import explain


def test_the_code_of_a_mentioned_line_is_shown_once() -> None:
    code = "a = 1\nb = 2\nc = = 3\nd = 4\n"
    problems = ["Line 3: Expected an expression", "Line 3: Another", "Line 99: Lost", "No line"]
    assert explain(problems, code) == [
        "Line 3: Expected an expression\n  1 | a = 1\n  2 | b = 2\n> 3 | c = = 3\n  4 | d = 4",
        *problems[1:],
    ]


REMEDIES = {
    "Neither 'sum' object nor 'Comparator' object has an attribute 'where'": ".filter(",
    "unsupported operand type(s) for -: 'NoneType' and 'NoneType'": "or Decimal(0)",
    "Neither 'X' object associated with Book.day has an attribute 'day'": "Group by the date column",
    "AttributeError: 'Book' object has no attribute 'author'": "Join the other table",
    "Input should be an integer [input_value=<sqlalchemy.sql.functions.sum>]": "not executed",
    "month\n Input should be '2024-01', '2024-02' or '2024-03'": "its type is Month",
}


@pytest.mark.parametrize(("error", "advice"), REMEDIES.items())
def test_the_mistakes_that_repeat_come_with_a_remedy(error: str, advice: str) -> None:
    (explained,) = explain([f"get_balance(db, ...) fails on an empty database:\n  {error}"], "")
    assert explained.count("To solve it:") == 1
    assert advice in explained
