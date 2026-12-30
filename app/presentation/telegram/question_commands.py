"""Command pertanyaan: /ask, /search, /transcribe, /rekap, dan pesan masuk biasa."""

import logging
import re

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.application.use_cases.recap_group_chat import parse_recap_days
from app.presentation.telegram.formatting import (
    build_reply_context_prompt,
    format_ai_response,
)
from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.send_menu import send_menu

logger = logging.getLogger(__name__)


def _replied_text(message: Message) -> str | None:
    replied = message.reply_to_message
    if replied is None:
        return None
    return replied.text or replied.caption


def register_question_commands(router: Router, context: TelegramMessageContext) -> None:
    @router.message(Command("ask"))
    async def ask_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        await context.acknowledge(message, bot)
        await context.archive_group_message(message)
        await context.process(
            message,
            build_reply_context_prompt(_replied_text(message), command.args or ""),
            bot,
            react_first=False,
        )

    @router.message(Command("search"))
    async def search_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None:
            return
        if not await context.allowed_here(message):
            return
        await context.acknowledge(message, bot)
        query = (command.args or "").strip()
        if not query:
            await message.reply(
                "Contoh: <code>/search berita teknologi terbaru</code>",
                parse_mode="HTML",
            )
            return
        await context.archive_group_message(message)
        await context.process(message, query, bot, force_web_search=True, react_first=False)

    @router.message(Command("transcribe"))
    async def transcribe_command(message: Message, bot: Bot) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        await context.acknowledge(message, bot)
        target = message.reply_to_message
        if target is None or target.voice is None:
            await message.reply(
                "Balas voice note dengan /transcribe untuk meminta transkripsi.",
            )
            return
        await context.transcribe_and_respond(message, target, bot)

    @router.message(Command("rekap"))
    async def recap_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        if message.from_user.id not in context.admin_ids:
            await message.reply(
                "Perintah <code>/rekap</code> hanya untuk admin bot.",
                parse_mode="HTML",
            )
            return
        if message.chat.type == ChatType.PRIVATE:
            await message.reply(
                "Perintah <code>/rekap</code> hanya bisa dipakai di grup.",
                parse_mode="HTML",
            )
            return
        if context.recap_group_chat is None:
            await message.reply("Maaf, rekap belum tersedia saat ini.")
            return
        days = parse_recap_days(command.args)
        if days is None:
            await message.reply(
                "Contoh: <code>/rekap</code> (sehari terakhir) atau "
                "<code>/rekap 7 hari</code>. Maksimal 90 hari.",
                parse_mode="HTML",
            )
            return
        if context.rate_limiter is not None and not context.rate_limiter.allow(
            (message.chat.id, message.from_user.id)
        ):
            await message.reply("Terlalu banyak permintaan. Coba lagi sebentar.")
            return
        await context.acknowledge(message, bot)
        try:
            recap = await context.recap_group_chat.execute(message.chat.id, days)
        except Exception:
            logger.exception("Gagal membuat rekap grup")
            await message.reply(
                "Maaf, rekap tidak berhasil dibuat. Coba lagi sebentar.",
            )
            return
        if recap is None:
            await message.reply(
                f"Tidak ada pesan grup tercatat dalam {days} hari terakhir.",
            )
            return
        label = "sehari terakhir" if days == 1 else f"{days} hari terakhir"
        await message.reply(
            f"<b>Rekap grup ({label})</b>\n\n{format_ai_response(recap)}",
            parse_mode="HTML",
        )

    @router.message()
    async def on_message(message: Message, bot: Bot) -> None:
        if message.from_user is None:
            return
        if message.voice is not None:
            if message.chat.type == ChatType.PRIVATE and await context.allowed_here(message):
                await context.acknowledge(message, bot)
                await context.transcribe_and_respond(message, message, bot)
            return
        if not message.text:
            return
        if message.chat.type == ChatType.PRIVATE:
            if not await context.allowed_here(message):
                return
            await context.process(
                message,
                build_reply_context_prompt(_replied_text(message), message.text),
                bot,
            )
            return
        if not await context.allowed_here(message):
            return
        me = await bot.get_me()
        if not me.username:
            await context.archive_group_message(message)
            return
        pattern = re.compile(rf"@{re.escape(me.username)}\b", re.IGNORECASE)
        # Reply ke pesan bot langsung diproses tanpa mention; isi pesan
        # yang dibalas ikut jadi konteks lewat build_reply_context_prompt.
        replied = message.reply_to_message
        is_reply_to_bot = (
            replied is not None
            and replied.from_user is not None
            and replied.from_user.id == me.id
            and not message.from_user.is_bot
        )
        if not pattern.search(message.text) and not is_reply_to_bot:
            await context.archive_group_message(message)
            return
        await context.acknowledge(message, bot)
        await context.archive_group_message(message)
        prompt = pattern.sub("", message.text).strip()
        if re.fullmatch(r"(?:/menu(?:@\w+)?|menu)", prompt, re.IGNORECASE):
            await send_menu(message, bot, context, react_first=False)
            return
        await context.process(
            message,
            build_reply_context_prompt(_replied_text(message), prompt),
            bot,
            react_first=False,
        )
