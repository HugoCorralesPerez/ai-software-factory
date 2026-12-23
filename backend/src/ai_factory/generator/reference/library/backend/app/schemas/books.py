"""Request and response schemas for books."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import DecimalNumber

BookStatus = Literal["available", "borrowed", "lost"]


class BookBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=160)
    status: BookStatus
    price: DecimalNumber = Field(ge=0, max_digits=12, decimal_places=2)
    acquired_on: dt.date
    notes: str | None = Field(default=None, max_length=2000)
    author_id: int


class BookCreate(BookBase):
    """Data needed to create a book."""


class BookUpdate(BookBase):
    """Data that replaces an existing book."""


class BookRead(BookBase):
    """Book as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
