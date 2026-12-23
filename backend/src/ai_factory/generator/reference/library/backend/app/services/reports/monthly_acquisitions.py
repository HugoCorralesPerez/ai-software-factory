"""Report: books bought in one month."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.types import month_range
from app.models.authors import Author
from app.models.books import Book
from app.schemas.reports import MonthlyAcquisitions, MonthlyAcquisitionsByAuthor


def get_monthly_acquisitions(db: Session, *, month: str) -> MonthlyAcquisitions:
    start, end = month_range(month)
    spent = func.sum(Book.price)
    rows = db.execute(
        select(Author.name, func.count(Book.id), spent)
        .join(Book, Book.author_id == Author.id)
        .where(Book.acquired_on >= start, Book.acquired_on < end)
        .group_by(Author.id, Author.name)
        .order_by(spent.desc(), Author.name)
    ).all()
    by_author = [
        MonthlyAcquisitionsByAuthor(author=name, book_count=count, total_spent=total)
        for name, count, total in rows
    ]
    return MonthlyAcquisitions(
        month=month,
        book_count=sum(item.book_count for item in by_author),
        total_spent=sum((item.total_spent for item in by_author), Decimal(0)),
        by_author=by_author,
    )
