from datetime import datetime
from typing import Protocol

from app.domain.models import (
    AICompletion,
    IncomingQuestion,
    Recurrence,
    Reminder,
    TelegramUserProfile,
)


class ConversationRepository(Protocol):
    async def get_context_and_save_user_message(
        self, question: IncomingQuestion, limit: int
    ) -> tuple[int, list[dict[str, object]]]: ...

    async def save_assistant_message(self, conversation_id: int, content: str) -> None: ...

    async def get_context_summary(
        self, conversation_id: int
    ) -> tuple[str | None, int]: ...

    async def save_context_summary(
        self, conversation_id: int, summary: str, through_message_id: int
    ) -> None: ...

    async def save_group_message(self, question: IncomingQuestion) -> None: ...

    async def list_group_members(self, chat_id: int) -> list[TelegramUserProfile]: ...

    async def get_group_messages_for_recap(
        self, *, chat_id: int, days_back: int, limit: int
    ) -> list[dict[str, object]]: ...

    async def delete_messages_older_than(self, retention_days: int) -> dict[str, int]: ...

    async def search_chat_history(
        self,
        *,
        chat_id: int,
        current_user_id: int,
        days_back: int,
        participant_names: list[str],
        search_query: str,
        limit: int,
    ) -> list[dict[str, object]]: ...


class UserDataRepository(Protocol):
    async def delete_user_data(self, user_id: int) -> dict[str, int]: ...


class AIResponder(Protocol):
    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
        persona: str | None = None,
        is_admin: bool = False,
        web_search: bool = False,
    ) -> AICompletion: ...


class PromptRepository(Protocol):
    def load_system_prompt(self) -> str: ...

    def load_non_admin_policy(self) -> str: ...

    def load_reminder_prompt(self) -> str: ...


class UserPreferencesRepository(Protocol):
    async def get_persona(self, user_id: int) -> str | None: ...

    async def set_persona(self, user_id: int, persona: str | None) -> None: ...


class WebhookUpdateTracker(Protocol):
    async def claim(self, update_id: int) -> bool: ...

    async def release(self, update_id: int) -> None: ...


class ChatAccessRepository(Protocol):
    async def record_user(self, user: TelegramUserProfile) -> None: ...

    async def observe_group(self, chat_id: int, title: str | None) -> bool: ...

    async def set_access(
        self, chat_id: int, chat_type: str, enabled: bool, granted_by: int
    ) -> None: ...

    async def is_allowed(self, chat_id: int, chat_type: str) -> bool: ...

    async def find_user_chat_id(self, username: str) -> int | None: ...

    async def list_chats(self) -> list[dict[str, object]]: ...

    async def list_users(
        self, limit: int = 8, offset: int = 0
    ) -> tuple[list[dict[str, object]], int]: ...


class ReminderRepository(Protocol):
    async def create(
        self,
        *,
        owner_id: int,
        chat_id: int,
        thread_id: int,
        title: str,
        due_at: datetime,
        recurrence: Recurrence | None = None,
    ) -> Reminder: ...

    async def list_active(
        self, *, owner_id: int, chat_id: int, thread_id: int, limit: int, offset: int
    ) -> tuple[list[Reminder], int]: ...

    async def get(self, reminder_id: int) -> Reminder | None: ...

    async def set_status(self, reminder_id: int, owner_id: int, status: str) -> bool: ...

    async def snooze(self, reminder_id: int, owner_id: int, due_at: datetime) -> bool: ...

    async def reschedule(
        self, reminder_id: int, owner_id: int, next_due_at: datetime
    ) -> bool: ...

    async def claim_due(self, now: datetime, limit: int) -> list[Reminder]: ...


class AudioTranscriber(Protocol):
    async def transcribe(
        self, audio_data: bytes, filename: str, content_type: str
    ) -> str: ...
