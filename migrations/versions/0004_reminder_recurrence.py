"""kolom pengulangan pada tabel reminders

Revision ID: 0004_reminder_recurrence
Revises: 0003_reminders
Create Date: 2026-12-30
"""

from alembic import op

revision = "0004_reminder_recurrence"
down_revision = "0003_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE reminders ADD COLUMN "
        "recurrence_type ENUM('daily','weekly','interval') NULL"
    )
    op.execute(
        "ALTER TABLE reminders ADD COLUMN recurrence_days VARCHAR(20) NULL"
    )
    op.execute("ALTER TABLE reminders ADD COLUMN recurrence_time TIME NULL")
    op.execute("ALTER TABLE reminders ADD COLUMN interval_minutes INT NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE reminders DROP COLUMN interval_minutes")
    op.execute("ALTER TABLE reminders DROP COLUMN recurrence_time")
    op.execute("ALTER TABLE reminders DROP COLUMN recurrence_days")
    op.execute("ALTER TABLE reminders DROP COLUMN recurrence_type")
