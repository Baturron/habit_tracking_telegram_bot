"""Create initial habit tracking schema."""

from alembic import op
import sqlalchemy as sa


revision = "20261217_1800"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("telegram_id", sa.Integer(), nullable=False),
        sa.Column("telegram_username", sa.String(length=255)),
        sa.Column("password_hash", sa.String(length=255)),
        sa.Column("notification_time", sa.String(length=5)),
        sa.Column("completion_goal", sa.Integer(), nullable=False,
                  server_default="21"),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()")),
    )
    op.create_index(
        "ix_users_telegram_id",
        "users",
        ["telegram_id"],
        unique=True,
    )
    op.create_table(
        "habits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("scheduled_time", sa.String(length=5)),
        sa.Column("start_time", sa.String(length=5)),
        sa.Column("end_time", sa.String(length=5)),
        sa.Column("completion_count", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False,
                  server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_index("ix_habits_user_id", "habits", ["user_id"])

    tracking_status = sa.Enum(
        "completed",
        "missed",
        "pending",
        name="trackingstatus",
    )
    op.create_table(
        "habit_tracking",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("habit_id", sa.Integer(), nullable=False),
        sa.Column("tracking_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            tracking_status,
            nullable=False,
            server_default="pending",
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["habit_id"], ["habits.id"]),
        sa.UniqueConstraint(
            "habit_id",
            "tracking_date",
            name="habit_day_unique",
        ),
    )
    op.create_index(
        "ix_habit_tracking_habit_id",
        "habit_tracking",
        ["habit_id"],
    )
    op.create_index(
        "ix_habit_tracking_tracking_date",
        "habit_tracking",
        ["tracking_date"],
    )


def downgrade() -> None:
    op.drop_table("habit_tracking")
    op.drop_table("habits")
    op.drop_table("users")
    sa.Enum(name="trackingstatus").drop(op.get_bind(), checkfirst=True)
