"""Test offline ComposeReminderMessage: persona diteruskan, konteks lengkap."""

import unittest
from datetime import datetime, timedelta, timezone

from app.application.use_cases.compose_reminder_message import ComposeReminderMessage
from app.application.use_cases.manage_reminders import ManageReminders
from app.domain.models import AICompletion, Recurrence
from tests.fakes import (
    FakeAIResponder,
    FakeReminderRepository,
    FakeUserPreferencesRepository,
)

BASE = datetime(2026, 12, 30, 2, 0, tzinfo=timezone.utc)


class TestComposeReminderMessage(unittest.IsolatedAsyncioTestCase):
    async def make_reminder(self, manage: ManageReminders):
        return await manage.create(
            owner_id=111,
            chat_id=111,
            thread_id=0,
            title="makan siang",
            due_at=BASE + timedelta(hours=3),
            recurrence=Recurrence(kind="daily", local_time="12:00"),
            now=BASE,
        )

    async def test_persona_and_context_reach_ai(self) -> None:
        repo = FakeReminderRepository()
        manage = ManageReminders(repo, timezone.utc)
        prefs = FakeUserPreferencesRepository({111: "santai dan singkat"})
        ai = FakeAIResponder(
            [AICompletion(text="  Yuk makan siang dulu! ", tool_calls=[])]
        )
        compose = ComposeReminderMessage(ai, prefs, manage, "prompt khusus")
        reminder = await self.make_reminder(manage)

        text = await compose.execute(reminder)

        self.assertEqual(text, "Yuk makan siang dulu!")
        call = ai.calls[-1]
        self.assertEqual(call["persona"], "santai dan singkat")
        messages = call["messages"]
        self.assertEqual(messages[0]["content"], "prompt khusus")
        self.assertIn("makan siang", messages[1]["content"])
        self.assertIn("tiap hari", messages[1]["content"])

    async def test_empty_ai_text_raises_for_fallback(self) -> None:
        repo = FakeReminderRepository()
        manage = ManageReminders(repo, timezone.utc)
        prefs = FakeUserPreferencesRepository()
        ai = FakeAIResponder([AICompletion(text=None, tool_calls=[])])
        compose = ComposeReminderMessage(ai, prefs, manage, "prompt khusus")
        reminder = await self.make_reminder(manage)

        with self.assertRaises(ValueError):
            await compose.execute(reminder)


if __name__ == "__main__":
    unittest.main()
