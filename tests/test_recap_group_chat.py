"""Test RecapGroupChat dan parser periode ``/rekap`` dengan fake in-memory."""

import unittest
from datetime import datetime, timedelta, timezone

from app.application.use_cases.recap_group_chat import (
    RecapGroupChat,
    parse_recap_days,
)
from app.domain.models import AICompletion
from tests.fakes import FakeAIResponder, FakeConversationRepository


def stored_group_message(
    text: str,
    *,
    chat_id: int = -555,
    days_ago: int = 0,
    name: str = "Penguji",
) -> dict[str, object]:
    return {
        "telegram_chat_id": chat_id,
        "telegram_user_id": 111,
        "telegram_message_id": 1000 + days_ago,
        "content": text,
        "sent_at": datetime.now(timezone.utc) - timedelta(days=days_ago),
        "name": name,
        "username": "penguji",
    }


class TestParseRecapDays(unittest.TestCase):
    def test_defaults_and_keywords(self) -> None:
        self.assertEqual(parse_recap_days(None), 1)
        self.assertEqual(parse_recap_days(""), 1)
        self.assertEqual(parse_recap_days("hari ini"), 1)
        self.assertEqual(parse_recap_days("24 jam"), 1)
        self.assertEqual(parse_recap_days("48 jam"), 2)

    def test_explicit_days(self) -> None:
        self.assertEqual(parse_recap_days("7"), 7)
        self.assertEqual(parse_recap_days("7 hari"), 7)
        self.assertEqual(parse_recap_days("30 hari terakhir"), 30)

    def test_clamps_to_90_days(self) -> None:
        self.assertEqual(parse_recap_days("365 hari"), 90)
        self.assertEqual(parse_recap_days("0 hari"), 1)

    def test_invalid_input_returns_none(self) -> None:
        self.assertIsNone(parse_recap_days("kemarin dong"))
        self.assertIsNone(parse_recap_days("-3 hari"))
        self.assertIsNone(parse_recap_days("tujuh hari"))


class TestRecapGroupChat(unittest.IsolatedAsyncioTestCase):
    async def test_returns_none_without_messages_in_period(self) -> None:
        conversations = FakeConversationRepository(
            stored_group_messages=[stored_group_message("halo grup", days_ago=3)]
        )
        ai = FakeAIResponder()
        recap = RecapGroupChat(conversations, ai)

        result = await recap.execute(chat_id=-555, days_back=1)

        self.assertIsNone(result)
        self.assertEqual(ai.calls, [])
        self.assertEqual(
            conversations.recap_calls,
            [{"chat_id": -555, "days_back": 1, "limit": 100}],
        )

    async def test_ignores_messages_from_other_groups(self) -> None:
        conversations = FakeConversationRepository(
            stored_group_messages=[
                stored_group_message("di grup ini"),
                stored_group_message("di grup lain", chat_id=-999),
            ]
        )
        ai = FakeAIResponder([AICompletion(text="Rekap grup ini.", tool_calls=[])])

        result = await RecapGroupChat(conversations, ai).execute(
            chat_id=-555, days_back=7
        )

        self.assertEqual(result, "Rekap grup ini.")
        prompt = ai.calls[0]["messages"][1]["content"]  # type: ignore[index]
        self.assertIn("di grup ini", prompt)
        self.assertNotIn("di grup lain", prompt)

    async def test_fallback_when_ai_returns_no_text(self) -> None:
        conversations = FakeConversationRepository(
            stored_group_messages=[stored_group_message("halo grup")]
        )
        ai = FakeAIResponder([AICompletion(text=None, tool_calls=[])])

        result = await RecapGroupChat(conversations, ai).execute(
            chat_id=-555, days_back=1
        )

        self.assertEqual(result, "Maaf, rekap belum bisa dibuat.")


if __name__ == "__main__":
    unittest.main()
