"""Test offline ManageReminders: parsing waktu, kepemilikan, claim jatuh tempo."""

import unittest
from datetime import datetime, timedelta, timezone

from app.application.use_cases.manage_reminders import (
    ManageReminders,
    parse_due_prefix,
)
from app.domain.timezones import resolve_timezone
from tests.fakes import FakeReminderRepository

WIB = resolve_timezone("Asia/Jakarta")
# 30 Desember 2026, 09:00 WIB.
NOW_UTC = datetime(2026, 12, 30, 2, 0, tzinfo=timezone.utc)
NOW_LOCAL = NOW_UTC.astimezone(WIB)


class TestParseDuePrefix(unittest.TestCase):
    def test_duration_minutes(self) -> None:
        due, title = parse_due_prefix("30m minum air", NOW_LOCAL)
        self.assertEqual(due, NOW_UTC + timedelta(minutes=30))
        self.assertEqual(title, "minum air")

    def test_duration_jam_lagi(self) -> None:
        due, title = parse_due_prefix("1 jam lagi telepon ibu", NOW_LOCAL)
        self.assertEqual(due, NOW_UTC + timedelta(hours=1))
        self.assertEqual(title, "telepon ibu")

    def test_besok_jam(self) -> None:
        due, title = parse_due_prefix("besok 09:00 rapat tim", NOW_LOCAL)
        self.assertEqual(due, datetime(2026, 12, 31, 2, 0, tzinfo=timezone.utc))
        self.assertEqual(title, "rapat tim")

    def test_hari_ini_malam(self) -> None:
        due, title = parse_due_prefix("hari ini 19:00 jemput adik", NOW_LOCAL)
        self.assertEqual(due, datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(title, "jemput adik")

    def test_explicit_date_pagi(self) -> None:
        due, title = parse_due_prefix("31-12-2026 9 pagi ujian", NOW_LOCAL)
        self.assertEqual(due, datetime(2026, 12, 31, 2, 0, tzinfo=timezone.utc))
        self.assertEqual(title, "ujian")

    def test_time_only_rolls_to_tomorrow_when_past(self) -> None:
        due, remainder = parse_due_prefix("07:00 salat subuh", NOW_LOCAL)
        self.assertEqual(due, datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(remainder, "salat subuh")

    def test_time_only_full_expression_has_empty_remainder(self) -> None:
        _due, remainder = parse_due_prefix("besok 09:00", NOW_LOCAL)
        self.assertEqual(remainder, "")

    def test_past_explicit_time_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_due_prefix("hari ini 07:00 sudah lewat", NOW_LOCAL)

    def test_unknown_time_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_due_prefix("kapan saja nanti", NOW_LOCAL)


class TestManageReminders(unittest.IsolatedAsyncioTestCase):
    def make_manage(self) -> tuple[ManageReminders, FakeReminderRepository]:
        repo = FakeReminderRepository()
        return ManageReminders(repo, WIB), repo

    async def test_create_from_command_and_quick_due(self) -> None:
        manage, _repo = self.make_manage()
        reminder = await manage.create_from_command(
            owner_id=111, chat_id=111, thread_id=0,
            args="besok 09:00 rapat", now=NOW_UTC,
        )
        self.assertEqual(reminder.due_at, datetime(2026, 12, 31, 2, 0, tzinfo=timezone.utc))
        self.assertEqual(
            manage.quick_due("tomorrow9", NOW_UTC),
            datetime(2026, 12, 31, 2, 0, tzinfo=timezone.utc),
        )
        evening = datetime(2026, 12, 30, 13, 0, tzinfo=timezone.utc)  # 20:00 WIB
        self.assertEqual(
            manage.quick_due("today19", evening),
            datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc),
        )

    async def test_command_without_title_rejected(self) -> None:
        manage, _repo = self.make_manage()
        with self.assertRaises(ValueError):
            await manage.create_from_command(
                owner_id=111, chat_id=111, thread_id=0, args="besok 09:00", now=NOW_UTC
            )

    async def test_complete_only_owner(self) -> None:
        manage, repo = self.make_manage()
        reminder = await manage.create(
            owner_id=111, chat_id=111, thread_id=0, title="rapat",
            due_at=NOW_UTC + timedelta(hours=1), now=NOW_UTC,
        )
        self.assertFalse(await manage.complete(reminder.id, owner_id=222))
        self.assertTrue(await manage.complete(reminder.id, owner_id=111))
        self.assertEqual(repo.reminders[0].status, "done")
        _active, total = await manage.list_active(
            owner_id=111, chat_id=111, thread_id=0
        )
        self.assertEqual(total, 0)

    async def test_claim_due_once_then_snooze(self) -> None:
        manage, repo = self.make_manage()
        reminder = await manage.create(
            owner_id=111, chat_id=111, thread_id=0, title="minum",
            due_at=NOW_UTC + timedelta(minutes=5), now=NOW_UTC,
        )
        later = NOW_UTC + timedelta(minutes=10)
        claimed = await manage.claim_due(now=later)
        self.assertEqual([item.id for item in claimed], [reminder.id])
        self.assertEqual(await manage.claim_due(now=later), [])
        self.assertEqual(repo.reminders[0].status, "sent")

        self.assertFalse(await manage.snooze(reminder.id, owner_id=222, now=later))
        self.assertTrue(await manage.snooze(reminder.id, owner_id=111, now=later))
        self.assertEqual(repo.reminders[0].status, "pending")
        self.assertEqual(
            repo.reminders[0].due_at, later + timedelta(minutes=10)
        )
        self.assertIsNone(repo.reminders[0].sent_at)

    async def test_far_future_rejected(self) -> None:
        manage, _repo = self.make_manage()
        with self.assertRaises(ValueError):
            await manage.create(
                owner_id=111, chat_id=111, thread_id=0, title="jauh",
                due_at=NOW_UTC + timedelta(days=400), now=NOW_UTC,
            )

    def test_resolve_timezone_fallbacks(self) -> None:
        self.assertEqual(WIB.utcoffset(datetime(2026, 12, 30)), timedelta(hours=7))
        with self.assertRaises(ValueError):
            resolve_timezone("Mars/Olympus")


if __name__ == "__main__":
    unittest.main()
