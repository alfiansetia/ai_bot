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
    from aiogram.types import Chat

    from app.application.rate_limit import SlidingWindowRateLimiter
    from app.application.use_cases.archive_group_message import ArchiveGroupMessage
    from app.application.use_cases.delete_user_data import DeleteUserData
    from app.application.use_cases.manage_user_persona import ManageUserPersona
    from app.application.use_cases.respond_to_message import RespondToMessage
    from app.application.use_cases.transcribe_voice_message import (
        TranscribeVoiceMessage,
    )
    from app.presentation.telegram.message_context import (
        ACK_REACTIONS,
        TelegramMessageContext,
    )
else:  # pragma: no cover - hanya untuk registrasi skip di bawah
    Chat = None  # type: ignore[assignment]
    ChatType = None  # type: ignore[assignment]
    TelegramMessageContext = None  # type: ignore[assignment]
    ACK_REACTIONS = ()  # type: ignore[assignment]
    ArchiveGroupMessage = None  # type: ignore[assignment]
    DeleteUserData = None  # type: ignore[assignment]
    SlidingWindowRateLimiter = None  # type: ignore[assignment]
    ManageUserPersona = None  # type: ignore[assignment]
    RespondToMessage = None  # type: ignore[assignment]
    TranscribeVoiceMessage = None  # type: ignore[assignment]

from app.domain.models import AICompletion
from tests.fakes import (
    FakeAIResponder,
    FakeAudioTranscriber,
    FakeChatAccessRepository,
    FakeConversationRepository,
    FakeUserPreferencesRepository,
)

ADMIN_ID = 999


class FakeMessage:
    """Message palsu dengan reply yang direkam; tidak ada jaringan."""

    def __init__(
        self,
        *,
        chat_type,
        chat_id: int = 111,
        user_id: int | None = 111,
        thread_id: int | None = None,
        title: str | None = None,
        text: str | None = "halo",
        voice=None,
        is_bot: bool = False,
    ) -> None:
        self.chat = SimpleNamespace(id=chat_id, type=chat_type, title=title)
        self.from_user = None
        if user_id is not None:
            self.from_user = SimpleNamespace(
                id=user_id,
                username="penguji",
                first_name="Penguji",
                last_name="Hebat",
                language_code="id",
                is_bot=is_bot,
            )
        self.message_thread_id = thread_id
        self.message_id = 55
        self.text = text
        self.voice = voice
        self.replies: list[tuple[str, dict[str, object]]] = []

    async def reply(self, text: str, **kwargs: object) -> "FakeMessage":
        self.replies.append((text, kwargs))
        return self


def make_message(**kwargs: object) -> FakeMessage:
    return FakeMessage(**kwargs)  # type: ignore[arg-type]


def make_context(
    chat_access: FakeChatAccessRepository | None = None,
    *,
    conversations: FakeConversationRepository | None = None,
    ai_responder=None,
    transcriber: FakeAudioTranscriber | None = None,
    max_voice_bytes: int = 20 * 1024 * 1024,
    rate_limiter=None,
) -> "TelegramMessageContext":
    conversations = conversations or FakeConversationRepository()
    preferences = FakeUserPreferencesRepository()
    return TelegramMessageContext(
        respond_to_message=RespondToMessage(
            conversations,
            ai_responder or FakeAIResponder(),
            preferences,
            context_limit=10,
        ),
        archive_message=ArchiveGroupMessage(conversations),
        transcribe_voice=TranscribeVoiceMessage(transcriber or FakeAudioTranscriber()),
        manage_persona=ManageUserPersona(preferences),
        delete_user_data=DeleteUserData(conversations),
        chat_access=chat_access or FakeChatAccessRepository(),
        admin_ids={ADMIN_ID},
        max_voice_bytes=max_voice_bytes,
        rate_limiter=rate_limiter,
    )


class FakeBot:
    """Bot palsu: reaction/download direkam, tidak ada panggilan jaringan."""

    def __init__(
        self,
        *,
        reaction_error: Exception | None = None,
        download_data: bytes = b"ogg-data",
        download_error: Exception | None = None,
    ) -> None:
        self._reaction_error = reaction_error
        self._download_data = download_data
        self._download_error = download_error
        self.reaction_calls: list[dict[str, object]] = []
        self.download_calls: list[tuple[str, object]] = []

    async def set_message_reaction(self, **kwargs: object) -> None:
        self.reaction_calls.append(kwargs)
        if self._reaction_error is not None:
            raise self._reaction_error

    async def download(self, file_id: str, destination=None) -> None:
        self.download_calls.append((file_id, destination))
        if self._download_error is not None:
            raise self._download_error
        if destination is not None:
            destination.write(self._download_data)


class RaisingResponder:
    async def complete(self, messages, tools, persona=None, is_admin=False, web_search=False):
        raise RuntimeError("provider sibuk")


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


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestAcknowledge(unittest.IsolatedAsyncioTestCase):
    async def test_success_sends_single_reaction(self) -> None:
        context = make_context()
        bot = FakeBot()
        message = make_message(chat_type=ChatType.PRIVATE)

        await context.acknowledge(message, bot)

        self.assertEqual(len(bot.reaction_calls), 1)
        call = bot.reaction_calls[0]
        self.assertEqual(call["chat_id"], 111)
        self.assertEqual(call["message_id"], 55)
        self.assertIn(call["reaction"][0].emoji, ACK_REACTIONS)

    async def test_rejected_reaction_does_not_raise(self) -> None:
        context = make_context()
        bot = FakeBot(reaction_error=RuntimeError("reaction ditolak"))
        message = make_message(chat_type=ChatType.PRIVATE)

        await context.acknowledge(message, bot)

        self.assertGreaterEqual(len(bot.reaction_calls), 1)


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestProcess(unittest.IsolatedAsyncioTestCase):
    async def test_allowed_private_replies_with_formatted_answer(self) -> None:
        conversations = FakeConversationRepository()
        ai = FakeAIResponder([AICompletion(text="**halo**", tool_calls=[])])
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        context = make_context(
            chat_access, conversations=conversations, ai_responder=ai
        )
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=222, user_id=222)
        bot = FakeBot()

        await context.process(message, "apa kabar?", bot)

        self.assertEqual(len(bot.reaction_calls), 1)
        self.assertEqual(message.replies, [("<b>halo</b>", {"parse_mode": "HTML"})])
        # Jawaban mentah yang disimpan ke repository.
        self.assertEqual(conversations.saved_assistant, [(42, "**halo**")])

    async def test_denied_private_sends_nothing(self) -> None:
        ai = FakeAIResponder()
        context = make_context(ai_responder=ai)
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=333, user_id=333)
        bot = FakeBot()

        await context.process(message, "apa kabar?", bot)

        self.assertEqual(message.replies, [])
        self.assertEqual(bot.reaction_calls, [])
        self.assertEqual(ai.calls, [])

    async def test_empty_prompt_sends_nothing(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        context = make_context(chat_access)
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=222, user_id=222)

        await context.process(message, "   ", FakeBot())

        self.assertEqual(message.replies, [])

    async def test_ai_failure_replies_with_error_message(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        context = make_context(chat_access, ai_responder=RaisingResponder())
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=222, user_id=222)

        await context.process(message, "apa kabar?", FakeBot())

        self.assertEqual(
            message.replies,
            [("Maaf, ada kendala saat memproses pesan. Coba lagi sebentar.", {})],
        )

    async def test_react_first_false_skips_reaction(self) -> None:
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        context = make_context(chat_access)
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=222, user_id=222)
        bot = FakeBot()

        await context.process(message, "apa kabar?", bot, react_first=False)

        self.assertEqual(bot.reaction_calls, [])
        self.assertEqual(len(message.replies), 1)

    async def test_rate_limit_blocks_excess_requests_before_ai(self) -> None:
        ai = FakeAIResponder()
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        limiter = SlidingWindowRateLimiter(2, 60.0, clock=lambda: 1000.0)
        context = make_context(
            chat_access, ai_responder=ai, rate_limiter=limiter
        )
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=222, user_id=222)
        bot = FakeBot()

        for _ in range(3):
            await context.process(message, "apa kabar?", bot, react_first=False)

        self.assertEqual(len(ai.calls), 2)
        self.assertEqual(
            message.replies[-1],
            ("Terlalu banyak permintaan. Coba lagi sebentar.", {}),
        )


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestArchiveGroupMessageFromContext(unittest.IsolatedAsyncioTestCase):
    async def test_group_text_is_archived(self) -> None:
        conversations = FakeConversationRepository()
        context = make_context(conversations=conversations)
        message = make_message(
            chat_type=ChatType.GROUP, chat_id=-100, user_id=333, text="pesan grup"
        )

        await context.archive_group_message(message)

        self.assertEqual(len(conversations.saved_group_messages), 1)
        saved = conversations.saved_group_messages[0]
        self.assertEqual(saved.text, "pesan grup")
        self.assertEqual(saved.chat_id, -100)

    async def test_private_message_is_not_archived(self) -> None:
        conversations = FakeConversationRepository()
        context = make_context(conversations=conversations)
        message = make_message(chat_type=ChatType.PRIVATE)

        await context.archive_group_message(message)

        self.assertEqual(conversations.saved_group_messages, [])

    async def test_bot_user_message_is_not_archived(self) -> None:
        conversations = FakeConversationRepository()
        context = make_context(conversations=conversations)
        message = make_message(
            chat_type=ChatType.GROUP, chat_id=-100, user_id=333, is_bot=True
        )

        await context.archive_group_message(message)

        self.assertEqual(conversations.saved_group_messages, [])

    async def test_content_override_is_archived(self) -> None:
        conversations = FakeConversationRepository()
        context = make_context(conversations=conversations)
        message = make_message(
            chat_type=ChatType.GROUP, chat_id=-100, user_id=333, text=None
        )

        await context.archive_group_message(message, "transkrip voice")

        self.assertEqual(len(conversations.saved_group_messages), 1)
        self.assertEqual(conversations.saved_group_messages[0].text, "transkrip voice")


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestTranscribeAndRespond(unittest.IsolatedAsyncioTestCase):
    def make_private_setup(self, **context_kwargs: object):
        chat_access = FakeChatAccessRepository(allowed_private_ids={222})
        transcriber = FakeAudioTranscriber("halo dari voice")
        context = make_context(
            chat_access, transcriber=transcriber, **context_kwargs
        )
        message = make_message(chat_type=ChatType.PRIVATE, chat_id=222, user_id=222)
        return context, transcriber, message

    def make_voice_message(self, *, file_size: int | None = 10) -> FakeMessage:
        return make_message(
            chat_type=ChatType.PRIVATE,
            chat_id=222,
            user_id=222,
            voice=SimpleNamespace(file_id="fid-1", file_size=file_size),
        )

    async def test_private_voice_is_transcribed_and_answered(self) -> None:
        context, transcriber, message = self.make_private_setup()
        bot = FakeBot(download_data=b"ogg-data")

        await context.transcribe_and_respond(message, self.make_voice_message(), bot)

        self.assertEqual(bot.download_calls[0][0], "fid-1")
        self.assertEqual(transcriber.calls[0]["audio_data"], b"ogg-data")
        self.assertEqual(
            message.replies,
            [
                ("<b>Transkrip voice:</b>\nhalo dari voice", {"parse_mode": "HTML"}),
                ("jawaban default", {"parse_mode": "HTML"}),
            ],
        )

    async def test_non_voice_message_is_rejected(self) -> None:
        context, transcriber, message = self.make_private_setup()
        voice_message = make_message(
            chat_type=ChatType.PRIVATE, chat_id=222, user_id=222, voice=None
        )

        await context.transcribe_and_respond(message, voice_message, FakeBot())

        self.assertEqual(
            message.replies, [("Pesan yang dipilih bukan voice note.", {})]
        )
        self.assertEqual(transcriber.calls, [])

    async def test_oversized_voice_is_rejected_before_download(self) -> None:
        context, transcriber, message = self.make_private_setup(max_voice_bytes=10)
        bot = FakeBot()

        await context.transcribe_and_respond(
            message, self.make_voice_message(file_size=999), bot
        )

        self.assertEqual(message.replies, [("Voice terlalu besar untuk diproses.", {})])
        self.assertEqual(bot.download_calls, [])
        self.assertEqual(transcriber.calls, [])

    async def test_download_failure_replies_with_error(self) -> None:
        context, transcriber, message = self.make_private_setup()
        bot = FakeBot(download_error=RuntimeError("gagal unduh"))

        await context.transcribe_and_respond(message, self.make_voice_message(), bot)

        self.assertEqual(
            message.replies,
            [
                (
                    "Maaf, voice tidak berhasil diproses. "
                    "Coba kirim ulang atau gunakan teks.",
                    {},
                )
            ],
        )
        self.assertEqual(transcriber.calls, [])


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestAllowedForActor(unittest.IsolatedAsyncioTestCase):
    """Regresi tombol menu: aktor callback adalah penekan, bukan bot."""

    async def test_superadmin_private_without_access_row_is_allowed(self) -> None:
        # Superadmin selalu boleh di private walau tidak ada baris
        # bot_chat_access; cek lama (berbasis pesan bot) menolaknya.
        context = make_context(FakeChatAccessRepository())
        chat = Chat(id=ADMIN_ID, type=ChatType.PRIVATE)

        self.assertTrue(await context.allowed_for_actor(chat, ADMIN_ID))

    async def test_allowed_and_stranger_private_users(self) -> None:
        context = make_context(
            FakeChatAccessRepository(allowed_private_ids={555})
        )

        self.assertTrue(
            await context.allowed_for_actor(Chat(id=555, type=ChatType.PRIVATE), 555)
        )
        self.assertFalse(
            await context.allowed_for_actor(Chat(id=123, type=ChatType.PRIVATE), 123)
        )

    async def test_group_access_follows_group_enablement(self) -> None:
        context = make_context(
            FakeChatAccessRepository(allowed_group_ids={-100})
        )

        self.assertTrue(
            await context.allowed_for_actor(Chat(id=-100, type=ChatType.GROUP), 123)
        )
        self.assertFalse(
            await context.allowed_for_actor(Chat(id=-200, type=ChatType.GROUP), 123)
        )


if __name__ == "__main__":
    unittest.main()
