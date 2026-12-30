"""Test CleanupExpiredData dengan repository palsu (tanpa database)."""

import unittest
from datetime import datetime, timedelta, timezone

from app.application.use_cases.cleanup_expired_data import CleanupExpiredData
from tests.fakes import FakeConversationRepository


def days_ago(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


class TestCleanupExpiredData(unittest.IsolatedAsyncioTestCase):
    async def test_deletes_only_expired_rows(self) -> None:
        conversations = FakeConversationRepository(
            stored_messages=[
                {
                    "conversation_id": 1,
                    "created_at": days_ago(100),
                    "content": "lama",
                },
                {"created_at": days_ago(1), "content": "baru"},
            ],
            stored_group_messages=[
                {"sent_at": days_ago(100), "content": "lama"},
                {"sent_at": days_ago(2), "content": "baru"},
            ],
            stored_conversations=[
                {"id": 1, "created_at": days_ago(100), "has_messages": False},
                {"id": 2, "created_at": days_ago(100), "has_messages": True},
                {"id": 3, "created_at": days_ago(1), "has_messages": False},
            ],
            context_summaries={1: ("ringkasan lama", 9)},
        )
        use_case = CleanupExpiredData(conversations)

        counts = await use_case.execute(30)

        self.assertEqual(
            counts,
            {
                "context_summaries": 1,
                "messages": 1,
                "group_messages": 1,
                "conversations": 1,
            },
        )
        self.assertEqual(conversations.delete_old_calls, [30])
        self.assertEqual(
            [item["content"] for item in conversations.stored_messages], ["baru"]
        )
        self.assertEqual(
            [item["content"] for item in conversations.stored_group_messages],
            ["baru"],
        )
        self.assertEqual(
            [item["id"] for item in conversations.stored_conversations], [2, 3]
        )
        self.assertEqual(conversations.context_summaries[1], (None, 0))

    async def test_non_positive_retention_is_rejected(self) -> None:
        conversations = FakeConversationRepository()
        use_case = CleanupExpiredData(conversations)

        for retention_days in (0, -1):
            with self.subTest(retention_days=retention_days):
                with self.assertRaisesRegex(ValueError, "minimal 1 hari"):
                    await use_case.execute(retention_days)
        self.assertEqual(conversations.delete_old_calls, [])


if __name__ == "__main__":
    unittest.main()
