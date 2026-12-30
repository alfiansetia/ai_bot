-- MySQL 8+ schema for a Telegram AI bot.
-- For chats without a forum topic, store thread_id as 0 (not NULL).

CREATE DATABASE IF NOT EXISTS telegram_ai_bot
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE telegram_ai_bot;

CREATE TABLE IF NOT EXISTS users (
    telegram_user_id BIGINT NOT NULL PRIMARY KEY,
    username         VARCHAR(255) NULL,
    first_name       VARCHAR(255) NULL,
    last_name        VARCHAR(255) NULL,
    language_code    VARCHAR(16) NULL,
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS processed_webhook_updates (
    update_id   BIGINT NOT NULL PRIMARY KEY,
    received_at DATETIME NOT NULL,

    KEY idx_processed_webhook_received_at (received_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS conversations (
    id               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    telegram_chat_id BIGINT NOT NULL,
    thread_id        BIGINT NOT NULL DEFAULT 0,
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY uq_conversation_chat_thread (telegram_chat_id, thread_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Pengingat satu kali per user di chat/topic asal. due_at/sent_at UTC;
-- status: pending -> sent -> done/cancelled (snooze kembali ke pending).
CREATE TABLE IF NOT EXISTS reminders (
    id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    owner_user_id     BIGINT NOT NULL,
    telegram_chat_id  BIGINT NOT NULL,
    thread_id         BIGINT NOT NULL DEFAULT 0,
    title             VARCHAR(500) NOT NULL,
    due_at            DATETIME NOT NULL,
    status            ENUM('pending', 'sent', 'done', 'cancelled') NOT NULL DEFAULT 'pending',
    recurrence_type   ENUM('daily', 'weekly', 'interval') NULL,
    recurrence_days   VARCHAR(20) NULL,
    recurrence_time   TIME NULL,
    interval_minutes  INT NULL,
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Arsip pesan grup untuk fitur pencarian/rekap melalui tool AI.
-- Berbeda dari messages: hanya dipakai sebagai sumber pencarian, bukan konteks biasa.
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
