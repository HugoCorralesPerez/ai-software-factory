"""Report: size and value of the whole collection."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.books import Book
from app.schemas.reports import CollectionValue


def get_collection_value(db: Session) -> CollectionValue:
    count, total = db.execute(
        select(func.count(Book.id), func.sum(Book.price)).where(Book.status != "lost")
    ).one()
    # SUM over no rows is NULL, not zero.
    return CollectionValue(book_count=count, total_value=total or Decimal(0))
