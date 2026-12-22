"""Add the free note reflection kind.

Revision ID: d21a9b7c3f10
Revises: b64d9f17c102
Create Date: 2026-11-17
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d21a9b7c3f10"
down_revision: str | Sequence[str] | None = "b64d9f17c102"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_reflections_reflection_kind"), "reflections", type_="check")
    op.create_check_constraint(
        op.f("ck_reflections_reflection_kind"),
        "reflections",
        "kind IN ('topic', 'note', 'daily_review')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_reflections_reflection_kind"), "reflections", type_="check")
    op.create_check_constraint(
        op.f("ck_reflections_reflection_kind"),
        "reflections",
        "kind IN ('topic', 'daily_review')",
    )
