import aiomysql

from app.domain.models import IncomingQuestion, TelegramUserProfile


class MySQLChatRepository:
    def __init__(self, pool: aiomysql.Pool) -> None:
        self.pool = pool

    async def get_context_and_save_user_message(
        self, question: IncomingQuestion, limit: int
    ) -> tuple[int, list[dict[str, object]]]:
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
                        SELECT m.id, m.role, m.content, m.telegram_user_id,
                               u.username, u.first_name, u.last_name
                        FROM messages AS m
                        LEFT JOIN users AS u
                            ON u.telegram_user_id = m.telegram_user_id
                        WHERE m.conversation_id = %s
                        ORDER BY m.id DESC LIMIT %s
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
            {
                "id": row["id"],
                "role": row["role"],
                "content": row["content"],
                "user_id": row["telegram_user_id"],
                "username": row["username"],
                "name": " ".join(
                    part
                    for part in (row["first_name"], row["last_name"])
                    if part
                )
                or (
                    f"@{row['username']}"
                    if row["username"]
                    else (
                        str(row["telegram_user_id"])
                        if row["telegram_user_id"] is not None
                        else None
                    )
                ),
            }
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

    async def get_context_summary(
        self, conversation_id: int
    ) -> tuple[str | None, int]:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT context_summary, summarized_through_message_id
                    FROM conversations WHERE id = %s
                    """,
                    (conversation_id,),
                )
                row = await cursor.fetchone()
        if row is None:
            return None, 0
        return row[0], int(row[1] or 0)

    async def save_context_summary(
        self, conversation_id: int, summary: str, through_message_id: int
    ) -> None:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                # Watermark hanya boleh maju agar dua request serentak tidak
                # saling menimpa ringkasan dengan batch yang lebih lama.
                await cursor.execute(
                    """
                    UPDATE conversations
                    SET context_summary = %s,
                        summarized_through_message_id = %s
                    WHERE id = %s
                      AND summarized_through_message_id <= %s
                    """,
                    (summary, through_message_id, conversation_id, through_message_id),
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

    async def list_group_members(self, chat_id: int) -> list[TelegramUserProfile]:
        """User yang pernah terlihat di grup ini (arsip grup + pesan sesi).

        Bot API tidak bisa mendaftar seluruh anggota grup, jadi daftar ini
        terbatas pada user yang pesannya pernah diterima/diarsipkan bot.
        Diurutkan dari yang terakhir beraktivitas agar grup besar tetap
        memprioritaskan anggota aktif pada batas hasil.
        """
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    """
                    SELECT u.telegram_user_id, u.username, u.first_name,
                           u.last_name, u.language_code
                    FROM users AS u
                    JOIN (
                        SELECT telegram_user_id,
                               MAX(sent_at) AS last_seen
                        FROM group_messages
                        WHERE telegram_chat_id = %s
                        GROUP BY telegram_user_id
                        UNION ALL
                        SELECT m.telegram_user_id,
                               MAX(m.created_at) AS last_seen
                        FROM messages AS m
                        JOIN conversations AS c ON c.id = m.conversation_id
                        WHERE c.telegram_chat_id = %s
                          AND m.telegram_user_id IS NOT NULL
                        GROUP BY m.telegram_user_id
                    ) AS activity
                        ON activity.telegram_user_id = u.telegram_user_id
                    GROUP BY
                        u.telegram_user_id, u.username, u.first_name,
                        u.last_name, u.language_code
                    ORDER BY MAX(activity.last_seen) DESC
                    LIMIT 200
                    """,
                    (chat_id, chat_id),
                )
                rows = await cursor.fetchall()
        return [
            TelegramUserProfile(
                user_id=int(row["telegram_user_id"]),
                username=row["username"],
                first_name=row["first_name"],
                last_name=row["last_name"],
                language_code=row["language_code"],
            )
            for row in rows
        ]

    async def get_group_messages_for_recap(
        self, *, chat_id: int, days_back: int, limit: int
    ) -> list[dict[str, object]]:
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    """
                    SELECT gm.content, gm.sent_at, gm.telegram_user_id,
                           u.username, u.first_name, u.last_name
                    FROM group_messages AS gm
                    JOIN users AS u ON u.telegram_user_id = gm.telegram_user_id
                    WHERE gm.telegram_chat_id = %s
                      AND gm.sent_at >= DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)
                    ORDER BY gm.sent_at ASC, gm.id ASC
                    LIMIT %s
                    """,
                    (
                        chat_id,
                        min(90, max(1, days_back)),
                        min(200, max(1, limit)),
                    ),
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

    async def delete_messages_older_than(self, retention_days: int) -> dict[str, int]:
        statements = (
            (
                "context_summaries",
                "UPDATE conversations AS c "
                "SET c.context_summary = NULL, "
                "c.summarized_through_message_id = 0 "
                "WHERE c.context_summary IS NOT NULL "
                "AND EXISTS (SELECT 1 FROM messages AS m "
                "WHERE m.conversation_id = c.id "
                "AND m.created_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY))",
            ),
            (
                "messages",
                "DELETE FROM messages "
                "WHERE created_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)",
            ),
            (
                "group_messages",
                "DELETE FROM group_messages "
                "WHERE sent_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)",
            ),
            (
                "reminders",
                "DELETE FROM reminders "
                "WHERE status IN ('done', 'cancelled') "
                "AND updated_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)",
            ),
            (
                "conversations",
                "DELETE c FROM conversations AS c "
                "LEFT JOIN messages AS m ON m.conversation_id = c.id "
                "WHERE m.id IS NULL "
                "AND c.created_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)",
            ),
        )
        counts: dict[str, int] = {}
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                for key, statement in statements:
                    await cursor.execute(statement, (retention_days,))
                    counts[key] = cursor.rowcount
        return counts

    async def delete_user_data(self, user_id: int) -> dict[str, int]:
        statements = (
            (
                # Ringkasan konteks diturunkan dari pesan user, jadi ikut
                # dibersihkan sebelum pesannya dihapus.
                "conversation_summaries",
                "UPDATE conversations AS c "
                "JOIN (SELECT DISTINCT conversation_id FROM messages "
                "WHERE telegram_user_id = %s) AS affected "
                "ON affected.conversation_id = c.id "
                "SET c.context_summary = NULL, "
                "c.summarized_through_message_id = 0",
            ),
            (
                "group_messages",
                "DELETE FROM group_messages WHERE telegram_user_id = %s",
            ),
            (
                "messages",
                "DELETE FROM messages WHERE telegram_user_id = %s",
            ),
            (
                "reminders",
                "DELETE FROM reminders WHERE owner_user_id = %s",
            ),
            (
                "user_preferences",
                "DELETE FROM user_preferences WHERE telegram_user_id = %s",
            ),
            (
                "users",
                "DELETE FROM users WHERE telegram_user_id = %s",
            ),
        )
        counts: dict[str, int] = {}
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await connection.begin()
                try:
                    for key, statement in statements:
                        await cursor.execute(statement, (user_id,))
                        counts[key] = cursor.rowcount
                    await connection.commit()
                except Exception:
                    await connection.rollback()
                    raise
        return counts

    async def search_chat_history(
        self,
        *,
        chat_id: int,
        current_user_id: int,
        days_back: int,
        participant_names: list[str],
        search_query: str,
        limit: int,
    ) -> list[dict[str, object]]:
        terms = list(
            dict.fromkeys(
                term.strip(".,!?;:()[]{}\"'").casefold()
                for term in search_query.split()
                if len(term.strip(".,!?;:()[]{}\"'")) >= 3
                and term.strip(".,!?;:()[]{}\"'").casefold()
                not in {
                    "aku",
                    "apa",
                    "aja",
                    "deh",
                    "dong",
                    "itu",
                    "kalo",
                    "kalau",
                    "kamu",
                    "maksudnya",
                    "saya",
                    "sih",
                    "yang",
                }
            )
        )[:8]
        if chat_id > 0:
            predicates: list[str] = []
            params: list[object] = [
                chat_id,
                min(90, max(1, days_back)),
            ]
            if terms:
                predicates.append(
                    "(" + " OR ".join("m.content LIKE %s" for _ in terms) + ")"
                )
                params.extend(f"%{term}%" for term in terms)
            content_filter = (
                " AND " + " AND ".join(predicates) if predicates else ""
            )
            params.append(min(500, max(1, limit)))
            async with self.pool.acquire() as connection:
                async with connection.cursor(aiomysql.DictCursor) as cursor:
                    await cursor.execute(
                        f"""
                        SELECT m.role, m.content, m.created_at, m.telegram_user_id,
                               u.username, u.first_name, u.last_name
                        FROM conversations AS c
                        JOIN messages AS m ON m.conversation_id = c.id
                        LEFT JOIN users AS u ON u.telegram_user_id = m.telegram_user_id
                        WHERE c.telegram_chat_id = %s
                          AND m.created_at >= DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)
                          {content_filter}
                        ORDER BY m.id DESC
                        LIMIT %s
                        """,
                        tuple(params),
                    )
                    rows = list(reversed(await cursor.fetchall()))
            return [
                {
                    "sent_at": row["created_at"].isoformat(),
                    "user_id": row["telegram_user_id"],
                    "name": (
                        "assistant"
                        if row["role"] == "assistant"
                        else " ".join(
                            part for part in (row["first_name"], row["last_name"]) if part
                        )
                        or (
                            f"@{row['username']}"
                            if row["username"]
                            else str(row["telegram_user_id"])
                        )
                    ),
                    "username": row["username"],
                    "text": row["content"][:700],
                }
                for row in rows
            ]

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
        content_filter = ""
        content_params: list[str] = []
        if terms:
            content_filter = " AND (" + " OR ".join(
                "gm.content LIKE %s" for _ in terms
            ) + ")"
            content_params = [f"%{term}%" for term in terms]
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
                      {content_filter}
                    ORDER BY gm.sent_at ASC, gm.id ASC
                    LIMIT %s
                    """,
                    (
                        chat_id,
                        min(90, max(1, days_back)),
                        *ids,
                        *content_params,
                        min(500, max(1, limit)),
                    ),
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
