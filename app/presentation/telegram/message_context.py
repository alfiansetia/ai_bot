"""Konteks pesan Telegram: pembangunan IncomingQuestion dan gerbang akses chat.

Dipisahkan dari closure router agar aturan akses dapat diuji
tanpa menjalankan handler Telegram.
"""

from aiogram.enums import ChatType
from aiogram.types import Message

from app.application.ports import ChatAccessRepository
from app.domain.models import IncomingQuestion, TelegramUserProfile


class TelegramMessageContext:
    def __init__(
        self,
        chat_access: ChatAccessRepository,
        admin_ids: set[int],
    ) -> None:
        self.chat_access = chat_access
        self.admin_ids = admin_ids

    def make_question(
        self,
        message: Message,
        prompt: str,
        force_web_search: bool = False,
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
                message.chat.type == ChatType.PRIVATE or user.id in self.admin_ids
            ),
            is_admin=user.id in self.admin_ids,
            force_web_search=force_web_search,
        )

    async def allowed_here(self, message: Message) -> bool:
        if message.chat.type == ChatType.PRIVATE:
            return bool(
                message.from_user
                and (
                    message.from_user.id in self.admin_ids
                    or await self.chat_access.is_allowed(message.chat.id, "private")
                )
            )
        if message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
            return await self.chat_access.observe_group(
                message.chat.id, message.chat.title
            )
        return False
