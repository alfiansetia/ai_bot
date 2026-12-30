"""Rendering daftar pengingat aktif untuk satu chat/topic (pola users_page)."""

import html

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.application.use_cases.manage_reminders import PAGE_SIZE, ManageReminders


def build_due_keyboard() -> InlineKeyboardMarkup:
    """Keyboard pilihan waktu cepat wizard pengingat."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⏰ 10 menit lagi", callback_data="reminder:due:10m"),
                InlineKeyboardButton(text="⏰ 1 jam lagi", callback_data="reminder:due:1h"),
            ],
            [
                InlineKeyboardButton(text="🕖 Hari ini 19:00", callback_data="reminder:due:today19"),
                InlineKeyboardButton(text="🌅 Besok 09:00", callback_data="reminder:due:tomorrow9"),
            ],
            [
                InlineKeyboardButton(text="✍️ Waktu lain…", callback_data="reminder:due:custom"),
            ],
            [InlineKeyboardButton(text="⬅️ Daftar", callback_data="reminder:list:0")],
        ]
    )


async def render_reminders_page(
    manage_reminders: ManageReminders,
    *,
    owner_id: int,
    chat_id: int,
    thread_id: int,
    offset: int,
) -> tuple[str, InlineKeyboardMarkup, int]:
    reminders, total = await manage_reminders.list_active(
        owner_id=owner_id, chat_id=chat_id, thread_id=thread_id, offset=offset
    )
    if total == 0:
        text = "<b>📅 Pengingatmu di chat ini</b>\nBelum ada pengingat aktif."
        rows: list[list[InlineKeyboardButton]] = []
    else:
        lines = [f"<b>📅 Pengingatmu di chat ini</b> — {total} aktif"]
        rows = []
        for reminder in reminders:
            title = html.escape(reminder.title[:80])
            suffix = " • sudah dikirim, belum ditindaklanjuti" if reminder.status == "sent" else ""
            recurrence_label = manage_reminders.format_recurrence(reminder)
            if recurrence_label:
                suffix += f" • berulang {html.escape(recurrence_label)}"
            lines.append(
                f"\n• <b>{title}</b>\n"
                f"  {html.escape(manage_reminders.format_due(reminder))}{suffix}"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        text="✅", callback_data=f"reminder:done:{reminder.id}:{offset}"
                    ),
                    InlineKeyboardButton(
                        text="⏰ +10m", callback_data=f"reminder:snooze:{reminder.id}:{offset}"
                    ),
                    InlineKeyboardButton(
                        text="🗑️", callback_data=f"reminder:cancel:{reminder.id}:{offset}"
                    ),
                ]
            )
        text = "\n".join(lines)

    nav: list[InlineKeyboardButton] = []
    if offset > 0:
        nav.append(
            InlineKeyboardButton(
                text="⬅️ Sebelumnya",
                callback_data=f"reminder:list:{max(0, offset - PAGE_SIZE)}",
            )
        )
    if offset + PAGE_SIZE < total:
        nav.append(
            InlineKeyboardButton(
                text="Berikutnya ➡️",
                callback_data=f"reminder:list:{offset + PAGE_SIZE}",
            )
        )
    if nav:
        rows.append(nav)
    rows.append(
        [
            InlineKeyboardButton(text="➕ Reminder baru", callback_data="reminder:new"),
            InlineKeyboardButton(text="🏠 Menu", callback_data="menu:home"),
        ]
    )
    return text, InlineKeyboardMarkup(inline_keyboard=rows), total
