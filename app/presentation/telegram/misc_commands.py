"""Command umum: /menu, /deletedata."""

from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.send_menu import send_menu


def register_misc_commands(router: Router, context: TelegramMessageContext) -> None:
    @router.message(Command("menu"))
    async def menu_command(message: Message, bot: Bot) -> None:
        if message.from_user is None:
            return
        if not await context.allowed_here(message):
            return
        await send_menu(message, bot, context)

    @router.message(Command("deletedata"))
    async def delete_data_command(message: Message, bot: Bot) -> None:
        if message.from_user is None:
            return
        if message.from_user.id not in context.admin_ids:
            await message.reply(
                "Perintah <code>/deletedata</code> hanya untuk admin bot.",
                parse_mode="HTML",
            )
            return
        if not await context.allowed_here(message):
            return
        await context.acknowledge(message, bot)
        counts = await context.delete_user_data.execute(message.from_user.id)
        await message.reply(
            "Data kamu sudah dihapus dari bot: "
            f"{counts.get('messages', 0)} pesan riwayat, "
            f"{counts.get('group_messages', 0)} pesan grup tercatat, "
            f"{counts.get('conversation_summaries', 0)} ringkasan konteks, "
            f"{counts.get('user_preferences', 0)} preferensi persona, dan "
            f"{counts.get('users', 0)} profil pengguna. "
            "Akses chat yang sudah diberikan tidak ikut dicabut."
        )
