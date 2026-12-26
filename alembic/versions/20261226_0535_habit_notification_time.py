"""Track notifications sent for each habit and day.

Revision ID: 20261226_0535
Revises: 20261219_1405
"""

from alembic import op
import sqlalchemy as sa


revision = "20261226_0535"
down_revision = "20261219_1405"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "habit_tracking",
        sa.Column(
            "notification_sent_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("habit_tracking", "notification_sent_at")
