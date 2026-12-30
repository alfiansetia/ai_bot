from pathlib import Path

import aiomysql

from app.application.use_cases.archive_group_message import ArchiveGroupMessage
from app.application.use_cases.cleanup_expired_data import CleanupExpiredData
from app.application.use_cases.compose_reminder_message import ComposeReminderMessage
from app.application.use_cases.delete_user_data import DeleteUserData
from app.application.use_cases.manage_reminders import ManageReminders
from app.application.use_cases.manage_user_persona import ManageUserPersona
from app.application.use_cases.recap_group_chat import RecapGroupChat
from app.application.use_cases.respond_to_message import RespondToMessage
from app.application.use_cases.transcribe_voice_message import TranscribeVoiceMessage
from app.config import settings
from app.domain.timezones import resolve_timezone
from app.infrastructure.ai.file_prompt_repository import FilePromptRepository
from app.infrastructure.ai.openai_audio_transcriber import OpenAIAudioTranscriber
from app.infrastructure.ai.openai_compatible_responder import OpenAICompatibleResponder
from app.infrastructure.persistence.mysql_chat_access_repository import (
    MySQLChatAccessRepository,
)
from app.infrastructure.persistence.mysql_chat_repository import MySQLChatRepository
from app.infrastructure.persistence.mysql_reminder_repository import (
    MySQLReminderRepository,
)
from app.infrastructure.persistence.mysql_user_preferences_repository import (
    MySQLUserPreferencesRepository,
)
from app.infrastructure.persistence.mysql_webhook_update_tracker import (
    MySQLWebhookUpdateTracker,
)


class ApplicationContainer:
    def __init__(self) -> None:
        self.pool: aiomysql.Pool | None = None
        self.ai_responder: OpenAICompatibleResponder | None = None
        self.audio_transcriber: OpenAIAudioTranscriber | None = None
        self.respond_to_message: RespondToMessage | None = None
        self.archive_group_message: ArchiveGroupMessage | None = None
        self.transcribe_voice_message: TranscribeVoiceMessage | None = None
        self.manage_user_persona: ManageUserPersona | None = None
        self.cleanup_expired_data: CleanupExpiredData | None = None
        self.delete_user_data: DeleteUserData | None = None
        self.recap_group_chat: RecapGroupChat | None = None
        self.manage_reminders: ManageReminders | None = None
        self.compose_reminder_message: ComposeReminderMessage | None = None
        self.webhook_update_tracker: MySQLWebhookUpdateTracker | None = None
        self.chat_access: MySQLChatAccessRepository | None = None

    async def start(self) -> None:
        self.pool = await aiomysql.create_pool(
            host=settings.mysql_host,
            port=settings.mysql_port,
            user=settings.mysql_user,
            password=settings.mysql_password,
            db=settings.mysql_database,
            charset="utf8mb4",
            autocommit=True,
            minsize=1,
            maxsize=10,
        )
        prompt_dir = Path(__file__).resolve().parents[1] / ".ai" / "prompts"
        prompts = FilePromptRepository(
            prompt_path=prompt_dir / "system.md",
            non_admin_policy_path=prompt_dir / "non_admin.md",
            reminder_prompt_path=prompt_dir / "reminder.md",
        )
        self.ai_responder = OpenAICompatibleResponder(prompts)
        self.audio_transcriber = OpenAIAudioTranscriber()
        chat_repository = MySQLChatRepository(self.pool)
        user_preferences = MySQLUserPreferencesRepository(self.pool)
        self.webhook_update_tracker = MySQLWebhookUpdateTracker(self.pool)
        self.chat_access = MySQLChatAccessRepository(self.pool)
        self.respond_to_message = RespondToMessage(
            conversations=chat_repository,
            ai_responder=self.ai_responder,
            preferences=user_preferences,
            context_limit=settings.context_message_limit,
            context_token_budget=settings.context_token_budget,
        )
        self.archive_group_message = ArchiveGroupMessage(
            conversations=chat_repository
        )
        self.cleanup_expired_data = CleanupExpiredData(chat_repository)
        self.delete_user_data = DeleteUserData(chat_repository)
        self.recap_group_chat = RecapGroupChat(
            conversations=chat_repository, ai_responder=self.ai_responder
        )
        self.transcribe_voice_message = TranscribeVoiceMessage(self.audio_transcriber)
        self.manage_user_persona = ManageUserPersona(user_preferences)
        self.manage_reminders = ManageReminders(
            MySQLReminderRepository(self.pool),
            resolve_timezone(settings.reminder_timezone),
        )
        self.compose_reminder_message = ComposeReminderMessage(
            self.ai_responder,
            user_preferences,
            self.manage_reminders,
            prompts.load_reminder_prompt(),
        )

    async def close(self) -> None:
        if self.ai_responder is not None:
            await self.ai_responder.close()
        if self.audio_transcriber is not None:
            await self.audio_transcriber.close()
        if self.pool is not None:
            self.pool.close()
            await self.pool.wait_closed()
