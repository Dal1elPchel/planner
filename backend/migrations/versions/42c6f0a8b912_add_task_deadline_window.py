"""Add an optional end instant to task deadline windows.

Revision ID: 42c6f0a8b912
Revises: d21a9b7c3f10
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "42c6f0a8b912"
down_revision: str | Sequence[str] | None = "d21a9b7c3f10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("deadline_end_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_tasks_deadline_window_valid"),
        "tasks",
        "deadline_end_at IS NULL OR (deadline_at IS NOT NULL AND deadline_end_at >= deadline_at)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_tasks_deadline_window_valid"), "tasks", type_="check")
    op.drop_column("tasks", "deadline_end_at")
