from alembic import context

from app.db import database_engine
from app.models import Base


def migrate(connection=None):
    context.configure(
        connection=connection, dialect_name="postgresql", target_metadata=Base.metadata,
        compare_server_default=True, literal_binds=connection is None,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    migrate()
elif context.config.attributes.get("connection") is not None:
    migrate(context.config.attributes["connection"])
else:
    engine = database_engine()
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()
