"""Add last notification timestamp.

Revision ID: 20261219_1405
Revises: 20261217_1800
"""

from alembic import op
import sqlalchemy as sa


revision = "20261219_1405"
down_revision = "20261217_1800"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "last_notification_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "last_notification_at")
