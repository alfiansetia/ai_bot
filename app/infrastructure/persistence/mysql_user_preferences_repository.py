import aiomysql


class MySQLUserPreferencesRepository:
    def __init__(self, pool: aiomysql.Pool) -> None:
        self.pool = pool

    async def get_persona(self, user_id: int) -> str | None:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    "SELECT persona FROM user_preferences WHERE telegram_user_id = %s",
                    (user_id,),
                )
                row = await cursor.fetchone()
        return row[0] if row else None

    async def set_persona(self, user_id: int, persona: str | None) -> None:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await connection.begin()
                try:
                    if persona is None:
                        await cursor.execute(
                            "DELETE FROM user_preferences WHERE telegram_user_id = %s",
                            (user_id,),
                        )
                    else:
                        await cursor.execute(
                            """
                            INSERT INTO users (telegram_user_id)
                            VALUES (%s)
                            AS incoming_user
                            ON DUPLICATE KEY UPDATE
                                telegram_user_id = incoming_user.telegram_user_id
                            """,
                            (user_id,),
                        )
                        await cursor.execute(
                            """
                            INSERT INTO user_preferences (telegram_user_id, persona)
                            VALUES (%s, %s)
                            AS incoming_preference
                            ON DUPLICATE KEY UPDATE persona = incoming_preference.persona
                            """,
                            (user_id, persona),
                        )
                    await connection.commit()
                except Exception:
                    await connection.rollback()
                    raise
