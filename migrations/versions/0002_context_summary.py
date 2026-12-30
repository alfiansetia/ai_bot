"""ringkasan konteks persisten per conversation

Revision ID: 0002_context_summary
Revises: 0001_initial
Create Date: 2026-12-30
"""

from alembic import op

revision = "0002_context_summary"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE conversations ADD COLUMN context_summary TEXT NULL"
    )
    op.execute(
        "ALTER TABLE conversations ADD COLUMN "
        "summarized_through_message_id BIGINT UNSIGNED NOT NULL DEFAULT 0"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE conversations DROP COLUMN summarized_through_message_id"
    )
    op.execute("ALTER TABLE conversations DROP COLUMN context_summary")
