"""track task deadline reminders

Revision ID: 6aec0dd51022
Revises: 732ae01dd845
Create Date: 2026-12-27 16:28:02.363910

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6aec0dd51022"
down_revision: str | Sequence[str] | None = "732ae01dd845"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "task_reminders",
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "reserved_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("outcome", sa.String(length=10), server_default="pending", nullable=False),
        sa.CheckConstraint(
            "outcome IN ('pending','sent','failed','blocked')",
            name=op.f("ck_task_reminders_valid_outcome"),
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_reminders_task_id_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", "deadline_at", name=op.f("pk_task_reminders")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("task_reminders")
