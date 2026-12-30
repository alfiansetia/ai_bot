"""Keyboard inline hub menu (callback ditangani misc/persona/reminder)."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def build_menu_keyboard(*, is_admin: bool = False) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="📅 Reminder", callback_data="reminder:panel"),
            InlineKeyboardButton(text="🎭 Persona", callback_data="persona:panel"),
        ],
        [
            InlineKeyboardButton(text="💬 Chat", callback_data="menu:sec:chat"),
            InlineKeyboardButton(text="🔍 Search", callback_data="menu:sec:search"),
        ],
        [
            InlineKeyboardButton(text="📋 Rekap", callback_data="menu:sec:rekap"),
            InlineKeyboardButton(text="🎤 Voice", callback_data="menu:sec:voice"),
        ],
    ]
    if is_admin:
        rows.append(
            [InlineKeyboardButton(text="👥 Akses admin", callback_data="menu:sec:akses")]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_section_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Menu", callback_data="menu:home")]
        ]
    )
