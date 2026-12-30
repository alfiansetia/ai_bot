"""Command umum: /menu."""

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
