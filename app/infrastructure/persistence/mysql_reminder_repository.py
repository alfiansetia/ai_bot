from dataclasses import replace
from datetime import datetime, timezone

import aiomysql

from app.domain.models import Recurrence, Reminder

_REMINDER_COLUMNS = (
    "id, owner_user_id, telegram_chat_id, thread_id, title, due_at, "
    "status, sent_at, created_at, updated_at, "
    "recurrence_type, recurrence_days, recurrence_time, interval_minutes"
)


def _aware(value: object) -> datetime | None:
    if value is None:
        return None
    assert isinstance(value, datetime)
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _to_recurrence(row: dict[str, object]) -> Recurrence | None:
    kind = row.get("recurrence_type")
    if not kind:
        return None
    days_raw = str(row.get("recurrence_days") or "")
    weekdays = tuple(
        int(part) for part in days_raw.split(",") if part.strip().isdigit()
    )
    time_value = row.get("recurrence_time")
    local_time = str(time_value)[:5] if time_value is not None else None
    interval = row.get("interval_minutes")
    return Recurrence(
        kind=str(kind),
        weekdays=weekdays,
        interval_minutes=int(interval) if interval is not None else None,
        local_time=local_time,
    )


def _to_reminder(row: dict[str, object]) -> Reminder:
    due_at = _aware(row["due_at"])
    assert due_at is not None
    return Reminder(
        id=int(row["id"]),
        owner_user_id=int(row["owner_user_id"]),
        chat_id=int(row["telegram_chat_id"]),
        thread_id=int(row["thread_id"]),
        title=str(row["title"]),
        due_at=due_at,
        status=str(row["status"]),
        sent_at=_aware(row["sent_at"]),
        created_at=_aware(row["created_at"]),
        updated_at=_aware(row["updated_at"]),
        recurrence=_to_recurrence(row),
    )


def _naive_utc(value: datetime) -> datetime:
    aware = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).replace(tzinfo=None)


class MySQLReminderRepository:
    def __init__(self, pool: aiomysql.Pool) -> None:
        self.pool = pool

    async def create(
        self,
        *,
        owner_id: int,
        chat_id: int,
        thread_id: int,
        title: str,
        due_at: datetime,
        recurrence: Recurrence | None = None,
    ) -> Reminder:
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await connection.begin()
                try:
                    # Pengingat butuh baris users untuk FK, sama seperti persona.
                    await cursor.execute(
                        """
                        INSERT INTO users (telegram_user_id)
                        VALUES (%s)
                        AS incoming_user
                        ON DUPLICATE KEY UPDATE
                            telegram_user_id = incoming_user.telegram_user_id
                        """,
                        (owner_id,),
                    )
                    await cursor.execute(
                        """
                        INSERT INTO reminders
                            (owner_user_id, telegram_chat_id, thread_id, title, due_at,
                             recurrence_type, recurrence_days, recurrence_time,
                             interval_minutes)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            owner_id,
                            chat_id,
                            thread_id,
                            title,
                            _naive_utc(due_at),
                            recurrence.kind if recurrence else None,
                            ",".join(str(day) for day in recurrence.weekdays)
                            if recurrence and recurrence.weekdays
                            else None,
                            recurrence.local_time if recurrence else None,
                            recurrence.interval_minutes if recurrence else None,
                        ),
                    )
                    reminder_id = int(cursor.lastrowid)
                    await connection.commit()
                except Exception:
                    await connection.rollback()
                    raise
        reminder = await self.get(reminder_id)
        assert reminder is not None
        return reminder

    async def list_active(
        self, *, owner_id: int, chat_id: int, thread_id: int, limit: int, offset: int
    ) -> tuple[list[Reminder], int]:
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    """
                    SELECT COUNT(*) AS total FROM reminders
                    WHERE owner_user_id = %s AND telegram_chat_id = %s
                      AND thread_id = %s AND status IN ('pending', 'sent')
                    """,
                    (owner_id, chat_id, thread_id),
                )
                total_row = await cursor.fetchone()
                await cursor.execute(
                    f"""
                    SELECT {_REMINDER_COLUMNS} FROM reminders
                    WHERE owner_user_id = %s AND telegram_chat_id = %s
                      AND thread_id = %s AND status IN ('pending', 'sent')
                    ORDER BY due_at ASC, id ASC
                    LIMIT %s OFFSET %s
                    """,
                    (owner_id, chat_id, thread_id, max(1, limit), max(0, offset)),
                )
                rows = await cursor.fetchall()
        return [_to_reminder(row) for row in rows], int(total_row["total"]) if total_row else 0

    async def get(self, reminder_id: int) -> Reminder | None:
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await cursor.execute(
                    f"SELECT {_REMINDER_COLUMNS} FROM reminders WHERE id = %s",
                    (reminder_id,),
                )
                row = await cursor.fetchone()
        return _to_reminder(row) if row else None

    async def set_status(self, reminder_id: int, owner_id: int, status: str) -> bool:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE reminders SET status = %s
                    WHERE id = %s AND owner_user_id = %s
                      AND status IN ('pending', 'sent')
                    """,
                    (status, reminder_id, owner_id),
                )
                return cursor.rowcount == 1

    async def snooze(self, reminder_id: int, owner_id: int, due_at: datetime) -> bool:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE reminders SET status = 'pending', due_at = %s, sent_at = NULL
                    WHERE id = %s AND owner_user_id = %s
                      AND status IN ('pending', 'sent')
                    """,
                    (_naive_utc(due_at), reminder_id, owner_id),
                )
                return cursor.rowcount == 1

    async def reschedule(
        self, reminder_id: int, owner_id: int, next_due_at: datetime
    ) -> bool:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    UPDATE reminders SET status = 'pending', due_at = %s, sent_at = NULL
                    WHERE id = %s AND owner_user_id = %s
                      AND status IN ('pending', 'sent')
                    """,
                    (_naive_utc(next_due_at), reminder_id, owner_id),
                )
                return cursor.rowcount == 1

    async def claim_due(self, now: datetime, limit: int) -> list[Reminder]:
        """Klaim pengingat jatuh tempo secara atomik (aman multi-instance)."""
        naive_now = _naive_utc(now)
        async with self.pool.acquire() as connection:
            async with connection.cursor(aiomysql.DictCursor) as cursor:
                await connection.begin()
                try:
                    await cursor.execute(
                        f"""
                        SELECT {_REMINDER_COLUMNS} FROM reminders
                        WHERE status = 'pending' AND due_at <= %s
                        ORDER BY due_at ASC, id ASC
                        LIMIT %s FOR UPDATE
                        """,
                        (naive_now, max(1, limit)),
                    )
                    rows = await cursor.fetchall()
                    if rows:
                        ids = [int(row["id"]) for row in rows]
                        placeholders = ", ".join(["%s"] * len(ids))
                        await cursor.execute(
                            f"""
                            UPDATE reminders
                            SET status = 'sent', sent_at = %s
                            WHERE id IN ({placeholders})
                            """,
                            (naive_now, *ids),
                        )
                    await connection.commit()
                except Exception:
                    await connection.rollback()
                    raise
        claimed_at = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
        return [
            replace(_to_reminder(row), status="sent", sent_at=claimed_at) for row in rows
        ]
