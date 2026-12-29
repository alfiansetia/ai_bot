import html
import io
import logging
import re

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.application.use_cases.transcribe_voice_message import TranscribeVoiceMessage
from app.application.use_cases.archive_group_message import ArchiveGroupMessage
from app.application.use_cases.manage_user_persona import ManageUserPersona
from app.application.use_cases.respond_to_message import RespondToMessage
from app.config import settings
from app.domain.models import IncomingQuestion, TelegramUserProfile

logger = logging.getLogger(__name__)


def create_router(
    use_case: RespondToMessage,
    archive_message: ArchiveGroupMessage,
    transcribe_voice: TranscribeVoiceMessage,
    manage_persona: ManageUserPersona,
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
                message.chat.type != ChatType.PRIVATE
                and user.id in settings.allowed_admin_ids
            ),
            is_admin=user.id in settings.allowed_admin_ids,
            force_web_search=force_web_search,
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
        message: Message, prompt: str, force_web_search: bool = False
    ) -> None:
        question = make_question(message, prompt, force_web_search)
        if question is None:
            return
        try:
            answer = await use_case.execute(question)
            await message.reply(
                html.escape(answer.text),
                message_thread_id=message.message_thread_id,
                parse_mode="HTML",
            )
        except Exception:
            logger.exception("Gagal memproses pesan Telegram")
            try:
                await message.reply(
                    "Maaf, ada kendala saat memproses pesan. Coba lagi sebentar.",
                    message_thread_id=message.message_thread_id,
                )
            except Exception:
                logger.exception("Gagal mengirim pesan error ke Telegram")

    @router.message(Command("ask"))
    async def ask_command(message: Message, command: CommandObject) -> None:
        await archive_group_message(message)
        if message.from_user is None or message.from_user.id not in settings.allowed_admin_ids:
            return
        await process(message, command.args or "")

    @router.message(Command("search"))
    async def search_command(message: Message, command: CommandObject) -> None:
        if message.from_user is None:
            return
        if (
            message.chat.type == ChatType.PRIVATE
            and message.from_user.id not in settings.allowed_admin_ids
        ):
            await message.reply("Maaf, bot private ini hanya dapat digunakan oleh admin.")
            return
        query = (command.args or "").strip()
        if not query:
            await message.reply(
                "Contoh: <code>/search berita teknologi terbaru</code>",
                message_thread_id=message.message_thread_id,
                parse_mode="HTML",
            )
            return
        await archive_group_message(message)
        await process(message, query, force_web_search=True)

    async def send_menu(message: Message, include_welcome: bool = False) -> None:
        welcome = (
            "Halo! Bot AI sudah aktif. Berikut kemampuan yang tersedia:\n\n"
            if include_welcome
            else ""
        )
        menu = welcome + (
            "<b>Menu — kemampuan bot</b>\n\n"
            "<b>1. Chat dan tanya jawab</b>\n"
            "• Private: admin bisa mengirim pesan teks langsung.\n"
            "• Grup: semua anggota bisa mention <code>@NamaBot pertanyaan</code> untuk "
            "pertanyaan umum. Non-admin memakai guardrail tambahan.\n"
            "• Admin di grup juga bisa memakai <code>/ask pertanyaan</code>.\n\n"
            "<b>2. Cari informasi terbaru di web</b>\n"
            "• Gunakan <code>/search kata kunci</code> di grup; admin juga bisa di private.\n"
            "• Pertanyaan yang menyebut berita/info “terbaru”, “hari ini”, atau “sekarang” "
            "akan memicu pencarian otomatis.\n"
            "• Jawaban menyertakan sumber jika tersedia.\n\n"
            "<b>3. Rekap chat grup (admin)</b>\n"
            "• Mention saya dan minta rekap, misalnya "
            "<code>@NamaBot rekap obrolan saya dan ABC selama 7 hari terakhir</code>.\n"
            "• Pencarian hanya untuk grup asal; maksimal 90 hari dan 100 pesan.\n\n"
            "<b>4. Transkrip voice (admin)</b>\n"
            "• Balas voice note dengan <code>/transcribe</code>.\n"
            "• Voice tidak diproses otomatis; audio diproses sementara di memori.\n\n"
            "<b>5. Persona pribadi (admin)</b>\n"
            "• <code>/persona</code> — lihat persona saat ini.\n"
            "• <code>/persona gaya yang diinginkan</code> — atur gaya jawaban pribadi.\n"
            "• <code>/persona reset</code> — hapus persona dan kembali ke default.\n\n"
            "<b>Command yang tersedia</b>\n"
            "• <code>/menu</code> — tampilkan menu ini.\n"
            "• <code>/start</code> — mulai bot dan tampilkan menu.\n"
            "• <code>/ask pertanyaan</code> — tanya di grup (admin).\n"
            "• <code>/search kata kunci</code> — cari web (anggota grup; admin di private).\n"
            "• <code>/transcribe</code> — balas voice note untuk transkripsi (admin).\n"
            "• <code>/persona</code>, <code>/persona gaya</code>, "
            "<code>/persona reset</code> — kelola persona (admin).\n\n"
            "Di private, akses bot hanya untuk ID pada <code>ADMIN_USER_IDS</code>."
        )
        await message.reply(
            menu,
            message_thread_id=message.message_thread_id,
            parse_mode="HTML",
        )

    @router.message(Command("start"))
    async def start_command(message: Message) -> None:
        if message.from_user is None:
            return
        if (
            message.chat.type == ChatType.PRIVATE
            and message.from_user.id not in settings.allowed_admin_ids
        ):
            await message.reply(
                "Bot ini private dan hanya dapat digunakan oleh admin. "
                "Minta pengelola menambahkan Telegram user ID Anda ke ADMIN_USER_IDS."
            )
            return
        await send_menu(message, include_welcome=True)

    @router.message(Command("menu"))
    async def menu_command(message: Message) -> None:
        if message.from_user is None:
            return
        if (
            message.chat.type == ChatType.PRIVATE
            and message.from_user.id not in settings.allowed_admin_ids
        ):
            await message.reply("Maaf, bot private ini hanya dapat digunakan oleh admin.")
            return
        await send_menu(message)

    @router.message(Command("persona"))
    async def persona_command(message: Message, command: CommandObject) -> None:
        if message.from_user is None or message.from_user.id not in settings.allowed_admin_ids:
            if message.chat.type == ChatType.PRIVATE:
                await message.reply("Maaf, bot ini hanya dapat digunakan oleh admin.")
            return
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
            await message.reply(response, message_thread_id=message.message_thread_id)
            return
        if args.casefold() == "reset":
            await manage_persona.set(message.from_user.id, None)
            await message.reply(
                "Persona pribadi dihapus; saya kembali ke gaya default.",
                message_thread_id=message.message_thread_id,
            )
            return
        try:
            saved = await manage_persona.set(message.from_user.id, args)
        except ValueError as error:
            await message.reply(html.escape(str(error)))
            return
        await message.reply(
            f"Persona pribadi disimpan: <i>{html.escape(saved or '')}</i>",
            message_thread_id=message.message_thread_id,
        )

    @router.message(Command("transcribe"))
    async def transcribe_command(message: Message, bot: Bot) -> None:
        if message.from_user is None or message.from_user.id not in settings.allowed_admin_ids:
            if message.chat.type == ChatType.PRIVATE:
                await message.reply("Maaf, bot ini hanya dapat digunakan oleh admin.")
            return
        target = message.reply_to_message
        if target is None or target.voice is None:
            await message.reply(
                "Balas voice note dengan /transcribe untuk meminta transkripsi.",
                message_thread_id=message.message_thread_id,
            )
            return
        voice = target.voice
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
            await archive_group_message(target, transcript)
            await process(message, transcript)
        except Exception:
            logger.exception("Gagal mengunduh atau mentranskrip voice Telegram")
            await message.reply(
                "Maaf, voice tidak berhasil diproses. Coba kirim ulang atau gunakan teks.",
                message_thread_id=message.message_thread_id,
            )

    @router.message()
    async def on_message(message: Message, bot: Bot) -> None:
        if message.from_user is None:
            return
        if message.voice is not None:
            # Voice hanya diproses melalui command eksplisit /transcribe.
            return
        if not message.text:
            return
        if message.chat.type == ChatType.PRIVATE:
            if message.from_user.id not in settings.allowed_admin_ids:
                await message.reply("Maaf, bot ini hanya dapat digunakan oleh admin.")
                return
            await process(message, message.text)
            return
        await archive_group_message(message)
        me = await bot.get_me()
        if not me.username:
            return
        pattern = re.compile(rf"@{re.escape(me.username)}\b", re.IGNORECASE)
        if pattern.search(message.text):
            prompt = pattern.sub("", message.text).strip()
            if re.fullmatch(r"(?:/menu(?:@\w+)?|menu)", prompt, re.IGNORECASE):
                await send_menu(message)
                return
            await process(message, prompt)

    return router
