"""Request and response schemas for authors."""

from pydantic import BaseModel, ConfigDict, Field


class AuthorBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    country: str | None = Field(default=None, max_length=60)


class AuthorCreate(AuthorBase):
    """Data needed to create an author."""


class AuthorUpdate(AuthorBase):
    """Data that replaces an existing author."""


class AuthorRead(AuthorBase):
    """Author as returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
