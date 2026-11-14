"""Align tasks with the Mini App design.

Revision ID: b64d9f17c102
Revises: 8005ee7c2d85
Create Date: 2026-11-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b64d9f17c102"
down_revision: str | Sequence[str] | None = "8005ee7c2d85"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_tasks_deadline_active", table_name="tasks")
    op.drop_index("ix_tasks_user_deadline", table_name="tasks")
    op.drop_constraint(op.f("ck_tasks_urgency_range"), "tasks", type_="check")
    op.drop_constraint(op.f("ck_tasks_importance_range"), "tasks", type_="check")

    op.add_column("tasks", sa.Column("priority", sa.String(length=20), nullable=True))
    op.execute(
        """
        UPDATE tasks
        SET priority = CASE
            WHEN urgency + importance <= 3 THEN 'low'
            WHEN urgency + importance = 4 THEN 'medium'
            ELSE 'high'
        END
        """
    )
    op.alter_column(
        "tasks",
        "priority",
        nullable=False,
        server_default="low",
    )
    op.create_check_constraint(
        op.f("ck_tasks_task_priority"),
        "tasks",
        "priority IN ('low', 'medium', 'high')",
    )

    op.add_column("tasks", sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        """
        UPDATE tasks AS task
        SET deadline_at =
            (task.deadline::timestamp + interval '23 hours 59 minutes 59 seconds')
            AT TIME ZONE users.timezone
        FROM users
        WHERE users.id = task.user_id AND task.deadline IS NOT NULL
        """
    )
    op.drop_column("tasks", "deadline")
    op.drop_column("tasks", "urgency")
    op.drop_column("tasks", "importance")

    op.create_index("ix_tasks_user_deadline", "tasks", ["user_id", "deadline_at"])
    op.create_index(
        "ix_tasks_deadline_active",
        "tasks",
        ["deadline_at"],
        postgresql_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_index("ix_tasks_deadline_active", table_name="tasks")
    op.drop_index("ix_tasks_user_deadline", table_name="tasks")
    op.drop_constraint(op.f("ck_tasks_task_priority"), "tasks", type_="check")

    op.add_column("tasks", sa.Column("urgency", sa.SmallInteger(), nullable=True))
    op.add_column("tasks", sa.Column("importance", sa.SmallInteger(), nullable=True))
    op.add_column("tasks", sa.Column("deadline", sa.Date(), nullable=True))
    op.execute(
        """
        UPDATE tasks AS task
        SET urgency = CASE task.priority
                WHEN 'low' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,
            importance = CASE task.priority
                WHEN 'low' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,
            deadline = (task.deadline_at AT TIME ZONE users.timezone)::date
        FROM users
        WHERE users.id = task.user_id
        """
    )
    op.alter_column("tasks", "urgency", nullable=False, server_default="1")
    op.alter_column("tasks", "importance", nullable=False, server_default="1")
    op.drop_column("tasks", "deadline_at")
    op.drop_column("tasks", "priority")

    op.create_check_constraint(op.f("ck_tasks_urgency_range"), "tasks", "urgency BETWEEN 1 AND 3")
    op.create_check_constraint(
        op.f("ck_tasks_importance_range"), "tasks", "importance BETWEEN 1 AND 3"
    )
    op.create_index("ix_tasks_user_deadline", "tasks", ["user_id", "deadline"])
    op.create_index(
        "ix_tasks_deadline_active",
        "tasks",
        ["deadline"],
        postgresql_where=sa.text("status = 'active'"),
    )
