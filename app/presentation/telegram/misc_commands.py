"""Command umum: /menu, /deletedata, dan callback hub menu."""

import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.presentation.telegram.callbacks import safe_edit
from app.presentation.telegram.menu import MENU_SECTIONS, build_menu, build_section_text
from app.presentation.telegram.menu_keyboards import (
    build_menu_keyboard,
    build_section_keyboard,
)
from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.send_menu import send_menu

logger = logging.getLogger(__name__)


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
            f"{counts.get('user_preferences', 0)} preferensi persona, "
            f"{counts.get('reminders', 0)} pengingat, dan "
            f"{counts.get('users', 0)} profil pengguna. "
            "Akses chat yang sudah diberikan tidak ikut dicabut."
        )

    @router.callback_query(F.data == "menu:home")
    async def menu_home_callback(query: CallbackQuery, bot: Bot) -> None:
        if not isinstance(query.message, Message):
            await query.answer("Pesan tidak ditemukan.", show_alert=True)
            return
        if not await context.allowed_for_actor(query.message.chat, query.from_user.id):
            await query.answer("Akses di chat ini belum aktif.", show_alert=True)
            return
        text = build_menu(query.from_user.full_name)
        await safe_edit(
            query,
            text,
            build_menu_keyboard(is_admin=query.from_user.id in context.admin_ids),
        )
        await query.answer()

    @router.callback_query(F.data.startswith("menu:sec:"))
    async def menu_section_callback(query: CallbackQuery, bot: Bot) -> None:
        if not isinstance(query.message, Message):
            await query.answer("Pesan tidak ditemukan.", show_alert=True)
            return
        if not await context.allowed_for_actor(query.message.chat, query.from_user.id):
            await query.answer("Akses di chat ini belum aktif.", show_alert=True)
            return
        section = (query.data or "").removeprefix("menu:sec:")
        if section not in MENU_SECTIONS:
            await query.answer("Bagian menu tidak dikenal.", show_alert=True)
            return
        if section == "akses" and query.from_user.id not in context.admin_ids:
            await query.answer("Bagian ini hanya untuk admin bot.", show_alert=True)
            return
        text = build_section_text(section)
        if text is None:
            await query.answer("Bagian menu tidak dikenal.", show_alert=True)
            return
        await safe_edit(query, text, build_section_keyboard())
        await query.answer()
