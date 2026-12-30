"""Smoke test registrasi router dengan dependensi palsu.

Hanya memeriksa bahwa ``create_router`` berhasil merakit semua handler;
tidak ada update yang di-feed dan tidak ada pesan yang dikirim.
Dilewati bila aiogram belum terpasang.
"""

import importlib.util
import unittest
from datetime import timezone

HAS_AIOGRAM = importlib.util.find_spec("aiogram") is not None

if HAS_AIOGRAM:
    from app.application.use_cases.archive_group_message import ArchiveGroupMessage
    from app.application.use_cases.delete_user_data import DeleteUserData
    from app.application.use_cases.manage_reminders import ManageReminders
    from app.application.use_cases.manage_user_persona import ManageUserPersona
    from app.application.use_cases.recap_group_chat import RecapGroupChat
    from app.application.use_cases.respond_to_message import RespondToMessage
    from app.application.use_cases.transcribe_voice_message import (
        TranscribeVoiceMessage,
    )
    from app.presentation.telegram.handlers import create_router
else:  # pragma: no cover - hanya untuk registrasi skip di bawah
    create_router = None  # type: ignore[assignment]
    DeleteUserData = None  # type: ignore[assignment]

from tests.fakes import (
    FakeAIResponder,
    FakeAudioTranscriber,
    FakeChatAccessRepository,
    FakeConversationRepository,
    FakeReminderRepository,
    FakeUserPreferencesRepository,
)


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestCreateRouterSmoke(unittest.TestCase):
    def test_router_registers_message_and_callback_handlers(self) -> None:
        conversations = FakeConversationRepository()
        preferences = FakeUserPreferencesRepository()
        router = create_router(
            RespondToMessage(
                conversations, FakeAIResponder(), preferences, context_limit=10
            ),
            ArchiveGroupMessage(conversations),
            TranscribeVoiceMessage(FakeAudioTranscriber()),
            ManageUserPersona(preferences),
            FakeChatAccessRepository(),
            DeleteUserData(conversations),
            RecapGroupChat(conversations, FakeAIResponder()),
            ManageReminders(FakeReminderRepository(), timezone.utc),
        )

        self.assertEqual(
            set(router.resolve_used_update_types()), {"message", "callback_query"}
        )
        self.assertGreaterEqual(len(router.message.handlers), 13)
        self.assertGreaterEqual(len(router.callback_query.handlers), 1)


if __name__ == "__main__":
    unittest.main()
