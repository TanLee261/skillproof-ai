"""Connection configuration shared by Alembic and the service layer."""

import os

from sqlalchemy import Engine, URL, create_engine
from sqlalchemy.orm import Session, sessionmaker


def database_engine() -> Engine:
    return create_engine(URL.create(
        "postgresql+psycopg", username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"], host=os.environ["POSTGRES_HOST"],
        port=int(os.environ.get("POSTGRES_PORT", "5432")), database=os.environ["POSTGRES_DB"],
    ), pool_pre_ping=True)


def sessions(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine)
