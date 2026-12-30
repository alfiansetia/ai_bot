"""Command /remind, /reminder + wizard keyboard dan callback pengingat."""

import html
import logging
from dataclasses import asdict
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.application.use_cases.manage_reminders import (
    PAGE_SIZE,
    USAGE,
    ManageReminders,
    parse_reminder_expression,
)
from app.domain.models import Recurrence, Reminder
from app.presentation.telegram.callbacks import safe_edit
from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.pending_input import PendingInputFilter
from app.presentation.telegram.reminders_page import (
    build_due_keyboard,
    render_reminders_page,
)

logger = logging.getLogger(__name__)

DUE_KIND = "reminder_due"
TITLE_KIND = "reminder_title"


def build_fired_keyboard(
    reminder_id: int, *, recurring: bool = False
) -> InlineKeyboardMarkup:
    """Tombol pada pesan pengingat yang dikirim scheduler."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Selesai", callback_data=f"reminder:done:{reminder_id}:-1"
                ),
                InlineKeyboardButton(
                    text="⏰ Tunda 10m", callback_data=f"reminder:snooze:{reminder_id}:-1"
                ),
                InlineKeyboardButton(
                    text="🗑️ Berhenti" if recurring else "🗑️ Batal",
                    callback_data=f"reminder:cancel:{reminder_id}:-1",
                ),
            ]
        ]
    )


def build_fired_text(manage_reminders: ManageReminders, reminder: Reminder) -> str:
    """Template cadangan bila AI tidak tersedia/gagal menyusun pesan."""
    return (
        f'<a href="tg://user?id={reminder.owner_user_id}">⏰ Saatnya</a> '
        f"<b>{html.escape(reminder.title)}</b>\n"
        f"{html.escape(manage_reminders.format_due(reminder))}"
    )


def register_reminder_commands(router: Router, context: TelegramMessageContext) -> None:
    manage_reminders = context.manage_reminders
    store = context.pending_inputs

    def confirmation_keyboard() -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="📋 Lihat daftar", callback_data="reminder:list:0"
                    ),
                    InlineKeyboardButton(text="🏠 Menu", callback_data="menu:home"),
                ]
            ]
        )

    async def ask_due(message: Message, user_id: int) -> None:
        sent = await message.reply(
            "📅 Kapan mau diingatkan? Balas pesan ini dengan waktunya, "
            "misalnya <i>besok 09:00</i>, <i>tiap hari jam 12:00</i>, atau "
            "<i>tiap senin jumat 09:00</i>.",
            reply_markup=ForceReply(),
            parse_mode="HTML",
        )
        store.begin(
            chat_id=message.chat.id,
            user_id=user_id,
            kind=DUE_KIND,
            prompt_message_id=sent.message_id,
        )

    async def ask_title(
        message: Message,
        user_id: int,
        due_at: datetime,
        recurrence: Recurrence | None = None,
    ) -> None:
        assert manage_reminders is not None
        sent = await message.reply(
            f"📅 Isi pengingat untuk <b>{html.escape(manage_reminders.format_moment(due_at))}</b>? "
            "Balas pesan ini dengan isi pengingatnya.",
            reply_markup=ForceReply(),
            parse_mode="HTML",
        )
        store.begin(
            chat_id=message.chat.id,
            user_id=user_id,
            kind=TITLE_KIND,
            prompt_message_id=sent.message_id,
            payload={
                "due_at": due_at.isoformat(),
                "recurrence": asdict(recurrence) if recurrence else None,
            },
        )

    async def confirm_created(message: Message, reminder: Reminder) -> None:
        assert manage_reminders is not None
        recurrence_label = manage_reminders.format_recurrence(reminder)
        recurrence_line = (
            f"\n🔁 Berulang {html.escape(recurrence_label)}" if recurrence_label else ""
        )
        await message.reply(
            f"✅ Pengingat disimpan: <b>{html.escape(reminder.title)}</b>\n"
            f"🕐 {html.escape(manage_reminders.format_due(reminder))}{recurrence_line}",
            reply_markup=confirmation_keyboard(),
            parse_mode="HTML",
        )

    @router.message(Command("remind"))
    async def remind_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        if manage_reminders is None:
            await message.reply("Maaf, pengingat belum tersedia saat ini.")
            return
        await context.acknowledge(message, bot)
        args = (command.args or "").strip()
        if not args:
            await message.reply(
                "📅 Kapan mau diingatkan? Pilih cepat di bawah, atau ketik langsung: "
                + USAGE,
                reply_markup=build_due_keyboard(),
                parse_mode="HTML",
            )
            return
        try:
            reminder = await manage_reminders.create_from_command(
                owner_id=message.from_user.id,
                chat_id=message.chat.id,
                thread_id=message.message_thread_id or 0,
                args=args,
            )
        except ValueError as error:
            await message.reply(str(error), parse_mode="HTML")
            return
        await confirm_created(message, reminder)

    @router.message(Command("reminder", "tasks"))
    async def reminder_list_command(message: Message, bot: Bot) -> None:
        if message.from_user is None or not await context.allowed_here(message):
            return
        if manage_reminders is None:
            await message.reply("Maaf, pengingat belum tersedia saat ini.")
            return
        await context.acknowledge(message, bot)
        text, keyboard, _total = await render_reminders_page(
            manage_reminders,
            owner_id=message.from_user.id,
            chat_id=message.chat.id,
            thread_id=message.message_thread_id or 0,
            offset=0,
        )
        await message.reply(text, reply_markup=keyboard, parse_mode="HTML")

    @router.message(PendingInputFilter(store, {DUE_KIND, TITLE_KIND}))
    async def reminder_input(message: Message, bot: Bot) -> None:
        if message.from_user is None or manage_reminders is None:
            return
        if not await context.allowed_here(message):
            return
        pending = store.pop(message, {DUE_KIND, TITLE_KIND})
        if pending is None or not message.text:
            return
        user_id = message.from_user.id
        thread_id = message.message_thread_id or 0
        try:
            if pending.kind == DUE_KIND:
                now_local = manage_reminders.now_utc().astimezone(manage_reminders.tz)
                due_at, title, recurrence = parse_reminder_expression(
                    message.text, now_local
                )
                if title:
                    reminder = await manage_reminders.create(
                        owner_id=user_id,
                        chat_id=message.chat.id,
                        thread_id=thread_id,
                        title=title,
                        due_at=due_at,
                        recurrence=recurrence,
                    )
                    await confirm_created(message, reminder)
                else:
                    await ask_title(message, user_id, due_at, recurrence)
            else:
                due_at = datetime.fromisoformat(str(pending.payload.get("due_at", "")))
                raw_recurrence = pending.payload.get("recurrence")
                recurrence = (
                    Recurrence(
                        kind=str(raw_recurrence.get("kind", "")),
                        weekdays=tuple(raw_recurrence.get("weekdays") or ()),
                        interval_minutes=raw_recurrence.get("interval_minutes"),
                        local_time=raw_recurrence.get("local_time"),
                    )
                    if isinstance(raw_recurrence, dict)
                    else None
                )
                reminder = await manage_reminders.create(
                    owner_id=user_id,
                    chat_id=message.chat.id,
                    thread_id=thread_id,
                    title=message.text,
                    due_at=due_at,
                    recurrence=recurrence,
                )
                await confirm_created(message, reminder)
        except ValueError as error:
            await message.reply(str(error), parse_mode="HTML")
            if pending.kind == DUE_KIND:
                await ask_due(message, user_id)

    @router.callback_query(F.data.startswith("reminder:"))
    async def reminder_callback(query: CallbackQuery, bot: Bot) -> None:
        if not isinstance(query.message, Message):
            await query.answer("Pesan tidak ditemukan.", show_alert=True)
            return
        if manage_reminders is None:
            await query.answer("Pengingat belum tersedia.", show_alert=True)
            return
        if not await context.allowed_for_actor(query.message.chat, query.from_user.id):
            await query.answer("Akses di chat ini belum aktif.", show_alert=True)
            return
        parts = (query.data or "").split(":")
        action = parts[1] if len(parts) > 1 else ""
        user_id = query.from_user.id
        chat_id = query.message.chat.id
        thread_id = query.message.message_thread_id or 0
        try:
            if action in ("panel", "list"):
                offset = 0
                if len(parts) == 3:
                    offset = max(0, int(parts[2]))
                text, keyboard, _total = await render_reminders_page(
                    manage_reminders,
                    owner_id=user_id,
                    chat_id=chat_id,
                    thread_id=thread_id,
                    offset=offset,
                )
                await safe_edit(query, text, keyboard)
                await query.answer()
            elif action == "new":
                await safe_edit(
                    query,
                    "📅 <b>Kapan mau diingatkan?</b>\nPilih waktu cepat, atau ketik waktu sendiri.",
                    build_due_keyboard(),
                )
                await query.answer()
            elif action == "due" and len(parts) == 3:
                code = parts[2]
                if code == "custom":
                    await ask_due(query.message, user_id)
                    await safe_edit(
                        query,
                        "✍️ Ketik waktunya pada prompt di bawah — balas pesan prompt itu.",
                    )
                    await query.answer()
                else:
                    due_at = manage_reminders.quick_due(code)
                    await ask_title(query.message, user_id, due_at)
                    await safe_edit(
                        query,
                        f"🕐 {html.escape(manage_reminders.format_moment(due_at))} dipilih. "
                        "Ketik isi pengingatnya pada prompt di bawah.",
                    )
                    await query.answer()
            elif action in ("done", "snooze", "cancel") and len(parts) == 4:
                reminder_id = int(parts[2])
                offset = int(parts[3])
                existing = await manage_reminders.get(reminder_id)
                if action == "done":
                    ok = await manage_reminders.complete(reminder_id, user_id)
                    notice = "Pengingat selesai."
                    done_text = "✅ Selesai"
                elif action == "snooze":
                    ok = await manage_reminders.snooze(reminder_id, user_id, minutes=10)
                    notice = "Ditunda 10 menit."
                    done_text = "⏰ Ditunda 10 menit"
                else:
                    ok = await manage_reminders.cancel(reminder_id, user_id)
                    notice = "Pengingat dibatalkan."
                    done_text = "🗑️ Pengingat dibatalkan"
                if not ok:
                    await query.answer(
                        "Pengingat tidak ditemukan atau bukan milikmu.",
                        show_alert=True,
                    )
                    return
                if existing is not None and existing.recurrence is not None:
                    if action == "done":
                        updated = await manage_reminders.get(reminder_id)
                        next_label = (
                            manage_reminders.format_due(updated) if updated else ""
                        )
                        notice = (
                            f"Selesai untuk kali ini. Berikutnya {next_label}."
                            if next_label
                            else "Selesai untuk kali ini."
                        )
                        done_text = (
                            f"✅ Selesai untuk kali ini — berikutnya {next_label}"
                            if next_label
                            else "✅ Selesai untuk kali ini"
                        )
                    elif action == "cancel":
                        notice = "Seri pengingat dibatalkan."
                        done_text = "🗑️ Seri pengingat dibatalkan"
                if offset < 0:
                    label = html.escape(existing.title) if existing else ""
                    await safe_edit(query, f"{done_text}: <b>{label}</b>")
                else:
                    text, keyboard, total = await render_reminders_page(
                        manage_reminders,
                        owner_id=user_id,
                        chat_id=chat_id,
                        thread_id=thread_id,
                        offset=offset,
                    )
                    if offset >= total and total:
                        offset = ((total - 1) // PAGE_SIZE) * PAGE_SIZE
                        text, keyboard, _total = await render_reminders_page(
                            manage_reminders,
                            owner_id=user_id,
                            chat_id=chat_id,
                            thread_id=thread_id,
                            offset=offset,
                        )
                    await safe_edit(query, text, keyboard)
                await query.answer(notice)
            else:
                await query.answer("Aksi tidak dikenal.", show_alert=True)
        except ValueError:
            await query.answer("Data tombol tidak valid.", show_alert=True)
        except Exception:
            logger.exception("Callback reminder gagal")
            await query.answer("Maaf, aksi pengingat gagal. Coba lagi.", show_alert=True)
