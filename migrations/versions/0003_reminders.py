"""tabel reminders untuk pengingat satu kali

Revision ID: 0003_reminders
Revises: 0002_context_summary
Create Date: 2026-12-30
"""

from alembic import op

revision = "0003_reminders"
down_revision = "0002_context_summary"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS reminders (
            id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            owner_user_id     BIGINT NOT NULL,
            telegram_chat_id  BIGINT NOT NULL,
            thread_id         BIGINT NOT NULL DEFAULT 0,
            title             VARCHAR(500) NOT NULL,
            due_at            DATETIME NOT NULL,
            status            ENUM('pending', 'sent', 'done', 'cancelled') NOT NULL DEFAULT 'pending',
            sent_at           DATETIME NULL,
            created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,

            KEY idx_reminders_due_status (status, due_at),
            KEY idx_reminders_owner_chat (owner_user_id, telegram_chat_id, thread_id, status),

            CONSTRAINT fk_reminders_owner
                FOREIGN KEY (owner_user_id)
                REFERENCES users(telegram_user_id)
                ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS reminders")
