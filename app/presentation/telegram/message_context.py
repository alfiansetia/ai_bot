"""Konteks pesan Telegram: pembangunan IncomingQuestion, gerbang akses chat,
pengarsipan pesan grup, pemrosesan pertanyaan, dan transkripsi voice.

Dipisahkan dari closure router agar alur pemrosesan pesan dapat diuji
tanpa menjalankan handler Telegram.
"""

import html
import io
import logging
import random

from aiogram import Bot
from aiogram.enums import ChatType
from aiogram.types import Chat, Message, ReactionTypeEmoji

from app.application.ports import ChatAccessRepository
from app.application.rate_limit import SlidingWindowRateLimiter
from app.application.use_cases.archive_group_message import ArchiveGroupMessage
from app.application.use_cases.delete_user_data import DeleteUserData
from app.application.use_cases.manage_reminders import ManageReminders
from app.application.use_cases.manage_user_persona import ManageUserPersona
from app.application.use_cases.recap_group_chat import RecapGroupChat
from app.application.use_cases.respond_to_message import RespondToMessage
from app.application.use_cases.transcribe_voice_message import TranscribeVoiceMessage
from app.domain.models import IncomingQuestion, TelegramUserProfile
from app.presentation.telegram.formatting import format_ai_response
from app.presentation.telegram.pending_input import PendingInputStore

logger = logging.getLogger(__name__)
ACK_REACTIONS = ("👀", "🤔", "👍", "✅", "😄", "❤️", "🫡")


class TelegramMessageContext:
    def __init__(
        self,
        *,
        respond_to_message: RespondToMessage,
        archive_message: ArchiveGroupMessage,
        transcribe_voice: TranscribeVoiceMessage,
        manage_persona: ManageUserPersona,
        delete_user_data: DeleteUserData,
        chat_access: ChatAccessRepository,
        admin_ids: set[int],
        max_voice_bytes: int,
        rate_limiter: SlidingWindowRateLimiter | None = None,
        recap_group_chat: RecapGroupChat | None = None,
        manage_reminders: ManageReminders | None = None,
    ) -> None:
        self.respond_to_message = respond_to_message
        self.archive_message = archive_message
        self.transcribe_voice = transcribe_voice
        self.manage_persona = manage_persona
        self.delete_user_data = delete_user_data
        self.chat_access = chat_access
        self.admin_ids = admin_ids
        self.max_voice_bytes = max_voice_bytes
        self.rate_limiter = rate_limiter
        self.recap_group_chat = recap_group_chat
        self.manage_reminders = manage_reminders
        # Satu store untuk semua wizard ForceReply (persona + reminder).
        self.pending_inputs = PendingInputStore()

    def make_question(
        self,
        message: Message,
        prompt: str,
        force_web_search: bool = False,
    ) -> IncomingQuestion | None:
        if not prompt.strip() or message.from_user is None:
            return None
        user = message.from_user
        return IncomingQuestion(
            chat_id=message.chat.id,
            thread_id=message.message_thread_id or 0,
            telegram_message_id=message.message_id,
            user=TelegramUserProfile(
                user_id=user.id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
                language_code=user.language_code,
            ),
            text=prompt.strip(),
            allow_history_search=(
                message.chat.type == ChatType.PRIVATE or user.id in self.admin_ids
            ),
            is_admin=user.id in self.admin_ids,
            force_web_search=force_web_search,
        )

    async def allowed_here(self, message: Message) -> bool:
        if message.chat.type == ChatType.PRIVATE:
            return bool(
                message.from_user
                and (
                    message.from_user.id in self.admin_ids
                    or await self.chat_access.is_allowed(message.chat.id, "private")
                )
            )
        if message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
            return await self.chat_access.observe_group(
                message.chat.id, message.chat.title
            )
        return False

    async def allowed_for_actor(self, chat: Chat, user_id: int) -> bool:
        """Seperti allowed_here, tapi aktornya penekan tombol callback.

        ``query.message.from_user`` adalah bot itu sendiri, jadi cek
        berbasis pesan akan salah menilai superadmin (yang tidak selalu
        punya baris ``bot_chat_access``) sebagai tidak berhak di private.
        """
        if chat.type == ChatType.PRIVATE:
            return user_id in self.admin_ids or await self.chat_access.is_allowed(
                chat.id, "private"
            )
        if chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
            return await self.chat_access.observe_group(chat.id, chat.title)
        return False

    async def acknowledge(self, message: Message, bot: Bot) -> None:
        emoji = random.choice(ACK_REACTIONS)
        try:
            await bot.set_message_reaction(
                chat_id=message.chat.id,
                message_id=message.message_id,
                reaction=[ReactionTypeEmoji(emoji=emoji)],
            )
            return
        except Exception as error:
            if emoji == "👍":
                logger.warning(
                    "Telegram menolak reaction 👍 untuk message_id=%s (%s)",
                    message.message_id,
                    type(error).__name__,
                )
                return
            logger.info(
                "Reaction %s tidak tersedia untuk message_id=%s (%s); coba 👍",
                emoji,
                message.message_id,
                type(error).__name__,
            )
        try:
            await bot.set_message_reaction(
                chat_id=message.chat.id,
                message_id=message.message_id,
                reaction=[ReactionTypeEmoji(emoji="👍")],
            )
        except Exception as error:
            logger.warning(
                "Telegram menolak reaction untuk message_id=%s (%s)",
                message.message_id,
                type(error).__name__,
            )

    async def archive_group_message(
        self,
        message: Message,
        content: str | None = None,
    ) -> None:
        if (
            message.chat.type == ChatType.PRIVATE
            or message.from_user is None
            or message.from_user.is_bot
            or not (content or message.text)
        ):
            return
        question = self.make_question(message, content or message.text or "")
        if question is None:
            return
        try:
            await self.archive_message.execute(question)
        except Exception:
            logger.exception("Gagal mengarsipkan pesan grup")

    async def process(
        self,
        message: Message,
        prompt: str,
        bot: Bot,
        force_web_search: bool = False,
        react_first: bool = True,
    ) -> None:
        question = self.make_question(message, prompt, force_web_search)
        if question is None:
            return
        try:
            if not await self.allowed_here(message):
                return
            if self.rate_limiter is not None and not self.rate_limiter.allow(
                (message.chat.id, question.user.user_id)
            ):
                await message.reply("Terlalu banyak permintaan. Coba lagi sebentar.")
                return
            if react_first:
                await self.acknowledge(message, bot)
            answer = await self.respond_to_message.execute(question)
            await message.reply(
                format_ai_response(answer.text, answer.mentions),
                parse_mode="HTML",
            )
        except Exception:
            logger.exception("Gagal memproses pesan Telegram")
            try:
                await message.reply(
                    "Maaf, ada kendala saat memproses pesan. Coba lagi sebentar.",
                )
            except Exception:
                logger.exception("Gagal mengirim pesan error ke Telegram")

    async def transcribe_and_respond(
        self,
        message: Message,
        voice_message: Message,
        bot: Bot,
    ) -> None:
        voice = voice_message.voice
        if voice is None:
            await message.reply("Pesan yang dipilih bukan voice note.")
            return
        if voice.file_size is not None and voice.file_size > self.max_voice_bytes:
            await message.reply("Voice terlalu besar untuk diproses.")
            return
        try:
            buffer = io.BytesIO()
            await bot.download(voice.file_id, destination=buffer)
            audio_data = buffer.getvalue()
            if len(audio_data) > self.max_voice_bytes:
                await message.reply("Voice terlalu besar untuk diproses.")
                return
            transcript = await self.transcribe_voice.execute(audio_data)
            await message.reply(
                f"<b>Transkrip voice:</b>\n{html.escape(transcript[:3500])}",
                parse_mode="HTML",
            )
            await self.archive_group_message(voice_message, transcript)
            await self.process(message, transcript, bot, react_first=False)
        except Exception:
            logger.exception("Gagal mengunduh atau mentranskrip voice Telegram")
            await message.reply(
                "Maaf, voice tidak berhasil diproses. Coba kirim ulang atau gunakan teks.",
            )
