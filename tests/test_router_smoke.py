"""Smoke test registrasi router dengan dependensi palsu.

Hanya memeriksa bahwa ``create_router`` berhasil merakit semua handler;
tidak ada update yang di-feed dan tidak ada pesan yang dikirim.
Dilewati bila aiogram belum terpasang.
"""

import importlib.util
import unittest
from datetime import datetime, timezone

HAS_AIOGRAM = importlib.util.find_spec("aiogram") is not None

if HAS_AIOGRAM:
    from aiogram.types import CallbackQuery, Chat, Message, User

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


def make_router():
    conversations = FakeConversationRepository()
    preferences = FakeUserPreferencesRepository()
    return create_router(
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


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestCreateRouterSmoke(unittest.TestCase):
    def test_router_registers_message_and_callback_handlers(self) -> None:
        router = make_router()

        self.assertEqual(
            set(router.resolve_used_update_types()), {"message", "callback_query"}
        )
        self.assertGreaterEqual(len(router.message.handlers), 13)
        self.assertGreaterEqual(len(router.callback_query.handlers), 1)


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestCallbackRouting(unittest.IsolatedAsyncioTestCase):
    """Regresi: callback /users tidak boleh menelan tombol menu lain."""

    def make_query(self, data: str) -> CallbackQuery:
        now = datetime.now(timezone.utc)
        chat = Chat(id=999, type="private")
        bot_user = User(id=111, is_bot=True, first_name="Bot")
        message = Message(
            message_id=10, date=now, chat=chat, from_user=bot_user, text="menu"
        )
        return CallbackQuery(
            id="1",
            from_user=User(id=999, is_bot=False, first_name="Admin"),
            chat=chat,
            chat_instance="instance",
            date=now,
            message=message,
            data=data,
        )

    async def first_matching_handler(self, router, query: CallbackQuery) -> str | None:
        for handler in router.callback_query.handlers:
            result = await handler.check(query)
            matched = result[0] if isinstance(result, tuple) else bool(result)
            if matched:
                return handler.callback.__name__
        return None

    async def test_each_callback_prefix_routes_to_its_handler(self) -> None:
        router = make_router()
        expected = {
            "menu:home": "menu_home_callback",
            "menu:sec:chat": "menu_section_callback",
            "persona:panel": "persona_callback",
            "reminder:panel": "reminder_callback",
            "users:page:0": "users_callback",
        }
        for data, handler_name in expected.items():
            with self.subTest(data=data):
                matched = await self.first_matching_handler(
                    router, self.make_query(data)
                )
                self.assertEqual(matched, handler_name)


if __name__ == "__main__":
    unittest.main()
