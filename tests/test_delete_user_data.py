"""Test DeleteUserData dengan repository palsu (tanpa database)."""

import unittest

from app.application.use_cases.delete_user_data import DeleteUserData
from tests.fakes import FakeConversationRepository


class StubUserDataRepository:
    def __init__(self, counts: dict[str, int]) -> None:
        self.counts = counts
        self.calls: list[int] = []

    async def delete_user_data(self, user_id: int) -> dict[str, int]:
        self.calls.append(user_id)
        return self.counts


class TestDeleteUserData(unittest.IsolatedAsyncioTestCase):
    async def test_execute_delegates_and_returns_counts(self) -> None:
        stub = StubUserDataRepository(
            {"group_messages": 3, "messages": 5, "user_preferences": 1, "users": 1}
        )
        use_case = DeleteUserData(stub)

        counts = await use_case.execute(42)

        self.assertEqual(stub.calls, [42])
        self.assertEqual(counts["messages"], 5)
        self.assertEqual(counts["users"], 1)

    async def test_invalid_user_id_is_rejected(self) -> None:
        stub = StubUserDataRepository({})
        use_case = DeleteUserData(stub)

        for user_id in (0, -1):
            with self.subTest(user_id=user_id):
                with self.assertRaisesRegex(ValueError, "tidak valid"):
                    await use_case.execute(user_id)
        self.assertEqual(stub.calls, [])

    async def test_fake_repository_removes_only_that_users_rows(self) -> None:
        conversations = FakeConversationRepository(
            stored_messages=[
                {"telegram_user_id": 42, "content": "milik 42"},
                {"telegram_user_id": 43, "content": "milik 43"},
            ],
            stored_group_messages=[
                {"telegram_user_id": 42, "sent_at": None, "content": "grup 42"},
            ],
        )
        use_case = DeleteUserData(conversations)

        counts = await use_case.execute(42)

        self.assertEqual(conversations.deleted_user_ids, [42])
        self.assertEqual(counts["messages"], 1)
        self.assertEqual(counts["group_messages"], 1)
        self.assertEqual(
            [item["content"] for item in conversations.stored_messages],
            ["milik 43"],
        )
        self.assertEqual(conversations.stored_group_messages, [])


if __name__ == "__main__":
    unittest.main()
