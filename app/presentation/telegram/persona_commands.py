"""Command /persona."""

import html

from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.presentation.telegram.message_context import TelegramMessageContext


def register_persona_commands(router: Router, context: TelegramMessageContext) -> None:
    manage_persona = context.manage_persona

    @router.message(Command("persona"))
    async def persona_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        await context.acknowledge(message, bot)
        args = (command.args or "").strip()
        if not args:
            current_persona = await manage_persona.get(message.from_user.id)
            if current_persona:
                response = (
                    f"Persona kamu: <i>{html.escape(current_persona)}</i>\n"
                    "Ubah dengan <code>/persona gaya baru</code> atau hapus dengan "
                    "<code>/persona reset</code>."
                )
            else:
                response = (
                    "Belum ada persona khusus. Contoh: "
                    "<code>/persona jelaskan dengan sabar dan pakai contoh sederhana</code>."
                )
            await message.reply(response)
            return
        if args.casefold() == "reset":
            await manage_persona.set(message.from_user.id, None)
            await message.reply(
                "Persona pribadi dihapus; saya kembali ke gaya default.",
            )
            return
        try:
            saved = await manage_persona.set(message.from_user.id, args)
        except ValueError as error:
            await message.reply(html.escape(str(error)))
            return
        await message.reply(
            f"Persona pribadi disimpan: <i>{html.escape(saved or '')}</i>",
        )
