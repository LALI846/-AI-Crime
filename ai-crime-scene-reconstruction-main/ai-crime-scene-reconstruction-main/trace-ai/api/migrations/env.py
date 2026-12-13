"""Alembic environment. Migrations run with the database *owner* account."""
import os

from alembic import context

from app import models  # noqa: F401  (register tables)
from app.database import Base, make_engine

target_metadata = Base.metadata


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:  # called from app.db_init
    _run(connection)
else:  # called from the alembic command line
    engine = make_engine(os.environ["DATABASE_ADMIN_URL"])
    with engine.connect() as conn:
        _run(conn)
        conn.commit()
