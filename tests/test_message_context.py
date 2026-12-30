"""Test TelegramMessageContext dengan pesan palsu (tanpa Telegram/DB).

Dilewati bila aiogram belum terpasang, karena modul konteks
mengimpor enum aiogram.
"""

import importlib.util
import unittest
from types import SimpleNamespace

HAS_AIOGRAM = importlib.util.find_spec("aiogram") is not None

if HAS_AIOGRAM:
    from aiogram.enums import ChatType

    from app.presentation.telegram.message_context import TelegramMessageContext
else:  # pragma: no cover - hanya untuk registrasi skip di bawah
    ChatType = None  # type: ignore[assignment]
    TelegramMessageContext = None  # type: ignore[assignment]

from tests.fakes import FakeChatAccessRepository

ADMIN_ID = 999


def make_message(
    *,
    chat_type,
    chat_id: int = 111,
    user_id: int | None = 111,
    thread_id: int | None = None,
    title: str | None = None,
):
    from_user = None
    if user_id is not None:
        from_user = SimpleNamespace(
            id=user_id,
            username="penguji",
            first_name="Penguji",
            last_name="Hebat",
            language_code="id",
        )
    return SimpleNamespace(
        chat=SimpleNamespace(id=chat_id, type=chat_type, title=title),
        from_user=from_user,
        message_thread_id=thread_id,
        message_id=55,
        text="halo",
    )


def make_context(chat_access: FakeChatAccessRepository) -> "TelegramMessageContext":
    return TelegramMessageContext(chat_access=chat_access, admin_ids={ADMIN_ID})


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestMakeQuestion(unittest.TestCase):
    def test_private_non_admin_question(self) -> None:
        context = make_context(FakeChatAccessRepository())
        message = make_message(chat_type=ChatType.PRIVATE, user_id=222)

        question = context.make_question(message, "  halo bot  ")

        self.assertIsNotNone(question)
        assert question is not None
        self.assertEqual(question.chat_id, 111)
        self.assertEqual(question.thread_id, 0)  # tanpa topic forum
        self.assertEqual(question.telegram_message_id, 55)
        self.assertEqual(question.text, "halo bot")
        self.assertEqual(question.user.user_id, 222)
        self.assertEqual(question.user.username, "penguji")
        self.assertTrue(question.allow_history_search)  # private selalu boleh
        self.assertFalse(question.is_admin)
        self.assertFalse(question.force_web_search)

    def test_group_non_admin_has_no_history_search(self) -> None:
        context = make_context(FakeChatAccessRepository())
        message = make_message(
            chat_type=ChatType.GROUP, chat_id=-100, user_id=333, thread_id=77
        )

        question = context.make_question(message, "apa kabar?", force_web_search=True)

        assert question is not None
        self.assertEqual(question.thread_id, 77)
        self.assertFalse(question.allow_history_search)
        self.assertFalse(question.is_admin)
        self.assertTrue(question.force_web_search)

    def test_group_admin_is_marked_admin(self) -> None:
        context = make_context(FakeChatAccessRepository())
        message = make_message(
            chat_type=ChatType.SUPERGROUP, chat_id=-100, user_id=ADMIN_ID
        )

        question = context.make_question(message, "rekap dong")

        assert question is not None
        self.assertTrue(question.is_admin)
        self.assertTrue(question.allow_history_search)

    def test_empty_prompt_returns_none(self) -> None:
        context = make_context(FakeChatAccessRepository())
        message = make_message(chat_type=ChatType.PRIVATE)
        self.assertIsNone(context.make_question(message, "   "))

    def test_missing_user_returns_none(self) -> None:
        context = make_context(FakeChatAccessRepository())
        message = make_message(chat_type=ChatType.PRIVATE, user_id=None)
        self.assertIsNone(context.make_question(message, "halo"))


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestAllowedHere(unittest.IsolatedAsyncioTestCase):
    async def test_private_admin_bypasses_repository(self) -> None:
        chat_access = FakeChatAccessRepository()
        context = make_context(chat_access)
        message = make_message(
            chat_type=ChatType.PRIVATE, chat_id=ADMIN_ID, user_id=ADMIN_ID
        )

        self.assertTrue(await context.allowed_here(message))
        self.assertEqual(chat_access.is_allowed_calls, [])

    async def test_private_whitelisted_user(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        context = make_context(chat_access)
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=222, user_id=222)

        self.assertTrue(await context.allowed_here(message))
        self.assertEqual(chat_access.is_allowed_calls, [(222, "private")])

    async def test_private_stranger_is_denied(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        context = make_context(chat_access)
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=333, user_id=333)

        self.assertFalse(await context.allowed_here(message))

    async def test_private_without_user_is_denied(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_private_ids={111})
        context = make_context(chat_access)
        message = make_message(chat_type=ChatType.PRIVATE, user_id=None)

        self.assertFalse(await context.allowed_here(message))
        self.assertEqual(chat_access.is_allowed_calls, [])

    async def test_enabled_group_is_allowed_and_observed(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_group_ids={-100})
        context = make_context(chat_access)
        message = make_message(
            chat_type=ChatType.GROUP,
            chat_id=-100,
            user_id=333,
            title="Grup Uji",
        )

        self.assertTrue(await context.allowed_here(message))
        self.assertEqual(chat_access.observed_groups, [(-100, "Grup Uji")])

    async def test_disabled_group_is_denied(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_group_ids={-100})
        context = make_context(chat_access)
        message = make_message(
            chat_type=ChatType.SUPERGROUP, chat_id=-200, user_id=333, title="Lain"
        )

        self.assertFalse(await context.allowed_here(message))

    async def test_channel_is_always_denied(self) -> None:
        chat_access = FakeChatAccessRepository(
            allowed_private_ids={111}, allowed_group_ids={-100}
        )
        context = make_context(chat_access)
        message = make_message(chat_type=ChatType.CHANNEL, chat_id=-100, user_id=333)

        self.assertFalse(await context.allowed_here(message))
        self.assertEqual(chat_access.observed_groups, [])


if __name__ == "__main__":
    unittest.main()
