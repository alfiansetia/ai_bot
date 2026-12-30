"""Command /persona + panel interaktif (preset, custom via ForceReply, reset)."""

import html
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.presentation.telegram.callbacks import safe_edit
from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.pending_input import PendingInputFilter

logger = logging.getLogger(__name__)

PERSONA_PRESETS: dict[str, tuple[str, str]] = {
    "santai": ("😎 Santai", "Jawab santai dan singkat, tetap jelas."),
    "detail": ("📚 Sabar & detail", "Jelaskan dengan sabar dan detail, pakai contoh sederhana."),
    "formal": ("🤵 Formal", "Jawab formal dan rapi."),
    "lucu": ("😆 Lucu", "Jawab dengan gaya lucu tapi tetap membantu."),
}

CUSTOM_KIND = "persona_custom"


def build_persona_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    preset_buttons = [
        InlineKeyboardButton(text=label, callback_data=f"persona:preset:{key}")
        for key, (label, _text) in PERSONA_PRESETS.items()
    ]
    rows.append(preset_buttons[:2])
    rows.append(preset_buttons[2:])
    rows.append(
        [
            InlineKeyboardButton(text="✍️ Tulis sendiri", callback_data="persona:custom"),
            InlineKeyboardButton(text="🗑️ Reset", callback_data="persona:reset"),
        ]
    )
    rows.append([InlineKeyboardButton(text="⬅️ Menu", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_persona_text(current_persona: str | None) -> str:
    if current_persona:
        return (
            "<b>🎭 Persona kamu</b>\n"
            f"<i>{html.escape(current_persona)}</i>\n\n"
            "Pilih preset, tulis sendiri, atau tetap pakai "
            "<code>/persona gaya baru</code>."
        )
    return (
        "<b>🎭 Persona kamu</b>\n"
        "Belum ada persona khusus — saya pakai gaya default.\n\n"
        "Pilih preset di bawah, tulis sendiri, atau pakai "
        "<code>/persona jelaskan dengan sabar dan pakai contoh sederhana</code>."
    )


def register_persona_commands(router: Router, context: TelegramMessageContext) -> None:
    manage_persona = context.manage_persona

    async def render_panel(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
        current = await manage_persona.get(user_id)
        return build_persona_text(current), build_persona_keyboard()

    @router.message(Command("persona"))
    async def persona_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        await context.acknowledge(message, bot)
        args = (command.args or "").strip()
        if not args:
            text, keyboard = await render_panel(message.from_user.id)
            await message.reply(text, reply_markup=keyboard, parse_mode="HTML")
            return
        if args.casefold() == "reset":
            await manage_persona.set(message.from_user.id, None)
            await message.reply(
                "Persona pribadi dihapus; saya kembali ke gaya default.",
                reply_markup=build_persona_keyboard(),
                parse_mode="HTML",
            )
            return
        try:
            saved = await manage_persona.set(message.from_user.id, args)
        except ValueError as error:
            await message.reply(html.escape(str(error)))
            return
        await message.reply(
            f"Persona pribadi disimpan: <i>{html.escape(saved or '')}</i>",
            reply_markup=build_persona_keyboard(),
            parse_mode="HTML",
        )

    @router.message(PendingInputFilter(context.pending_inputs, {CUSTOM_KIND}))
    async def persona_custom_input(message: Message, bot: Bot) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        pending = context.pending_inputs.pop(message, {CUSTOM_KIND})
        if pending is None or not message.text:
            return
        try:
            saved = await manage_persona.set(message.from_user.id, message.text)
        except ValueError as error:
            await message.reply(html.escape(str(error)))
            return
        await message.reply(
            f"Persona pribadi disimpan: <i>{html.escape(saved or '')}</i>",
            reply_markup=build_persona_keyboard(),
            parse_mode="HTML",
        )

    @router.callback_query(F.data.startswith("persona:"))
    async def persona_callback(query: CallbackQuery, bot: Bot) -> None:
        if not isinstance(query.message, Message):
            await query.answer("Pesan tidak ditemukan.", show_alert=True)
            return
        if not await context.allowed_for_actor(query.message.chat, query.from_user.id):
            await query.answer("Akses di chat ini belum aktif.", show_alert=True)
            return
        parts = (query.data or "").split(":")
        action = parts[1] if len(parts) > 1 else ""
        user_id = query.from_user.id
        try:
            if action == "panel":
                text, keyboard = await render_panel(user_id)
                await safe_edit(query, text, keyboard)
                await query.answer()
            elif action == "preset" and len(parts) == 3 and parts[2] in PERSONA_PRESETS:
                _label, preset_text = PERSONA_PRESETS[parts[2]]
                await manage_persona.set(user_id, preset_text)
                text, keyboard = await render_panel(user_id)
                await safe_edit(query, text, keyboard)
                await query.answer("Persona disimpan.")
            elif action == "custom":
                sent = await query.message.reply(
                    "🎭 Ketik persona barumu sebagai balasan pesan ini, "
                    "misalnya: <i>jelaskan dengan sabar dan pakai contoh sederhana</i>.",
                    reply_markup=ForceReply(),
                    parse_mode="HTML",
                )
                context.pending_inputs.begin(
                    chat_id=query.message.chat.id,
                    user_id=user_id,
                    kind=CUSTOM_KIND,
                    prompt_message_id=sent.message_id,
                )
                await safe_edit(
                    query,
                    "✍️ Tulis persona barumu pada prompt di bawah — balas pesan prompt itu.",
                )
                await query.answer()
            elif action == "reset":
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [
                            InlineKeyboardButton(
                                text="🗑️ Ya, reset", callback_data="persona:reset_yes"
                            ),
                            InlineKeyboardButton(
                                text="Batal", callback_data="persona:panel"
                            ),
                        ]
                    ]
                )
                await safe_edit(query, "Yakin hapus persona pribadi?", keyboard)
                await query.answer()
            elif action == "reset_yes":
                await manage_persona.set(user_id, None)
                text, keyboard = await render_panel(user_id)
                await safe_edit(query, text, keyboard)
                await query.answer("Persona direset ke default.")
            else:
                await query.answer("Aksi tidak dikenal.", show_alert=True)
        except Exception:
            logger.exception("Callback persona gagal")
            await query.answer("Maaf, aksi persona gagal. Coba lagi.", show_alert=True)
