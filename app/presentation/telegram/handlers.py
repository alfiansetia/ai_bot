import html
import io
import logging
import random
import re

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReactionTypeEmoji,
)

from app.application.use_cases.transcribe_voice_message import TranscribeVoiceMessage
from app.application.use_cases.archive_group_message import ArchiveGroupMessage
from app.application.use_cases.manage_user_persona import ManageUserPersona
from app.application.use_cases.respond_to_message import RespondToMessage
from app.config import settings
from app.application.ports import ChatAccessRepository
from app.domain.models import IncomingQuestion, TelegramUserProfile

logger = logging.getLogger(__name__)
ACK_REACTIONS = ("👀", "🤔", "👍", "✅", "😄", "❤️", "🫡")


def format_ai_response(text: str) -> str:
    """Render common Markdown emphasis as Telegram HTML without trusting raw HTML."""
    escaped = html.escape(text)
    replacements = (
        (r"\*\*(.+?)\*\*", r"<b>\1</b>"),
        (r"__(.+?)__", r"<b>\1</b>"),
        (r"~~(.+?)~~", r"<s>\1</s>"),
        (r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>"),
        (r"(?<!_)_([^_\n]+)_(?!_)", r"<i>\1</i>"),
        (r"`([^`\n]+)`", r"<code>\1</code>"),
    )
    for pattern, replacement in replacements:
        escaped = re.sub(pattern, replacement, escaped)
    return escaped


def create_router(
    use_case: RespondToMessage,
    archive_message: ArchiveGroupMessage,
    transcribe_voice: TranscribeVoiceMessage,
    manage_persona: ManageUserPersona,
    chat_access: ChatAccessRepository,
) -> Router:
    router = Router()

    def make_question(
        message: Message, prompt: str, force_web_search: bool = False
    ) -> IncomingQuestion | None:
        if not prompt.strip() or message.from_user is None:
            return None
        user = message.from_user
        return IncomingQuestion(
            chat_id=message.chat.id,
            thread_id=message.message_thread_id or 0,
            telegram_message_id=message.message_id,
            user=TelegramUserProfile(
                user_id=user.id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
                language_code=user.language_code,
            ),
            text=prompt.strip(),
            allow_history_search=(
                message.chat.type == ChatType.PRIVATE
                or user.id in settings.allowed_admin_ids
            ),
            is_admin=user.id in settings.allowed_admin_ids,
            force_web_search=force_web_search,
        )

    async def allowed_here(message: Message) -> bool:
        if message.chat.type == ChatType.PRIVATE:
            return bool(
                message.from_user
                and (
                    message.from_user.id in settings.allowed_admin_ids
                    or await chat_access.is_allowed(message.chat.id, "private")
                )
            )
        if message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
            return await chat_access.observe_group(message.chat.id, message.chat.title)
        return False

    async def acknowledge(message: Message, bot: Bot) -> None:
        emoji = random.choice(ACK_REACTIONS)
        try:
            await bot.set_message_reaction(
                chat_id=message.chat.id,
                message_id=message.message_id,
                reaction=[ReactionTypeEmoji(emoji=emoji)],
            )
            return
        except Exception as error:
            if emoji == "👍":
                logger.warning(
                    "Telegram menolak reaction 👍 untuk message_id=%s (%s)",
                    message.message_id,
                    type(error).__name__,
                )
                return
            logger.info(
                "Reaction %s tidak tersedia untuk message_id=%s (%s); coba 👍",
                emoji,
                message.message_id,
                type(error).__name__,
            )
        try:
            await bot.set_message_reaction(
                chat_id=message.chat.id,
                message_id=message.message_id,
                reaction=[ReactionTypeEmoji(emoji="👍")],
            )
        except Exception as error:
            logger.warning(
                "Telegram menolak reaction untuk message_id=%s (%s)",
                message.message_id,
                type(error).__name__,
            )

    async def archive_group_message(
        message: Message, content: str | None = None
    ) -> None:
        if (
            message.chat.type == ChatType.PRIVATE
            or message.from_user is None
            or message.from_user.is_bot
            or not (content or message.text)
        ):
            return
        question = make_question(message, content or message.text or "")
        if question is None:
            return
        try:
            await archive_message.execute(question)
        except Exception:
            logger.exception("Gagal mengarsipkan pesan grup")

    async def process(
        message: Message,
        prompt: str,
        bot: Bot,
        force_web_search: bool = False,
        react_first: bool = True,
    ) -> None:
        question = make_question(message, prompt, force_web_search)
        if question is None:
            return
        try:
            if not await allowed_here(message):
                return
            if react_first:
                await acknowledge(message, bot)
            answer = await use_case.execute(question)
            await message.reply(
                format_ai_response(answer.text),
                parse_mode="HTML",
            )
        except Exception:
            logger.exception("Gagal memproses pesan Telegram")
            try:
                await message.reply(
                    "Maaf, ada kendala saat memproses pesan. Coba lagi sebentar.",
                )
            except Exception:
                logger.exception("Gagal mengirim pesan error ke Telegram")

    async def transcribe_and_respond(
        message: Message, voice_message: Message, bot: Bot
    ) -> None:
        voice = voice_message.voice
        if voice is None:
            await message.reply("Pesan yang dipilih bukan voice note.")
            return
        if voice.file_size is not None and voice.file_size > settings.max_voice_bytes:
            await message.reply("Voice terlalu besar untuk diproses.")
            return
        try:
            buffer = io.BytesIO()
            await bot.download(voice.file_id, destination=buffer)
            audio_data = buffer.getvalue()
            if len(audio_data) > settings.max_voice_bytes:
                await message.reply("Voice terlalu besar untuk diproses.")
                return
            transcript = await transcribe_voice.execute(audio_data)
            await message.reply(
                f"<b>Transkrip voice:</b>\n{html.escape(transcript[:3500])}",
                parse_mode="HTML",
            )
            await archive_group_message(voice_message, transcript)
            await process(message, transcript, bot, react_first=False)
        except Exception:
            logger.exception("Gagal mengunduh atau mentranskrip voice Telegram")
            await message.reply(
                "Maaf, voice tidak berhasil diproses. Coba kirim ulang atau gunakan teks.",
            )

    @router.message(Command("ask"))
    async def ask_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await allowed_here(message):
            return
        await acknowledge(message, bot)
        await archive_group_message(message)
        await process(message, command.args or "", bot, react_first=False)

    @router.message(Command("search"))
    async def search_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None:
            return
        if not await allowed_here(message):
            return
        await acknowledge(message, bot)
        query = (command.args or "").strip()
        if not query:
            await message.reply(
                "Contoh: <code>/search berita teknologi terbaru</code>",
                parse_mode="HTML",
            )
            return
        await archive_group_message(message)
        await process(message, query, bot, force_web_search=True, react_first=False)

    async def send_menu(
        message: Message,
        bot: Bot,
        include_welcome: bool = False,
        react_first: bool = True,
        welcome_prefix: str = "",
    ) -> None:
        if react_first:
            await acknowledge(message, bot)
        welcome = (
            welcome_prefix
            + f"Halo, <b>{html.escape(message.from_user.full_name if message.from_user else 'teman')}</b>! "
            "Bot AI sudah aktif. Berikut kemampuan yang tersedia:\n\n"
            if include_welcome
            else ""
        )
        menu = welcome + (
            "<b>Menu — kemampuan bot</b>\n\n"
            "<b>1. Chat dan tanya jawab</b>\n"
            "• Private: user yang sudah diizinkan bisa mengirim pesan teks langsung.\n"
            "• Grup: semua anggota bisa mention <code>@NamaBot pertanyaan</code> untuk "
            "pertanyaan umum. Non-admin memakai guardrail tambahan.\n"
            "• Semua anggota grup aktif bisa memakai <code>/ask pertanyaan</code>; "
            "non-superadmin tetap memakai guardrail.\n\n"
            "<b>2. Cari informasi terbaru di web</b>\n"
            "• Gunakan <code>/search kata kunci</code> di chat yang sudah diizinkan.\n"
            "• Pertanyaan yang menyebut berita/info “terbaru”, “hari ini”, atau “sekarang” "
            "akan memicu pencarian otomatis.\n"
            "• Jawaban menyertakan sumber jika tersedia.\n\n"
            "<b>3. Rekap chat grup (admin)</b>\n"
            "• Mention saya dan minta rekap, misalnya "
            "<code>@NamaBot rekap obrolan saya dan ABC selama 7 hari terakhir</code>.\n"
            "• Pencarian hanya untuk grup asal; maksimal 90 hari dan 100 pesan.\n\n"
            "<b>4. Transkrip voice</b>\n"
            "• Private: kirim voice note langsung untuk ditranskrip dan dijawab.\n"
            "• Grup: balas voice note dengan <code>/transcribe</code>.\n"
            "• Teks transkrip ditampilkan; audio diproses sementara di memori.\n\n"
            "<b>5. Persona pribadi</b>\n"
            "• <code>/persona</code> — lihat persona saat ini.\n"
            "• <code>/persona gaya yang diinginkan</code> — atur gaya jawaban pribadi.\n"
            "• <code>/persona reset</code> — hapus persona dan kembali ke default.\n\n"
            "<b>6. Kontrol akses chat (admin)</b>\n"
            "• <code>/chats</code> — daftar grup yang terdeteksi dan private yang diizinkan.\n"
            "• <code>/users</code> — daftar user yang tercatat (superadmin, private).\n"
            "• <code>/chatid</code> — tampilkan ID chat saat ini.\n"
            "• <code>/allowchat</code> / <code>/denychat</code> — atur grup ini; "
            "di private sertakan ID atau <code>@username</code>.\n\n"
            "Grup baru nonaktif sampai admin menjalankan <code>/allowchat</code> di sana.\n\n"
            "<b>Command yang tersedia</b>\n"
            "• <code>/menu</code> — tampilkan menu ini.\n"
            "• <code>/start</code> — mulai bot dan tampilkan menu.\n"
            "• <code>/ask pertanyaan</code> — tanya di chat yang sudah diizinkan.\n"
            "• <code>/search kata kunci</code> — cari web di chat yang sudah diizinkan.\n"
            "• <code>/transcribe</code> — balas voice note di grup untuk transkripsi.\n"
            "• <code>/persona</code>, <code>/persona gaya</code>, "
            "<code>/persona reset</code> — kelola persona sendiri.\n\n"
            "• <code>/chats</code>, <code>/users</code>, <code>/chatid</code>, "
            "<code>/allowchat [chat_id]</code>, <code>/denychat [chat_id]</code> "
            "— kontrol akses chat (admin; target bisa ID atau @username).\n\n"
            "Di private, superadmin selalu diizinkan; user lain perlu didaftarkan dengan "
            "<code>/allowchat</code> oleh superadmin."
        )
        await message.reply(
            menu,
            parse_mode="HTML",
        )

    @router.message(Command("chatid"))
    async def chat_id_command(message: Message, bot: Bot) -> None:
        await acknowledge(message, bot)
        await message.reply(f"Chat ID: <code>{message.chat.id}</code>", parse_mode="HTML")

    @router.message(Command("chats"))
    async def chats_command(message: Message, bot: Bot) -> None:
        if message.from_user is None or message.from_user.id not in settings.allowed_admin_ids:
            return
        await acknowledge(message, bot)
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

    users_page_size = 8

    async def render_users_page(
        offset: int,
    ) -> tuple[str, InlineKeyboardMarkup, int]:
        users, total = await chat_access.list_users(
            limit=users_page_size, offset=offset
        )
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
            if user_id in settings.allowed_admin_ids:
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
                    callback_data=f"users:page:{max(0, offset - users_page_size)}",
                )
            )
        if offset + users_page_size < total:
            nav.append(
                InlineKeyboardButton(
                    text="Berikutnya ➡️",
                    callback_data=f"users:page:{offset + users_page_size}",
                )
            )
        if nav:
            rows.append(nav)
        text = "\n".join(lines) if users else "<b>Belum ada user yang tercatat.</b>"
        return text, InlineKeyboardMarkup(inline_keyboard=rows), total

    @router.message(Command("users"))
    async def users_command(message: Message, bot: Bot) -> None:
        if (
            message.chat.type != ChatType.PRIVATE
            or message.from_user is None
            or message.from_user.id not in settings.allowed_admin_ids
        ):
            return
        await acknowledge(message, bot)
        text, keyboard, _ = await render_users_page(0)
        await message.reply(text, reply_markup=keyboard, parse_mode="HTML")

    @router.callback_query()
    async def users_callback(query: CallbackQuery, bot: Bot) -> None:
        data = query.data or ""
        if not data.startswith("users:"):
            return
        if (
            query.from_user.id not in settings.allowed_admin_ids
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
            offset = ((total - 1) // users_page_size) * users_page_size
            text, keyboard, _ = await render_users_page(offset)
        await query.message.edit_text(
            text, reply_markup=keyboard, parse_mode="HTML"
        )
        await query.answer(notice)

    async def set_chat_access(
        message: Message, command: CommandObject, enabled: bool, bot: Bot
    ) -> None:
        if message.from_user is None or message.from_user.id not in settings.allowed_admin_ids:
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
        await acknowledge(message, bot)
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
        if not await allowed_here(message):
            await acknowledge(message, bot)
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
        await acknowledge(message, bot)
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
            include_welcome=True,
            welcome_prefix=profile,
            react_first=False,
        )

    @router.message(Command("menu"))
    async def menu_command(message: Message, bot: Bot) -> None:
        if message.from_user is None:
            return
        if not await allowed_here(message):
            return
        await send_menu(message, bot)

    @router.message(Command("persona"))
    async def persona_command(
        message: Message, command: CommandObject, bot: Bot
    ) -> None:
        if message.from_user is None or not await allowed_here(message):
            return
        await acknowledge(message, bot)
        args = (command.args or "").strip()
        if not args:
            current_persona = await manage_persona.get(message.from_user.id)
            if current_persona:
                response = (
                    f"Persona kamu: <i>{html.escape(current_persona)}</i>\n"
                    "Ubah dengan <code>/persona gaya baru</code> atau hapus dengan "
                    "<code>/persona reset</code>."
                )
            else:
                response = (
                    "Belum ada persona khusus. Contoh: "
                    "<code>/persona jelaskan dengan sabar dan pakai contoh sederhana</code>."
                )
            await message.reply(response)
            return
        if args.casefold() == "reset":
            await manage_persona.set(message.from_user.id, None)
            await message.reply(
                "Persona pribadi dihapus; saya kembali ke gaya default.",
            )
            return
        try:
            saved = await manage_persona.set(message.from_user.id, args)
        except ValueError as error:
            await message.reply(html.escape(str(error)))
            return
        await message.reply(
            f"Persona pribadi disimpan: <i>{html.escape(saved or '')}</i>",
        )

    @router.message(Command("transcribe"))
    async def transcribe_command(message: Message, bot: Bot) -> None:
        if message.from_user is None or not await allowed_here(message):
            return
        await acknowledge(message, bot)
        target = message.reply_to_message
        if target is None or target.voice is None:
            await message.reply(
                "Balas voice note dengan /transcribe untuk meminta transkripsi.",
            )
            return
        await transcribe_and_respond(message, target, bot)

    @router.message()
    async def on_message(message: Message, bot: Bot) -> None:
        if message.from_user is None:
            return
        if message.voice is not None:
            if message.chat.type == ChatType.PRIVATE and await allowed_here(message):
                await acknowledge(message, bot)
                await transcribe_and_respond(message, message, bot)
            return
        if not message.text:
            return
        if message.chat.type == ChatType.PRIVATE:
            if not await allowed_here(message):
                return
            await process(message, message.text, bot)
            return
        if not await allowed_here(message):
            return
        me = await bot.get_me()
        if not me.username:
            await archive_group_message(message)
            return
        pattern = re.compile(rf"@{re.escape(me.username)}\b", re.IGNORECASE)
        if not pattern.search(message.text):
            await archive_group_message(message)
            return
        await acknowledge(message, bot)
        await archive_group_message(message)
        prompt = pattern.sub("", message.text).strip()
        if re.fullmatch(r"(?:/menu(?:@\w+)?|menu)", prompt, re.IGNORECASE):
            await send_menu(message, bot, react_first=False)
            return
        await process(message, prompt, bot, react_first=False)

    return router
