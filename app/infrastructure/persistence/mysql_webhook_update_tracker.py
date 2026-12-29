import aiomysql


class MySQLWebhookUpdateTracker:
    def __init__(self, pool: aiomysql.Pool) -> None:
        self.pool = pool
        self._claims_since_cleanup = 0

    async def claim(self, update_id: int) -> bool:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                if self._claims_since_cleanup == 0:
                    await cursor.execute(
                        """
                        DELETE FROM processed_webhook_updates
                        WHERE received_at < DATE_SUB(UTC_TIMESTAMP(), INTERVAL 30 DAY)
                        """
                    )
                await cursor.execute(
                    """
                    INSERT IGNORE INTO processed_webhook_updates (update_id, received_at)
                    VALUES (%s, UTC_TIMESTAMP())
                    """,
                    (update_id,),
                )
                claimed = cursor.rowcount == 1
        self._claims_since_cleanup = (self._claims_since_cleanup + 1) % 500
        return claimed
