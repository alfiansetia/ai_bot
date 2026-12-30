"""Pengiriman menu bot ke chat."""

from aiogram import Bot
from aiogram.types import Message

from app.presentation.telegram.menu import build_menu
from app.presentation.telegram.menu_keyboards import build_menu_keyboard
from app.presentation.telegram.message_context import TelegramMessageContext


async def send_menu(
    message: Message,
    bot: Bot,
    context: TelegramMessageContext,
    *,
    include_welcome: bool = False,
    react_first: bool = True,
    welcome_prefix: str = "",
) -> None:
    if react_first:
        await context.acknowledge(message, bot)
    display_name = message.from_user.full_name if message.from_user else "teman"
    is_admin = bool(
        message.from_user and message.from_user.id in context.admin_ids
    )
    menu = build_menu(
        display_name,
        include_welcome=include_welcome,
        welcome_prefix=welcome_prefix,
    )
    await message.reply(
        menu,
        reply_markup=build_menu_keyboard(is_admin=is_admin),
        parse_mode="HTML",
    )
