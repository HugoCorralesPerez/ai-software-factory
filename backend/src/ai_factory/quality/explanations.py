"""Turn what a tool says into something the author of a file can act on.

Compilers write for people who see the file and know the libraries. A small model cannot count
lines, and when it does not understand an error it answers with the same code again.
"""

import re

_MENTIONED_LINE = re.compile(r"Line (\d+): ")
_REMEDIES = {
    r"has an attribute 'where'": (
        "A total that counts only some records is func.sum(column).filter(condition)."
    ),
    r"unsupported operand type\(s\).*'NoneType'": (
        "SUM over no rows is None. Write (value or Decimal(0)) before using it in an operation."
    ),
    r"associated with \w+\.\w+ has an attribute '(?:day|month|year)'": (
        "A column of a query has no parts. Group by the date column as it is for days, or by "
        'func.strftime("%Y-%m", column) for months.'
    ),
    r"got <sqlalchemy\.sql\.elements\.Label": (
        "label() belongs to a column inside select(...), not to the whole query."
    ),
    r"input_value=<sqlalchemy": (
        "That is a piece of a query that was not executed. Read the values from the result of "
        "db.execute(...)."
    ),
    r"Input should be '\d{4}-\d\d'": (
        "Every month is valid, not only those of a list: its type is Month, from app.core.types."
    ),
    r"cartesian product": (
        "Every table of a query needs a condition that connects it with another one, in .join() "
        "or in .where()."
    ),
    r"AttributeError: '[A-Z]\w+' object has no attribute": (
        "A record only has the columns of its table. Join the other table and select what you need "
        "from it."
    ),
}


def explain(problems: list[str], code: str) -> list[str]:
    """The same problems, with the code of each line they mention and what is known to help."""
    lines, seen, explained = code.splitlines(), set[int](), []
    for problem in problems:
        match = _MENTIONED_LINE.match(problem)
        number = int(match[1]) if match else 0
        parts = [problem]
        if 0 < number <= len(lines) and number not in seen:
            seen.add(number)
            parts.append(_around(lines, number))
        known = [cure for sign, cure in _REMEDIES.items() if re.search(sign, problem)]
        parts += [f"  To solve it: {cure}" for cure in known]
        explained.append("\n".join(parts))
    return explained


def _around(lines: list[str], number: int) -> str:
    first = max(number - 2, 1)
    return "\n".join(
        f"{'>' if n == number else ' '} {n} | {line}"
        for n, line in enumerate(lines[first - 1 : number + 1], start=first)
    )
