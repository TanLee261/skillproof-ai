"""Lazy request sessions; no database connection while importing the app."""

from functools import lru_cache
from collections.abc import Iterator

from fastapi import HTTPException
from sqlalchemy.orm import Session, sessionmaker

from app.db import database_engine, sessions


@lru_cache(maxsize=1)
def _factory() -> sessionmaker[Session]:
    return sessions(database_engine())


def get_session() -> Iterator[Session]:
    try:
        factory = _factory()
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    with factory() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
