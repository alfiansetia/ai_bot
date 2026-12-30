"""Command kontrol akses: /chatid, /chats, /users, /allowchat, /denychat, /start."""

import html
import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app.domain.models import TelegramUserProfile
from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.send_menu import send_menu
from app.presentation.telegram.users_page import render_users_page as build_users_page

logger = logging.getLogger(__name__)

USERS_PAGE_SIZE = 8


def register_access_commands(router: Router, context: TelegramMessageContext) -> None:
    chat_access = context.chat_access
    admin_ids = context.admin_ids

    @router.message(Command("chatid"))
    async def chat_id_command(message: Message, bot: Bot) -> None:
        await context.acknowledge(message, bot)
        await message.reply(f"Chat ID: <code>{message.chat.id}</code>", parse_mode="HTML")

    @router.message(Command("chats"))
    async def chats_command(message: Message, bot: Bot) -> None:
        if message.from_user is None or message.from_user.id not in admin_ids:
            return
        await context.acknowledge(message, bot)
        chats = await chat_access.list_chats()
        if not chats:
            await message.reply("Belum ada chat yang tercatat.")
            return
        lines = ["<b>Chat yang tercatat</b>"]
        for chat in chats:
            kind = "Grup" if chat["chat_type"] == "group" else "Private"
            state = "aktif" if chat["is_enabled"] else "nonaktif"
            title = html.escape(str(chat.get("title") or ""))
            suffix = f" — {title}" if title else ""
            lines.append(
                f"• {kind} <code>{chat['telegram_chat_id']}</code>: "
                f"{state}{suffix}"
            )
        await message.reply("\n".join(lines), parse_mode="HTML")

    async def render_users_page(
        offset: int,
    ) -> tuple[str, InlineKeyboardMarkup, int]:
        return await build_users_page(
            chat_access,
            offset,
            page_size=USERS_PAGE_SIZE,
            admin_ids=admin_ids,
        )

    @router.message(Command("users"))
    async def users_command(message: Message, bot: Bot) -> None:
        if (
            message.chat.type != ChatType.PRIVATE
            or message.from_user is None
            or message.from_user.id not in admin_ids
        ):
            return
        await context.acknowledge(message, bot)
        text, keyboard, _ = await render_users_page(0)
        await message.reply(text, reply_markup=keyboard, parse_mode="HTML")

    # Filter wajib: handler ini diregistrasi pertama; tanpa filter ia
    # menelan semua callback lain (menu/persona/reminder) diam-diam.
    @router.callback_query(F.data.startswith("users:"))
    async def users_callback(query: CallbackQuery, bot: Bot) -> None:
        data = query.data or ""
        if not data.startswith("users:"):
            return
        if (
            query.from_user.id not in admin_ids
            or not isinstance(query.message, Message)
            or query.message.chat.type != ChatType.PRIVATE
        ):
            await query.answer("Aksi ini hanya tersedia untuk superadmin di private.", show_alert=True)
            return
        parts = data.split(":")
        try:
            if len(parts) == 3 and parts[1] == "page":
                offset = max(0, int(parts[2]))
                notice = None
            elif len(parts) == 4 and parts[1] in ("grant", "revoke"):
                action, user_id, offset = parts[1], int(parts[2]), max(0, int(parts[3]))
                await chat_access.set_access(
                    user_id,
                    "private",
                    action == "grant",
                    query.from_user.id,
                )
                if action == "grant":
                    try:
                        await bot.send_message(
                            user_id,
                            "Akses private ke AI bot sudah diaktifkan oleh superadmin. "
                            "Kirim /start untuk mulai, lalu kamu bisa chat, memakai "
                            "/search, /ask, /persona, dan /transcribe.",
                        )
                    except Exception:
                        logger.exception(
                            "Akses diberikan tetapi notifikasi gagal untuk user_id=%s",
                            user_id,
                        )
                        notice = (
                            "Akses diberikan, tetapi pesan tidak terkirim. "
                            "Minta user membuka bot dan mengirim /start."
                        )
                    else:
                        notice = "Akses private diberikan dan user sudah diberi tahu."
                else:
                    try:
                        await bot.send_message(
                            user_id,
                            "Akses private ke AI bot sudah dicabut oleh superadmin. "
                            "Kalau kamu merasa ini keliru, hubungi superadmin bot.",
                        )
                    except Exception:
                        logger.exception(
                            "Akses dicabut tetapi notifikasi gagal untuk user_id=%s",
                            user_id,
                        )
                        notice = (
                            "Akses dicabut, tetapi pesan tidak terkirim ke user."
                        )
                    else:
                        notice = "Akses private dicabut dan user sudah diberi tahu."
            else:
                await query.answer("Aksi tidak dikenal.", show_alert=True)
                return
        except ValueError:
            await query.answer("Data tombol tidak valid.", show_alert=True)
            return

        text, keyboard, total = await render_users_page(offset)
        if offset >= total and total:
            offset = ((total - 1) // USERS_PAGE_SIZE) * USERS_PAGE_SIZE
            text, keyboard, _ = await render_users_page(offset)
        await query.message.edit_text(
            text, reply_markup=keyboard, parse_mode="HTML"
        )
        await query.answer(notice)

    async def set_chat_access(
        message: Message, command: CommandObject, enabled: bool, bot: Bot
    ) -> None:
        if message.from_user is None or message.from_user.id not in admin_ids:
            return
        raw_id = (command.args or "").strip()
        if raw_id:
            if raw_id.startswith("@"):
                chat_id = await chat_access.find_user_chat_id(raw_id)
                if chat_id is None:
                    await message.reply(
                        f"Username <code>{html.escape(raw_id)}</code> belum dikenal bot. "
                        "User harus pernah terlihat di grup yang bot ikuti; "
                        "atau gunakan ID dari <code>/chatid</code>.",
                        parse_mode="HTML",
                    )
                    return
                chat_type = "private"
            else:
                try:
                    chat_id = int(raw_id)
                except ValueError:
                    await message.reply(
                        "Gunakan angka chat ID atau username seperti <code>@namauser</code>.",
                        parse_mode="HTML",
                    )
                    return
                chat_type = "group" if chat_id < 0 else "private"
        elif message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
            chat_id = message.chat.id
            chat_type = "group"
        else:
            await message.reply(
                "Di private, sertakan ID target. Contoh: "
                "<code>/allowchat 123456789</code>",
                parse_mode="HTML",
            )
            return
        await chat_access.set_access(
            chat_id, chat_type, enabled, message.from_user.id
        )
        await context.acknowledge(message, bot)
        status = "diaktifkan" if enabled else "dinonaktifkan"
        await message.reply(
            f"Chat <code>{chat_id}</code> {status}.", parse_mode="HTML"
        )

    @router.message(Command("allowchat"))
    async def allow_chat_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        await set_chat_access(message, command, True, bot)

    @router.message(Command("denychat"))
    async def deny_chat_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        await set_chat_access(message, command, False, bot)

    @router.message(Command("start"))
    async def start_command(message: Message, bot: Bot) -> None:
        if message.from_user is None:
            return
        user = message.from_user
        await chat_access.record_user(
            TelegramUserProfile(
                user_id=user.id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
                language_code=user.language_code,
            )
        )
        if not await context.allowed_here(message):
            await context.acknowledge(message, bot)
            username = f"@{user.username}" if user.username else "tidak tersedia"
            profile = (
                "Profil Telegram\n"
                f"Nama: {user.full_name}\n"
                f"Username: {username}\n"
                f"User ID: {user.id}\n"
                f"Chat ID: {message.chat.id}\n\n"
                "Akses bot di chat ini belum diaktifkan. Hubungi superadmin bot."
            )
            await bot.send_message(message.chat.id, profile)
            return
        await context.acknowledge(message, bot)
        username = f"@{user.username}" if user.username else "tidak tersedia"
        profile = (
            "<b>Profil Telegram</b>\n"
            f"Nama: {html.escape(user.full_name)}\n"
            f"Username: <code>{html.escape(username)}</code>\n"
            f"User ID: <code>{user.id}</code>\n"
            f"Chat ID: <code>{message.chat.id}</code>\n\n"
        )
        await send_menu(
            message,
            bot,
            context,
            include_welcome=True,
            welcome_prefix=profile,
            react_first=False,
        )
