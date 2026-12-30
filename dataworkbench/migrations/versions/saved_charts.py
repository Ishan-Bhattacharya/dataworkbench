"""Keep charts that the user saved."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    """Create the table of saved charts."""
    _ = op.create_table(
        "chart",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "dataset_id", sa.String(), sa.ForeignKey("dataset.id"), nullable=False
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("parameters_json", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("dataset_id", "name"),
    )
