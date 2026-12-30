"""Run migrations on the connection supplied by the application."""

from alembic import context

from dataworkbench.metadata import Base

context.configure(
    connection=context.config.attributes["connection"], target_metadata=Base.metadata
)
with context.begin_transaction():
    context.run_migrations()
