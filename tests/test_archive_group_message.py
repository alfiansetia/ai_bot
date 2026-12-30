"""Test ArchiveGroupMessage dengan repository palsu (tanpa database)."""

import unittest

from app.application.use_cases.archive_group_message import ArchiveGroupMessage
from tests.fakes import FakeConversationRepository, make_question


class TestArchiveGroupMessage(unittest.IsolatedAsyncioTestCase):
    async def test_execute_delegates_question_to_repository(self) -> None:
        conversations = FakeConversationRepository()
        use_case = ArchiveGroupMessage(conversations)
        question = make_question("pesan grup biasa", chat_id=-100123)

        await use_case.execute(question)

        self.assertEqual(conversations.saved_group_messages, [question])


if __name__ == "__main__":
    unittest.main()
