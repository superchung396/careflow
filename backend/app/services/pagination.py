from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def count(db: Session, stmt: Select[Any]) -> int:
    return db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0


def paginate(db: Session, stmt: Select[Any], page: int, page_size: int) -> tuple[list[Any], int]:
    """Return one page of ``stmt`` results plus the total row count."""
    total = count(db, stmt)
    rows = list(db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)))
    return rows, total


def escape_like(term: str) -> str:
    """Escape LIKE wildcards so user input is matched literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
