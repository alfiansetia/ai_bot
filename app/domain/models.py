from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TelegramUserProfile:
    user_id: int
    username: str | None
    first_name: str | None
    last_name: str | None
    language_code: str | None


@dataclass(frozen=True)
class IncomingQuestion:
    chat_id: int
    thread_id: int
    telegram_message_id: int
    user: TelegramUserProfile
    text: str
    allow_history_search: bool = False
    is_admin: bool = False
    force_web_search: bool = False


@dataclass(frozen=True)
class UserMention:
    """Anggota grup yang boleh di-mention Telegram pada jawaban.

    ``display_name``/``aliases`` adalah teks polos yang mungkin ditulis AI
    (nama lengkap, nama depan, atau ``@username``); presentation layer
    mengubah kemunculan pertamanya menjadi mention ``tg://user?id=...``
    agar orangnya menerima notifikasi, termasuk yang tidak punya username.
    """

    user_id: int
    display_name: str
    username: str | None = None
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Answer:
    conversation_id: int
    text: str
    mentions: tuple[UserMention, ...] = ()


@dataclass(frozen=True)
class Recurrence:
    """Pola pengulangan pengingat.

    kind: ``daily`` | ``weekly`` | ``interval``.
    ``weekdays`` untuk weekly memakai nomor ``date.weekday()`` (Senin=0).
    ``local_time`` ("HH:MM") adalah waktu wall-clock kemunculan untuk
    daily/weekly di zona waktu bot; disimpan agar snooze tidak menggeser
    jadwal. ``interval_minutes`` untuk interval.
    """

    kind: str
    weekdays: tuple[int, ...] = ()
    interval_minutes: int | None = None
    local_time: str | None = None


@dataclass(frozen=True)
class Reminder:
    """Pengingat satu kali. ``due_at``/``sent_at`` selalu aware UTC;

    tampilan ke user dikonversi use case ke zona waktu bot.
    Status: pending -> sent (sudah dikirim) -> done/cancelled.
    Snooze mengembalikan sent/pending menjadi pending dengan due baru.
    """

    id: int
    owner_user_id: int
    chat_id: int
    thread_id: int
    title: str
    due_at: datetime
    status: str = "pending"
    sent_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    recurrence: Recurrence | None = None


@dataclass(frozen=True)
class AICompletion:
    text: str | None
    tool_calls: list[dict[str, object]]
