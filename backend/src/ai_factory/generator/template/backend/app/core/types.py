"""Types and helpers shared by schemas and services."""

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import PlainSerializer, StringConstraints

DecimalNumber = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
"""Exact decimal in Python and in the database, plain number in JSON."""

Month = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
"""Calendar month written as ``YYYY-MM``."""


def month_range(month: str) -> tuple[dt.date, dt.date]:
    """First day of ``month`` and first day of the following month.

    Use it as a half-open range: ``column >= start`` and ``column < end``.
    """
    year, number = (int(part) for part in month.split("-"))
    start = dt.date(year, number, 1)
    end = dt.date(year + number // 12, number % 12 + 1, 1)
    return start, end


def month_of(date: dt.date) -> str:
    """Month of a date, written as ``YYYY-MM``."""
    return f"{date.year:04d}-{date.month:02d}"
