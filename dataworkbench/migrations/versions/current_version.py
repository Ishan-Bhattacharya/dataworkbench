"""Track the current version of a dataset and where each version came from."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    """Add the columns that undo and redo rely on."""
    current = sa.Column(
        "current_version", sa.Integer(), nullable=False, server_default="1"
    )
    op.add_column("dataset", current)
    op.add_column("dataset_version", sa.Column("parent", sa.Integer(), nullable=True))
