"""Command pertanyaan: /ask, /search, /transcribe, dan pesan masuk biasa."""

import re

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.send_menu import send_menu


def register_question_commands(router: Router, context: TelegramMessageContext) -> None:
    @router.message(Command("ask"))
    async def ask_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        await context.acknowledge(message, bot)
        await context.archive_group_message(message)
        await context.process(message, command.args or "", bot, react_first=False)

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
            await context.process(message, message.text, bot)
            return
        if not await context.allowed_here(message):
            return
        me = await bot.get_me()
        if not me.username:
            await context.archive_group_message(message)
            return
        pattern = re.compile(rf"@{re.escape(me.username)}\b", re.IGNORECASE)
        if not pattern.search(message.text):
            await context.archive_group_message(message)
            return
        await context.acknowledge(message, bot)
        await context.archive_group_message(message)
        prompt = pattern.sub("", message.text).strip()
        if re.fullmatch(r"(?:/menu(?:@\w+)?|menu)", prompt, re.IGNORECASE):
            await send_menu(message, bot, context, react_first=False)
            return
        await context.process(message, prompt, bot, react_first=False)
