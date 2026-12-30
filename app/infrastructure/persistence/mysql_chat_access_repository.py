import aiomysql

from app.domain.models import TelegramUserProfile


class MySQLChatAccessRepository:
    def __init__(self, pool: aiomysql.Pool) -> None:
        self.pool = pool

    async def record_user(self, user: TelegramUserProfile) -> None:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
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

    async def observe_group(self, chat_id: int, title: str | None) -> bool:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    INSERT INTO bot_chat_access
                        (telegram_chat_id, chat_type, title, is_enabled, granted_by)
                    VALUES (%s, 'group', %s, FALSE, 0)
                    AS observed
                    ON DUPLICATE KEY UPDATE
                        title = observed.title,
                        is_enabled = IF(
                            bot_chat_access.granted_by = 0,
                            FALSE,
                            bot_chat_access.is_enabled
                        )
                    """,
                    (chat_id, title),
                )
                await cursor.execute(
                    """
                    SELECT is_enabled FROM bot_chat_access
                    WHERE telegram_chat_id = %s
                    """,
                    (chat_id,),
                )
                row = await cursor.fetchone()
        return bool(row and row[0])

    async def set_access(
        self, chat_id: int, chat_type: str, enabled: bool, granted_by: int
    ) -> None:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    INSERT INTO bot_chat_access
                        (telegram_chat_id, chat_type, is_enabled, granted_by)
                    VALUES (%s, %s, %s, %s)
                    AS requested
                    ON DUPLICATE KEY UPDATE
                        chat_type = requested.chat_type,
                        is_enabled = requested.is_enabled,
                        granted_by = requested.granted_by
                    """,
                    (chat_id, chat_type, enabled, granted_by),
                )

    async def is_allowed(self, chat_id: int, chat_type: str) -> bool:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT is_enabled FROM bot_chat_access
                    WHERE telegram_chat_id = %s AND chat_type = %s
                    """,
                    (chat_id, chat_type),
                )
                row = await cursor.fetchone()
        return bool(row and row[0])

    async def find_user_chat_id(self, username: str) -> int | None:
        normalized = username.removeprefix("@").strip()
        if not normalized:
            return None
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT telegram_user_id FROM users
                    WHERE username = %s LIMIT 1
                    """,
                    (normalized,),
                )
                row = await cursor.fetchone()
        return int(row[0]) if row else None

    async def list_chats(self) -> list[dict[str, object]]:
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    """
                    SELECT telegram_chat_id, chat_type, title, is_enabled
                    FROM bot_chat_access
                    ORDER BY chat_type, title, telegram_chat_id
                    """
                )
                return list(await cursor.fetchall())

    async def list_users(
        self, limit: int = 8, offset: int = 0
    ) -> tuple[list[dict[str, object]], int]:
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute("SELECT COUNT(*) AS total FROM users")
                total_row = await cursor.fetchone()
                await cursor.execute(
                    """
                    SELECT
                        u.telegram_user_id,
                        u.username,
                        u.first_name,
                        u.last_name,
                        MAX(activity.last_seen) AS last_seen,
                        COALESCE(access.is_enabled, FALSE) AS private_allowed
                    FROM users AS u
                    LEFT JOIN (
                        SELECT telegram_user_id, created_at AS last_seen
                        FROM messages
                        WHERE role = 'user'
                        UNION ALL
                        SELECT telegram_user_id, sent_at AS last_seen
                        FROM group_messages
                    ) AS activity
                        ON activity.telegram_user_id = u.telegram_user_id
                    LEFT JOIN bot_chat_access AS access
                        ON access.telegram_chat_id = u.telegram_user_id
                        AND access.chat_type = 'private'
                    GROUP BY
                        u.telegram_user_id,
                        u.username,
                        u.first_name,
                        u.last_name,
                        u.updated_at,
                        access.is_enabled
                    ORDER BY last_seen DESC, u.updated_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (limit, offset),
                )
                return list(await cursor.fetchall()), int(total_row["total"])
