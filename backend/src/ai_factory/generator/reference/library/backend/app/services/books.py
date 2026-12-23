"""Business logic for books."""

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import InvalidDataError, NotFoundError
from app.models.authors import Author
from app.models.books import Book
from app.schemas.books import BookCreate, BookUpdate


def list_books(
    db: Session,
    *,
    status: str | None = None,
    author_id: int | None = None,
    acquired_on_from: dt.date | None = None,
    acquired_on_to: dt.date | None = None,
    title_contains: str | None = None,
) -> list[Book]:
    query = select(Book).order_by(Book.acquired_on.desc(), Book.id.desc())
    if status is not None:
        query = query.where(Book.status == status)
    if author_id is not None:
        query = query.where(Book.author_id == author_id)
    if acquired_on_from is not None:
        query = query.where(Book.acquired_on >= acquired_on_from)
    if acquired_on_to is not None:
        query = query.where(Book.acquired_on <= acquired_on_to)
    if title_contains is not None:
        query = query.where(Book.title.icontains(title_contains, autoescape=True))
    return list(db.scalars(query))


def get_book(db: Session, book_id: int) -> Book:
    book = db.get(Book, book_id)
    if book is None:
        raise NotFoundError("Book not found")
    return book


def create_book(db: Session, data: BookCreate) -> Book:
    _check_references(db, data)
    book = Book(**data.model_dump())
    db.add(book)
    db.commit()
    return book


def update_book(db: Session, book_id: int, data: BookUpdate) -> Book:
    book = get_book(db, book_id)
    _check_references(db, data)
    for name, value in data.model_dump().items():
        setattr(book, name, value)
    db.commit()
    return book


def delete_book(db: Session, book_id: int) -> None:
    db.delete(get_book(db, book_id))
    db.commit()


def _check_references(db: Session, data: BookCreate | BookUpdate) -> None:
    if db.get(Author, data.author_id) is None:
        raise InvalidDataError("The selected author does not exist")
