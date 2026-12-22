"""Protect the planner owner, explicitly selected by the operator on existing installations."""

import os

import sqlalchemy as sa
from alembic import op

revision = "732ae01dd845"
down_revision = "264d7c8b4cff"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = op.get_bind()
    db.execute(sa.text("SET LOCAL lock_timeout = '5s'"))
    db.execute(sa.text("LOCK TABLE planner_state, admins IN SHARE ROW EXCLUSIVE MODE"))
    op.add_column("planner_state", sa.Column("owner_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_planner_state_owner_id_admins",
        "planner_state",
        "admins",
        ["owner_id"],
        ["user_id"],
        ondelete="RESTRICT",
    )
    if db.scalar(sa.text("SELECT EXISTS (SELECT FROM admins)")):
        owner = int(os.getenv("PLANNER_INITIAL_OWNER", "0"))
        result = db.execute(
            sa.text("""
            UPDATE planner_state SET owner_id = a.user_id FROM admins a
            JOIN users u ON u.id = a.user_id WHERE u.tg_id = :owner AND planner_state.id = 1
        """),
            {"owner": owner},
        )
        if not owner or result.rowcount != 1:
            raise RuntimeError("Set PLANNER_INITIAL_OWNER to an existing administrator Telegram ID")
        db.execute(
            sa.text("""
            UPDATE admins SET permissions = '["add","remove","edit","freeze","broadcast"]'
            WHERE user_id = (SELECT owner_id FROM planner_state)
        """)
        )


def downgrade() -> None:
    op.drop_column("planner_state", "owner_id")
