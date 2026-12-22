"""Split notification preferences into independent reminder switches.

Revision ID: 7e31ac94b20f
Revises: 42c6f0a8b912
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7e31ac94b20f"
down_revision: str | Sequence[str] | None = "42c6f0a8b912"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_users_active_notifications", table_name="users")
    op.add_column(
        "users",
        sa.Column(
            "task_reminders_enabled", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "morning_reminders_enabled", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "evening_reminders_enabled", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.drop_column("users", "notifications_enabled")
    op.create_index(
        "ix_users_active_notifications",
        "users",
        [
            "is_active",
            "task_reminders_enabled",
            "morning_reminders_enabled",
            "evening_reminders_enabled",
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_users_active_notifications", table_name="users")
    op.add_column(
        "users",
        sa.Column("notifications_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.drop_column("users", "evening_reminders_enabled")
    op.drop_column("users", "morning_reminders_enabled")
    op.drop_column("users", "task_reminders_enabled")
    op.create_index(
        "ix_users_active_notifications", "users", ["is_active", "notifications_enabled"]
    )
