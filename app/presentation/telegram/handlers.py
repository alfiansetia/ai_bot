"""Perakitan router Telegram dari modul-modul command."""

from aiogram import Router

from app.application.ports import ChatAccessRepository
from app.application.rate_limit import SlidingWindowRateLimiter
from app.application.use_cases.archive_group_message import ArchiveGroupMessage
from app.application.use_cases.delete_user_data import DeleteUserData
from app.application.use_cases.manage_reminders import ManageReminders
from app.application.use_cases.manage_user_persona import ManageUserPersona
from app.application.use_cases.recap_group_chat import RecapGroupChat
from app.application.use_cases.respond_to_message import RespondToMessage
from app.application.use_cases.transcribe_voice_message import TranscribeVoiceMessage
from app.config import settings
from app.presentation.telegram.access_commands import register_access_commands
from app.presentation.telegram.message_context import TelegramMessageContext
from app.presentation.telegram.misc_commands import register_misc_commands
from app.presentation.telegram.persona_commands import register_persona_commands
from app.presentation.telegram.question_commands import register_question_commands
from app.presentation.telegram.reminder_commands import register_reminder_commands


def create_router(
    use_case: RespondToMessage,
    archive_message: ArchiveGroupMessage,
    transcribe_voice: TranscribeVoiceMessage,
    manage_persona: ManageUserPersona,
    chat_access: ChatAccessRepository,
    delete_user_data: DeleteUserData,
    recap_group_chat: RecapGroupChat,
    manage_reminders: ManageReminders,
) -> Router:
    router = Router()

    context = TelegramMessageContext(
        respond_to_message=use_case,
        archive_message=archive_message,
        transcribe_voice=transcribe_voice,
        manage_persona=manage_persona,
        delete_user_data=delete_user_data,
        chat_access=chat_access,
        admin_ids=settings.allowed_admin_ids,
        max_voice_bytes=settings.max_voice_bytes,
        rate_limiter=SlidingWindowRateLimiter(
            settings.rate_limit_max_requests,
            settings.rate_limit_window_seconds,
        ),
        recap_group_chat=recap_group_chat,
        manage_reminders=manage_reminders,
    )

    # Urutan penting: handler pesan biasa (catch-all) diregistrasi terakhir.
    register_access_commands(router, context)
    register_misc_commands(router, context)
    register_persona_commands(router, context)
    register_reminder_commands(router, context)
    register_question_commands(router, context)

    return router
