"""Business logic for authors."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models.authors import Author
from app.schemas.authors import AuthorCreate, AuthorUpdate


def list_authors(db: Session) -> list[Author]:
    return list(db.scalars(select(Author).order_by(Author.name)))


def get_author(db: Session, author_id: int) -> Author:
    author = db.get(Author, author_id)
    if author is None:
        raise NotFoundError("Author not found")
    return author


def create_author(db: Session, data: AuthorCreate) -> Author:
    author = Author(**data.model_dump())
    db.add(author)
    db.commit()
    return author


def update_author(db: Session, author_id: int, data: AuthorUpdate) -> Author:
    author = get_author(db, author_id)
    for name, value in data.model_dump().items():
        setattr(author, name, value)
    db.commit()
    return author


def delete_author(db: Session, author_id: int) -> None:
    db.delete(get_author(db, author_id))
    db.commit()
