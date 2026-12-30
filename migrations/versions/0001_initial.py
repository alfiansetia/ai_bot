"""skema awal telegram_ai_bot (selaras schema.sql)

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-30
"""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            telegram_user_id BIGINT NOT NULL PRIMARY KEY,
            username         VARCHAR(255) NULL,
            first_name       VARCHAR(255) NULL,
            last_name        VARCHAR(255) NULL,
            language_code    VARCHAR(16) NULL,
            created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_preferences (
            telegram_user_id BIGINT NOT NULL PRIMARY KEY,
            persona          VARCHAR(500) NOT NULL,
            created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            CONSTRAINT fk_user_preferences_user
                FOREIGN KEY (telegram_user_id)
                REFERENCES users(telegram_user_id)
                ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS processed_webhook_updates (
            update_id   BIGINT NOT NULL PRIMARY KEY,
            received_at DATETIME NOT NULL,
            KEY idx_processed_webhook_received_at (received_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS bot_chat_access (
            telegram_chat_id BIGINT NOT NULL PRIMARY KEY,
            chat_type        ENUM('private', 'group') NOT NULL,
            title            VARCHAR(255) NULL,
            is_enabled       BOOLEAN NOT NULL DEFAULT TRUE,
            granted_by       BIGINT NOT NULL,
            created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            KEY idx_bot_chat_access_type_enabled (chat_type, is_enabled)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            telegram_chat_id BIGINT NOT NULL,
            thread_id        BIGINT NOT NULL DEFAULT 0,
            created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_conversation_chat_thread (telegram_chat_id, thread_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            conversation_id     BIGINT UNSIGNED NOT NULL,
            telegram_user_id    BIGINT NULL,
            role                ENUM('user', 'assistant') NOT NULL,
            content             TEXT NOT NULL,
            telegram_message_id BIGINT NULL,
            created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            KEY idx_messages_conversation_created (conversation_id, created_at, id),
            KEY idx_messages_user (telegram_user_id),
            CONSTRAINT fk_messages_conversation
                FOREIGN KEY (conversation_id)
                REFERENCES conversations(id)
                ON DELETE CASCADE,
            CONSTRAINT fk_messages_user
                FOREIGN KEY (telegram_user_id)
                REFERENCES users(telegram_user_id)
                ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS group_messages (
            id                  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
            telegram_chat_id    BIGINT NOT NULL,
            telegram_user_id    BIGINT NOT NULL,
            telegram_message_id BIGINT NOT NULL,
            content             TEXT NOT NULL,
            sent_at             DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_group_telegram_message (telegram_chat_id, telegram_message_id),
            KEY idx_group_chat_sent_at (telegram_chat_id, sent_at, id),
            KEY idx_group_user_sent_at (telegram_chat_id, telegram_user_id, sent_at),
            CONSTRAINT fk_group_messages_user
                FOREIGN KEY (telegram_user_id)
                REFERENCES users(telegram_user_id)
                ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS group_messages")
    op.execute("DROP TABLE IF EXISTS messages")
    op.execute("DROP TABLE IF EXISTS conversations")
    op.execute("DROP TABLE IF EXISTS bot_chat_access")
    op.execute("DROP TABLE IF EXISTS processed_webhook_updates")
    op.execute("DROP TABLE IF EXISTS user_preferences")
    op.execute("DROP TABLE IF EXISTS users")
