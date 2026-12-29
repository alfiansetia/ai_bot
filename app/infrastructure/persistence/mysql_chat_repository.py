import aiomysql

from app.domain.models import IncomingQuestion


class MySQLChatRepository:
    def __init__(self, pool: aiomysql.Pool) -> None:
        self.pool = pool

    async def get_context_and_save_user_message(
        self, question: IncomingQuestion, limit: int
    ) -> tuple[int, list[dict[str, str]]]:
        user = question.user
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await connection.begin()
                try:
                    await cursor.execute(
                        """
                        INSERT INTO users
                            (telegram_user_id, username, first_name, last_name, language_code)
                        VALUES (%s, %s, %s, %s, %s)
                        AS incoming_user
                        ON DUPLICATE KEY UPDATE
                            username = incoming_user.username,
                            first_name = incoming_user.first_name,
                            last_name = incoming_user.last_name,
                            language_code = incoming_user.language_code
                        """,
                        (
                            user.user_id,
                            user.username,
                            user.first_name,
                            user.last_name,
                            user.language_code,
                        ),
                    )
                    await cursor.execute(
                        """
                        INSERT INTO conversations (telegram_chat_id, thread_id)
                        VALUES (%s, %s)
                        ON DUPLICATE KEY UPDATE id = LAST_INSERT_ID(id)
                        """,
                        (question.chat_id, question.thread_id),
                    )
                    conversation_id = cursor.lastrowid
                    await cursor.execute(
                        """
                        SELECT role, content FROM messages
                        WHERE conversation_id = %s
                        ORDER BY id DESC LIMIT %s
                        """,
                        (conversation_id, max(0, limit)),
                    )
                    rows = await cursor.fetchall()
                    await cursor.execute(
                        """
                        INSERT INTO messages
                            (conversation_id, telegram_user_id, role, content, telegram_message_id)
                        VALUES (%s, %s, 'user', %s, %s)
                        """,
                        (
                            conversation_id,
                            user.user_id,
                            question.text,
                            question.telegram_message_id,
                        ),
                    )
                    await connection.commit()
                except Exception:
                    await connection.rollback()
                    raise
        history = [
            {"role": row["role"], "content": row["content"]}
            for row in reversed(rows)
        ]
        return conversation_id, history

    async def save_assistant_message(self, conversation_id: int, content: str) -> None:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    INSERT INTO messages (conversation_id, role, content)
                    VALUES (%s, 'assistant', %s)
                    """,
                    (conversation_id, content),
                )

    async def save_group_message(self, question: IncomingQuestion) -> None:
        user = question.user
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await connection.begin()
                try:
                    await cursor.execute(
                        """
                        INSERT INTO users
                            (telegram_user_id, username, first_name, last_name, language_code)
                        VALUES (%s, %s, %s, %s, %s)
                        AS incoming_user
                        ON DUPLICATE KEY UPDATE
                            username = incoming_user.username,
                            first_name = incoming_user.first_name,
                            last_name = incoming_user.last_name,
                            language_code = incoming_user.language_code
                        """,
                        (
                            user.user_id,
                            user.username,
                            user.first_name,
                            user.last_name,
                            user.language_code,
                        ),
                    )
                    await cursor.execute(
                        """
                        INSERT IGNORE INTO group_messages
                            (telegram_chat_id, telegram_user_id, telegram_message_id, content, sent_at)
                        VALUES (%s, %s, %s, %s, UTC_TIMESTAMP())
                        """,
                        (
                            question.chat_id,
                            user.user_id,
                            question.telegram_message_id,
                            question.text,
                        ),
                    )
                    await connection.commit()
                except Exception:
                    await connection.rollback()
                    raise

    async def search_chat_history(
        self,
        *,
        chat_id: int,
        current_user_id: int,
        days_back: int,
        participant_names: list[str],
        limit: int,
    ) -> list[dict[str, object]]:
        participant_ids = {current_user_id}
        names = [name.strip().lstrip("@").lower() for name in participant_names if name.strip()]
        if names:
            predicates: list[str] = []
            params: list[object] = []
            for name in names:
                predicates.append(
                    "(LOWER(u.username) = %s OR LOWER(u.first_name) = %s "
                    "OR LOWER(CONCAT_WS(' ', u.first_name, u.last_name)) = %s)"
                )
                params.extend((name, name, name))
            async with self.pool.acquire() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        "SELECT telegram_user_id FROM users WHERE "
                        + " OR ".join(predicates),
                        tuple(params),
                    )
                    participant_ids.update(row[0] for row in await cursor.fetchall())

        ids = sorted(participant_ids)
        placeholders = ", ".join(["%s"] * len(ids))
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    f"""
                    SELECT gm.content, gm.sent_at, gm.telegram_user_id,
                           u.username, u.first_name, u.last_name
                    FROM group_messages AS gm
                    JOIN users AS u ON u.telegram_user_id = gm.telegram_user_id
                    WHERE gm.telegram_chat_id = %s
                      AND gm.sent_at >= DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)
                      AND gm.telegram_user_id IN ({placeholders})
                    ORDER BY gm.sent_at ASC, gm.id ASC
                    LIMIT %s
                    """,
                    (chat_id, min(90, max(1, days_back)), *ids, min(500, max(1, limit))),
                )
                rows = await cursor.fetchall()
        return [
            {
                "sent_at": row["sent_at"].isoformat(),
                "user_id": row["telegram_user_id"],
                "name": " ".join(
                    part for part in (row["first_name"], row["last_name"]) if part
                )
                or (f"@{row['username']}" if row["username"] else str(row["telegram_user_id"])),
                "username": row["username"],
                "text": row["content"][:700],
            }
            for row in rows
        ]
