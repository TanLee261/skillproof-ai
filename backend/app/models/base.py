"""Column conventions shared by the foundation mappings."""

from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    metadata = sa.MetaData(naming_convention={
        "pk": "pk_%(table_name)s", "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s", "ck": "ck_%(table_name)s_%(constraint_name)s",
    })


def column(type_, *, default=None, optional=False):
    return sa.Column(type_, nullable=optional, server_default=default)


def identity():
    return sa.Column(sa.Uuid, primary_key=True, default=uuid4)


def uid():
    return column(sa.Uuid)


def text(default=None):
    return column(sa.Text, default=default)


def timestamp(*, now=False):
    return column(sa.DateTime(timezone=True), default=sa.func.now() if now else None, optional=not now)


def obj(name=None):
    return sa.Column(name, JSONB, nullable=False, server_default=sa.text("'{}'::jsonb"))


def check(name, expression):
    return sa.CheckConstraint(expression, name=name)


def fk(local, table, remote):
    return sa.ForeignKeyConstraint(local.split(), [f"{table}.{key}" for key in remote.split()])
