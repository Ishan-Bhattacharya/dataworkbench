"""Remember which dataset a saved copy was made from."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    """Create the table of origins. Imported datasets have no row in it."""
    _ = op.create_table(
        "dataset_origin",
        sa.Column(
            "dataset_id", sa.String(), sa.ForeignKey("dataset.id"), primary_key=True
        ),
        sa.Column(
            "source_dataset_id",
            sa.String(),
            sa.ForeignKey("dataset.id"),
            nullable=False,
        ),
        sa.Column("source_version", sa.Integer(), nullable=False),
    )
