"""Rendering halaman daftar user tercatat untuk command /users."""

import html

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.application.ports import ChatAccessRepository


async def render_users_page(
    chat_access: ChatAccessRepository,
    offset: int,
    *,
    page_size: int = 8,
    admin_ids: set[int],
) -> tuple[str, InlineKeyboardMarkup, int]:
    users, total = await chat_access.list_users(limit=page_size, offset=offset)
    lines = [f"<b>User tercatat</b> — {total} total"]
    rows: list[list[InlineKeyboardButton]] = []
    for user in users:
        user_id = int(user["telegram_user_id"])
        name = " ".join(
            part
            for part in (user.get("first_name"), user.get("last_name"))
            if part
        ) or "Tanpa nama"
        username = (
            f"@{user['username']}" if user.get("username") else "tanpa username"
        )
        if user_id in admin_ids:
            status = "👑 superadmin"
            action = None
        elif user["private_allowed"]:
            status = "✅ private aktif"
            action = "revoke"
        else:
            status = "⛔ private belum aktif"
            action = "grant"
        lines.append(
            f"\n<b>{html.escape(str(name))}</b> "
            f"({html.escape(str(username))})\n"
            f"ID: <code>{user_id}</code> · {status}"
        )
        if action:
            action_label = "Cabut akses" if action == "revoke" else "Grant private"
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"{action_label}: {str(username)[:32]}",
                        callback_data=f"users:{action}:{user_id}:{offset}",
                    )
                ]
            )

    nav: list[InlineKeyboardButton] = []
    if offset > 0:
        nav.append(
            InlineKeyboardButton(
                text="⬅️ Sebelumnya",
                callback_data=f"users:page:{max(0, offset - page_size)}",
            )
        )
    if offset + page_size < total:
        nav.append(
            InlineKeyboardButton(
                text="Berikutnya ➡️",
                callback_data=f"users:page:{offset + page_size}",
            )
        )
    if nav:
        rows.append(nav)
    text = "\n".join(lines) if users else "<b>Belum ada user yang tercatat.</b>"
    return text, InlineKeyboardMarkup(inline_keyboard=rows), total
