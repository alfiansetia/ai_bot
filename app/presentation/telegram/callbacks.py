"""Helper kecil callback Telegram yang dipakai beberapa modul command."""

import logging

from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

logger = logging.getLogger(__name__)


async def safe_edit(
    query: CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> bool:
    """Edit pesan callback di tempat; gagal (mis. teks sama) bukan error fatal."""
    if not isinstance(query.message, Message):
        return False
    try:
        await query.message.edit_text(
            text, reply_markup=keyboard, parse_mode="HTML"
        )
        return True
    except Exception:
        logger.info("Gagal mengedit pesan callback (mungkin teks tidak berubah)")
        return False
