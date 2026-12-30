"""Use case pengingat: parsing waktu relatif Bahasa Indonesia + CRUD owner-scoped.

Parsing bersifat deterministik (bukan AI): ekspresi seperti ``30m``,
``1 jam lagi``, ``besok 09:00``, ``hari ini 19:00``, ``31-12-2026 9 pagi``
diubah menjadi ``due_at`` UTC. Waktu wall-clock ditafsirkan di zona waktu
bot (``REMINDER_TIMEZONE``, default Asia/Jakarta) lalu disimpan sebagai UTC.
"""

import re
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone, tzinfo

from app.application.ports import ReminderRepository
from app.domain.models import Recurrence, Reminder

MAX_TITLE_LENGTH = 200
MAX_FUTURE = timedelta(days=366)
PAGE_SIZE = 5

USAGE = (
    "Contoh: <code>/remind 30m minum air</code>, "
    "<code>/remind 1 jam lagi telepon ibu</code>, "
    "<code>/remind besok 09:00 rapat tim</code>, "
    "<code>/remind hari ini 19:00 jemput adik</code>, "
    "<code>/remind tiap hari jam 12:00 makan siang</code>, "
    "<code>/remind tiap senin jumat 09:00 briefing</code>, "
    "<code>/remind tiap 30 menit minum air</code>."
)

WEEKDAY_NAMES_ID = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
_WEEKDAY_WORD_INDEX = {name.casefold(): index for index, name in enumerate(WEEKDAY_NAMES_ID)}

_DURATION_RE = re.compile(
    r"^(\d+)\s*(detik|menit|mnt|jam|hari|[dhm])(?:\s+lagi)?\b\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_DURATION_UNITS = {
    "detik": "seconds",
    "menit": "minutes",
    "mnt": "minutes",
    "m": "minutes",
    "jam": "hours",
    "h": "hours",
    "hari": "days",
    "d": "days",
}
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY_DATE_RE = re.compile(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b")
_DAY_WORDS = (("lusa", 2), ("besok", 1), ("hari ini", 0))
_TIME_PATTERNS = (
    re.compile(r"\b(\d{1,2})[:.](\d{2})\s*(pagi|siang|sore|malam)?\b", re.IGNORECASE),
    re.compile(
        r"\bjam\s*(\d{1,2})(?:[:.](\d{2}))?\s*(pagi|siang|sore|malam)?\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(\d{1,2})\s+(pagi|siang|sore|malam)\b", re.IGNORECASE),
)
_RECURRENCE_PREFIX_RE = re.compile(r"^(?:tiap|setiap)\s+(.*)$", re.IGNORECASE | re.DOTALL)
_JAM_CLOCK_RE = re.compile(
    r"^jam\s+(\d{1,2})(?:[:.](\d{2}))?\s*(pagi|siang|sore|malam)?\b\s*(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_WEEKDAY_PREFIX_RE = re.compile(
    r"^(senin|selasa|rabu|kamis|jumat|sabtu|minggu)\b(?:\s*,\s*|\s+dan\s+|\s+)?",
    re.IGNORECASE,
)
_HARI_PREFIX_RE = re.compile(r"^hari\b\s*(.*)$", re.IGNORECASE | re.DOTALL)


def _clean_remainder(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" -,:;")


def _apply_day_part(hour: int, part: str | None) -> int:
    if part is None:
        return hour
    part = part.casefold()
    if part == "pagi":
        return hour % 12
    if part == "siang":
        return 12 if hour == 12 else hour + 12 if hour < 12 else hour
    if part == "sore":
        return 12 if hour == 12 else hour + 12 if hour < 12 else hour
    # malam
    if hour == 12:
        return 0
    return hour + 12 if hour < 12 else hour


def _find_date_anchor(text: str, today: date) -> tuple[int, int, date] | None:
    """Kembalikan (start, end, date) anchor tanggal paling awal, atau None."""
    candidates: list[tuple[int, int, date]] = []
    match = _ISO_DATE_RE.search(text)
    if match:
        try:
            candidates.append(
                (match.start(), match.end(), date(*(int(g) for g in match.groups())))
            )
        except ValueError:
            raise ValueError("Tanggal tidak valid. " + USAGE) from None
    match = _DMY_DATE_RE.search(text)
    if match:
        day, month, year = (int(group) for group in match.groups())
        try:
            candidates.append((match.start(), match.end(), date(year, month, day)))
        except ValueError:
            raise ValueError("Tanggal tidak valid. " + USAGE) from None
    lowered = text.casefold()
    for word, offset in _DAY_WORDS:
        found = re.search(rf"\b{re.escape(word)}\b", lowered)
        if found:
            candidates.append(
                (found.start(), found.end(), today + timedelta(days=offset))
            )
    if not candidates:
        return None
    return min(candidates, key=lambda item: item[0])


def _find_time_anchor(text: str) -> tuple[int, int, int, int] | None:
    """Kembalikan (start, end, hour, minute) anchor waktu paling awal."""
    found: list[tuple[int, int, int, int]] = []
    for pattern in _TIME_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        groups = match.groups()
        hour = int(groups[0])
        if pattern is _TIME_PATTERNS[2]:
            minute, part = 0, groups[1]
        else:
            minute = int(groups[1]) if groups[1] else 0
            part = groups[2] if len(groups) > 2 else None
        if hour > 23 or minute > 59:
            raise ValueError("Jam tidak valid. " + USAGE)
        found.append((match.start(), match.end(), _apply_day_part(hour, part), minute))
    if not found:
        return None
    return min(found, key=lambda item: item[0])


def parse_due_prefix(text: str, now_local: datetime) -> tuple[datetime, str]:
    """Uraikan awalan ekspresi waktu dari ``text``.

    Mengembalikan ``(due_at_utc, sisa_teks)``. ``sisa_teks`` kosong bila
    seluruh teks adalah ekspresi waktu (dipakai wizard langkah waktu).
    ``now_local`` harus aware; zona waktunya menentukan tafsir wall-clock.
    """
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Waktu pengingat kosong. " + USAGE)

    duration = _DURATION_RE.match(cleaned)
    if duration:
        amount = int(duration.group(1))
        if amount <= 0:
            raise ValueError("Jangka waktu harus lebih dari 0. " + USAGE)
        unit = _DURATION_UNITS[duration.group(2).casefold()]
        delta = timedelta(**{unit: amount})
        return now_local + delta, _clean_remainder(duration.group(3))

    today = now_local.date()
    anchor = _find_date_anchor(cleaned, today)
    remainder_text = cleaned
    base_date = today
    if anchor is not None:
        start, end, base_date = anchor
        remainder_text = cleaned[:start] + " " + cleaned[end:]

    time_anchor = _find_time_anchor(remainder_text)
    if time_anchor is not None:
        start, end, hour, minute = time_anchor
        remainder_text = remainder_text[:start] + " " + remainder_text[end:]
    elif anchor is None:
        raise ValueError("Waktu tidak dikenali. " + USAGE)
    else:
        hour, minute = 9, 0

    candidate = datetime(
        base_date.year, base_date.month, base_date.day, hour, minute,
        tzinfo=now_local.tzinfo,
    )
    if candidate <= now_local:
        if anchor is None:
            candidate += timedelta(days=1)
        else:
            raise ValueError("Waktu pengingat sudah lewat. Pilih waktu lain. " + USAGE)
    return candidate.astimezone(timezone.utc), _clean_remainder(remainder_text)


def _hhmm(hour: int, minute: int) -> str:
    return f"{hour:02d}:{minute:02d}"


def _parse_hhmm(value: str) -> tuple[int, int]:
    hour_text, separator, minute_text = value.partition(":")
    if not separator or not hour_text.isdigit() or not minute_text.isdigit():
        raise ValueError("Format jam pengulangan tidak valid.")
    hour, minute = int(hour_text), int(minute_text)
    if hour > 23 or minute > 59:
        raise ValueError("Format jam pengulangan tidak valid.")
    return hour, minute


def _first_daily(hour: int, minute: int, now_local: datetime) -> datetime:
    candidate = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= now_local:
        candidate += timedelta(days=1)
    return candidate.astimezone(timezone.utc)


def _first_weekly(
    weekdays: tuple[int, ...], hour: int, minute: int, now_local: datetime
) -> datetime:
    for offset in range(8):
        day = now_local.date() + timedelta(days=offset)
        if day.weekday() not in weekdays:
            continue
        candidate = datetime(
            day.year, day.month, day.day, hour, minute, tzinfo=now_local.tzinfo
        )
        if candidate > now_local:
            return candidate.astimezone(timezone.utc)
    raise ValueError("Jadwal mingguan tidak valid. " + USAGE)


def _extract_clock_and_title(text: str) -> tuple[int, int, str]:
    """Ambil jam dari teks (default 09:00) beserta sisa teks sebagai judul."""
    anchor = _find_time_anchor(text)
    if anchor is None:
        return 9, 0, _clean_remainder(text)
    start, end, hour, minute = anchor
    return hour, minute, _clean_remainder(text[:start] + " " + text[end:])


def parse_reminder_expression(
    text: str, now_local: datetime
) -> tuple[datetime, str, Recurrence | None]:
    """Seperti parse_due_prefix, ditambah dukungan pola berulang.

    Mengembalikan ``(due_at_utc_kemunculan_pertama, sisa_teks, recurrence)``.
    Bentuk berulang: ``tiap hari jam 12:00 …``, ``tiap jam 12 …``,
    ``tiap senin jumat 09:00 …``, ``tiap 30 menit …``.
    """
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Waktu pengingat kosong. " + USAGE)
    prefix = _RECURRENCE_PREFIX_RE.match(cleaned)
    if prefix is None:
        due_at, title = parse_due_prefix(cleaned, now_local)
        return due_at, title, None

    rest = prefix.group(1).strip()

    jam_clock = _JAM_CLOCK_RE.match(rest)
    if jam_clock:
        hour = int(jam_clock.group(1))
        minute = int(jam_clock.group(2)) if jam_clock.group(2) else 0
        if hour > 23 or minute > 59:
            raise ValueError("Jam tidak valid. " + USAGE)
        hour = _apply_day_part(hour, jam_clock.group(3))
        recurrence = Recurrence(kind="daily", local_time=_hhmm(hour, minute))
        return _first_daily(hour, minute, now_local), _clean_remainder(jam_clock.group(4)), recurrence

    weekdays: list[int] = []
    remaining = rest
    while True:
        weekday_match = _WEEKDAY_PREFIX_RE.match(remaining)
        if weekday_match is None:
            break
        weekdays.append(_WEEKDAY_WORD_INDEX[weekday_match.group(1).casefold()])
        remaining = remaining[weekday_match.end():].strip(" ,")
    if weekdays:
        unique_weekdays = tuple(sorted(set(weekdays)))
        hour, minute, title = _extract_clock_and_title(remaining)
        recurrence = Recurrence(
            kind="weekly", weekdays=unique_weekdays, local_time=_hhmm(hour, minute)
        )
        return _first_weekly(unique_weekdays, hour, minute, now_local), title, recurrence

    hari_match = _HARI_PREFIX_RE.match(rest)
    if hari_match:
        hour, minute, title = _extract_clock_and_title(hari_match.group(1))
        recurrence = Recurrence(kind="daily", local_time=_hhmm(hour, minute))
        return _first_daily(hour, minute, now_local), title, recurrence

    duration = _DURATION_RE.match(rest)
    if duration:
        amount = int(duration.group(1))
        if amount <= 0:
            raise ValueError("Jangka waktu harus lebih dari 0. " + USAGE)
        unit = _DURATION_UNITS[duration.group(2).casefold()]
        delta = timedelta(**{unit: amount})
        interval_minutes = int(delta.total_seconds() // 60)
        if interval_minutes < 1:
            raise ValueError("Interval pengingat minimal 1 menit. " + USAGE)
        recurrence = Recurrence(kind="interval", interval_minutes=interval_minutes)
        return (now_local + delta).astimezone(timezone.utc), _clean_remainder(duration.group(3)), recurrence

    raise ValueError("Pola pengulangan tidak dikenali. " + USAGE)


class ManageReminders:
    def __init__(self, reminders: ReminderRepository, tz: tzinfo) -> None:
        self.reminders = reminders
        self.tz = tz

    def now_utc(self, now: datetime | None = None) -> datetime:
        if now is None:
            return datetime.now(timezone.utc)
        return now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)

    def to_local(self, moment: datetime) -> datetime:
        aware = moment if moment.tzinfo is not None else moment.replace(
            tzinfo=timezone.utc
        )
        return aware.astimezone(self.tz)

    def format_moment(self, moment: datetime) -> str:
        local = self.to_local(moment)
        label = local.tzname() or str(self.tz)
        return f"{local.strftime('%d-%b-%Y %H:%M')} {label}"

    def format_due(self, reminder: Reminder) -> str:
        return self.format_moment(reminder.due_at)

    def format_recurrence(self, reminder: Reminder) -> str | None:
        """Label pola berulang untuk daftar/chat dan konteks pesan AI."""
        recurrence = reminder.recurrence
        if recurrence is None:
            return None
        if recurrence.kind == "daily":
            return f"tiap hari pukul {recurrence.local_time or '--:--'}"
        if recurrence.kind == "weekly":
            names = ", ".join(
                WEEKDAY_NAMES_ID[day] for day in sorted(recurrence.weekdays)
            )
            return f"tiap {names} pukul {recurrence.local_time or '--:--'}"
        if recurrence.kind == "interval" and recurrence.interval_minutes:
            minutes = recurrence.interval_minutes
            if minutes % (60 * 24) == 0:
                return f"tiap {minutes // (60 * 24)} hari"
            if minutes % 60 == 0:
                return f"tiap {minutes // 60} jam"
            return f"tiap {minutes} menit"
        return None

    def _next_occurrence(self, reminder: Reminder, after: datetime) -> datetime:
        """Kemunculan berikutnya setelah ``after`` (aware UTC).

        Daily/weekly dihitung dari jam wall-clock tersimpan sehingga
        snooze tidak menggeser jadwal; interval dihitung dari due_at
        kemunculan terakhir.
        """
        recurrence = reminder.recurrence
        assert recurrence is not None
        after_utc = self.now_utc(after)
        if recurrence.kind == "interval":
            if not recurrence.interval_minutes or recurrence.interval_minutes < 1:
                raise ValueError("Interval pengingat tidak valid.")
            interval = timedelta(minutes=recurrence.interval_minutes)
            anchor = self.now_utc(reminder.due_at)
            if after_utc < anchor:
                return anchor + interval
            steps = int((after_utc - anchor) / interval) + 1
            return anchor + steps * interval

        hour, minute = _parse_hhmm(recurrence.local_time or "")
        local_after = after_utc.astimezone(self.tz)
        for offset in range(366):
            day = local_after.date() + timedelta(days=offset)
            if recurrence.kind == "weekly" and day.weekday() not in recurrence.weekdays:
                continue
            candidate = datetime(
                day.year, day.month, day.day, hour, minute, tzinfo=self.tz
            )
            if candidate > local_after:
                return candidate.astimezone(timezone.utc)
        raise ValueError("Jadwal pengulangan tidak valid.")

    def quick_due(self, code: str, now: datetime | None = None) -> datetime:
        """Waktu pilihan cepat wizard: 10m, 1h, today19, tomorrow9."""
        current_utc = self.now_utc(now)
        if code == "10m":
            return current_utc + timedelta(minutes=10)
        if code == "1h":
            return current_utc + timedelta(hours=1)
        local = current_utc.astimezone(self.tz)
        if code == "today19":
            candidate = local.replace(hour=19, minute=0, second=0, microsecond=0)
            if candidate <= local:
                candidate += timedelta(days=1)
            return candidate.astimezone(timezone.utc)
        if code == "tomorrow9":
            candidate = (local + timedelta(days=1)).replace(
                hour=9, minute=0, second=0, microsecond=0
            )
            return candidate.astimezone(timezone.utc)
        raise ValueError("Pilihan waktu cepat tidak dikenal.")

    async def create(
        self,
        *,
        owner_id: int,
        chat_id: int,
        thread_id: int,
        title: str,
        due_at: datetime,
        recurrence: Recurrence | None = None,
        now: datetime | None = None,
    ) -> Reminder:
        cleaned_title = title.strip()
        if not cleaned_title:
            raise ValueError("Isi pengingat tidak boleh kosong.")
        due_utc = self.now_utc(due_at)
        current = self.now_utc(now)
        if due_utc <= current:
            raise ValueError("Waktu pengingat sudah lewat. Pilih waktu lain.")
        if due_utc > current + MAX_FUTURE:
            raise ValueError("Pengingat maksimal 1 tahun dari sekarang.")
        if recurrence is not None:
            if recurrence.kind == "interval":
                if not recurrence.interval_minutes or recurrence.interval_minutes < 1:
                    raise ValueError("Interval pengingat minimal 1 menit.")
            elif recurrence.kind in ("daily", "weekly"):
                if recurrence.kind == "weekly" and not recurrence.weekdays:
                    raise ValueError("Hari pengulangan mingguan kosong.")
                if not recurrence.local_time:
                    recurrence = replace(
                        recurrence,
                        local_time=self.to_local(due_utc).strftime("%H:%M"),
                    )
                else:
                    _parse_hhmm(recurrence.local_time)
            else:
                raise ValueError("Pola pengulangan tidak dikenal.")
        return await self.reminders.create(
            owner_id=owner_id,
            chat_id=chat_id,
            thread_id=thread_id,
            title=cleaned_title[:MAX_TITLE_LENGTH],
            due_at=due_utc,
            recurrence=recurrence,
        )

    async def create_from_command(
        self,
        *,
        owner_id: int,
        chat_id: int,
        thread_id: int,
        args: str,
        now: datetime | None = None,
    ) -> Reminder:
        current = self.now_utc(now)
        due_at, title, recurrence = parse_reminder_expression(
            args, current.astimezone(self.tz)
        )
        if not title:
            raise ValueError("Isi pengingat belum ditulis. " + USAGE)
        return await self.create(
            owner_id=owner_id,
            chat_id=chat_id,
            thread_id=thread_id,
            title=title,
            due_at=due_at,
            recurrence=recurrence,
            now=current,
        )

    async def list_active(
        self, *, owner_id: int, chat_id: int, thread_id: int, offset: int = 0
    ) -> tuple[list[Reminder], int]:
        return await self.reminders.list_active(
            owner_id=owner_id,
            chat_id=chat_id,
            thread_id=thread_id,
            limit=PAGE_SIZE,
            offset=max(0, offset),
        )

    async def get(self, reminder_id: int) -> Reminder | None:
        return await self.reminders.get(reminder_id)

    async def complete(
        self, reminder_id: int, owner_id: int, now: datetime | None = None
    ) -> bool:
        """Selesaikan kemunculan ini.

        Sekali jalan: status done. Berulang: jadwalkan kemunculan
        berikutnya (seri tetap aktif sampai dibatalkan).
        """
        reminder = await self.get(reminder_id)
        if reminder is None or reminder.owner_user_id != owner_id:
            return False
        if reminder.recurrence is None:
            return await self.reminders.set_status(reminder_id, owner_id, "done")
        current = self.now_utc(now)
        after = max(current, self.now_utc(reminder.due_at))
        next_due = self._next_occurrence(reminder, after)
        return await self.reminders.reschedule(reminder_id, owner_id, next_due)

    async def cancel(self, reminder_id: int, owner_id: int) -> bool:
        return await self.reminders.set_status(reminder_id, owner_id, "cancelled")

    async def snooze(
        self, reminder_id: int, owner_id: int, minutes: int = 10, now: datetime | None = None
    ) -> bool:
        due_at = self.now_utc(now) + timedelta(minutes=minutes)
        return await self.reminders.snooze(reminder_id, owner_id, due_at)

    async def claim_due(
        self, now: datetime | None = None, limit: int = 20
    ) -> list[Reminder]:
        return await self.reminders.claim_due(self.now_utc(now), limit)
