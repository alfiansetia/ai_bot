"""Fake in-memory untuk port aplikasi.

Semua fake di sini tidak membuka koneksi apa pun: tidak ada MySQL,
tidak ada Telegram, dan tidak ada provider AI asli. Fake hanya
merekam panggilan dan mengembalikan jawaban yang sudah disiapkan
oleh test.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from app.domain.models import (
    AICompletion,
    IncomingQuestion,
    Recurrence,
    Reminder,
    TelegramUserProfile,
)


def make_user(user_id: int = 111) -> TelegramUserProfile:
    return TelegramUserProfile(
        user_id=user_id,
        username="penguji",
        first_name="Penguji",
        last_name=None,
        language_code="id",
    )


def make_question(
    text: str = "apa kabar?",
    *,
    chat_id: int = 111,
    user_id: int = 111,
    thread_id: int = 0,
    telegram_message_id: int = 1,
    allow_history_search: bool = False,
    is_admin: bool = False,
    force_web_search: bool = False,
) -> IncomingQuestion:
    return IncomingQuestion(
        chat_id=chat_id,
        thread_id=thread_id,
        telegram_message_id=telegram_message_id,
        user=make_user(user_id),
        text=text,
        allow_history_search=allow_history_search,
        is_admin=is_admin,
        force_web_search=force_web_search,
    )


class FakeConversationRepository:
    """Menggantikan ConversationRepository tanpa menyentuh database."""

    def __init__(
        self,
        history: Iterable[dict[str, str]] | None = None,
        search_results: Iterable[dict[str, object]] | None = None,
        *,
        conversation_id: int = 42,
        search_error: Exception | None = None,
        stored_messages: Iterable[dict[str, object]] | None = None,
        stored_group_messages: Iterable[dict[str, object]] | None = None,
        stored_conversations: Iterable[dict[str, object]] | None = None,
        context_summaries: dict[int, tuple[str | None, int]] | None = None,
        group_members: (
            dict[int, Iterable[TelegramUserProfile]] | Iterable[TelegramUserProfile] | None
        ) = None,
        group_members_by_chat: dict[int, Iterable[TelegramUserProfile]] | None = None,
    ) -> None:
        self._history = [
            {"id": item.get("id", index + 1), **item}
            for index, item in enumerate(history or [])
        ]
        self._search_results = [dict(item) for item in search_results or []]
        self._search_error = search_error
        self.conversation_id = conversation_id
        self.context_calls: list[tuple[IncomingQuestion, int]] = []
        self.saved_assistant: list[tuple[int, str]] = []
        self.saved_group_messages: list[IncomingQuestion] = []
        self.search_calls: list[dict[str, object]] = []
        self.stored_messages = [dict(item) for item in stored_messages or []]
        self.stored_group_messages = [
            dict(item) for item in stored_group_messages or []
        ]
        self.stored_conversations = [
            dict(item) for item in stored_conversations or []
        ]
        self.delete_old_calls: list[int] = []
        self.deleted_user_ids: list[int] = []
        self.recap_calls: list[dict[str, object]] = []
        self.context_summaries: dict[int, tuple[str | None, int]] = dict(
            context_summaries or {}
        )
        self.summary_saves: list[tuple[int, str, int]] = []
        if group_members_by_chat is not None:
            self._group_members = {
                chat_id: list(members)
                for chat_id, members in group_members_by_chat.items()
            }
        elif isinstance(group_members, dict):
            self._group_members = {
                chat_id: list(members) for chat_id, members in group_members.items()
            }
        elif group_members is not None:
            self._group_members = {0: list(group_members)}
        else:
            self._group_members = {}
        self._group_members_all = (
            list(group_members)
            if group_members is not None and not isinstance(group_members, dict)
            else []
        )
        self.group_member_calls: list[int] = []

    async def get_context_and_save_user_message(
        self, question: IncomingQuestion, limit: int
    ) -> tuple[int, list[dict[str, str]]]:
        self.context_calls.append((question, limit))
        return self.conversation_id, [dict(item) for item in self._history]

    async def save_assistant_message(self, conversation_id: int, content: str) -> None:
        self.saved_assistant.append((conversation_id, content))

    async def get_context_summary(
        self, conversation_id: int
    ) -> tuple[str | None, int]:
        return self.context_summaries.get(conversation_id, (None, 0))

    async def save_context_summary(
        self, conversation_id: int, summary: str, through_message_id: int
    ) -> None:
        _, watermark = self.context_summaries.get(conversation_id, (None, 0))
        if through_message_id >= watermark:
            self.context_summaries[conversation_id] = (summary, through_message_id)
            self.summary_saves.append((conversation_id, summary, through_message_id))

    async def save_group_message(self, question: IncomingQuestion) -> None:
        self.saved_group_messages.append(question)

    async def list_group_members(self, chat_id: int) -> list[TelegramUserProfile]:
        self.group_member_calls.append(chat_id)
        if chat_id in self._group_members:
            return list(self._group_members[chat_id])
        return list(self._group_members_all)

    async def get_group_messages_for_recap(
        self, *, chat_id: int, days_back: int, limit: int
    ) -> list[dict[str, object]]:
        self.recap_calls.append(
            {"chat_id": chat_id, "days_back": days_back, "limit": limit}
        )
        cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, days_back))
        selected: list[dict[str, object]] = []
        for item in self.stored_group_messages:
            if item.get("telegram_chat_id") != chat_id:
                continue
            sent_at = item.get("sent_at")
            if isinstance(sent_at, datetime):
                moment = sent_at
                if moment.tzinfo is None:
                    moment = moment.replace(tzinfo=timezone.utc)
                if moment < cutoff:
                    continue
            selected.append(item)
        selected.sort(
            key=lambda item: (
                item.get("sent_at") or datetime.min.replace(tzinfo=timezone.utc),
                str(item.get("telegram_message_id", "")),
            )
        )
        results: list[dict[str, object]] = []
        for item in selected[: max(1, limit)]:
            user_id = item.get("telegram_user_id")
            sent_at = item.get("sent_at")
            results.append(
                {
                    "sent_at": sent_at.isoformat()
                    if isinstance(sent_at, datetime)
                    else str(sent_at or ""),
                    "user_id": user_id,
                    "name": item.get("name")
                    or item.get("username")
                    or str(user_id),
                    "username": item.get("username"),
                    "text": str(item.get("text") or item.get("content") or "")[:700],
                }
            )
        return results

    async def delete_messages_older_than(self, retention_days: int) -> dict[str, int]:
        self.delete_old_calls.append(retention_days)
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

        def is_old(value: object) -> bool:
            moment = value if isinstance(value, datetime) else None
            if moment is None:
                return False
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=timezone.utc)
            return moment < cutoff

        expired_conversation_ids = {
            item.get("conversation_id")
            for item in self.stored_messages
            if is_old(item.get("created_at"))
            and isinstance(item.get("conversation_id"), int)
        }
        summaries_cleared = 0
        for conversation_id in expired_conversation_ids:
            if isinstance(conversation_id, int):
                summary, _ = self.context_summaries.get(conversation_id, (None, 0))
                if summary is not None:
                    summaries_cleared += 1
                self.context_summaries[conversation_id] = (None, 0)
        messages_before = len(self.stored_messages)
        self.stored_messages = [
            item for item in self.stored_messages if not is_old(item.get("created_at"))
        ]
        group_before = len(self.stored_group_messages)
        self.stored_group_messages = [
            item
            for item in self.stored_group_messages
            if not is_old(item.get("sent_at"))
        ]
        conversations_before = len(self.stored_conversations)
        self.stored_conversations = [
            item
            for item in self.stored_conversations
            if item.get("has_messages") or not is_old(item.get("created_at"))
        ]
        return {
            "context_summaries": summaries_cleared,
            "messages": messages_before - len(self.stored_messages),
            "group_messages": group_before - len(self.stored_group_messages),
            "conversations": conversations_before - len(self.stored_conversations),
        }

    async def delete_user_data(self, user_id: int) -> dict[str, int]:
        self.deleted_user_ids.append(user_id)
        summaries_cleared = 0
        affected_conversations = {
            item.get("conversation_id")
            for item in self.stored_messages
            if item.get("telegram_user_id") == user_id
        }
        for conversation_id in affected_conversations:
            if isinstance(conversation_id, int):
                summary, _ = self.context_summaries.get(conversation_id, (None, 0))
                if summary is not None:
                    summaries_cleared += 1
                self.context_summaries[conversation_id] = (None, 0)
        messages_before = len(self.stored_messages)
        self.stored_messages = [
            item
            for item in self.stored_messages
            if item.get("telegram_user_id") != user_id
        ]
        group_before = len(self.stored_group_messages)
        self.stored_group_messages = [
            item
            for item in self.stored_group_messages
            if item.get("telegram_user_id") != user_id
        ]
        return {
            "conversation_summaries": summaries_cleared,
            "group_messages": group_before - len(self.stored_group_messages),
            "messages": messages_before - len(self.stored_messages),
            "user_preferences": 0,
            "users": 0,
        }

    async def search_chat_history(
        self,
        *,
        chat_id: int,
        current_user_id: int,
        days_back: int,
        participant_names: list[str],
        search_query: str,
        limit: int,
    ) -> list[dict[str, object]]:
        self.search_calls.append(
            {
                "chat_id": chat_id,
                "current_user_id": current_user_id,
                "days_back": days_back,
                "participant_names": list(participant_names),
                "search_query": search_query,
                "limit": limit,
            }
        )
        if self._search_error is not None:
            raise self._search_error
        return [dict(item) for item in self._search_results]


class FakeReminderRepository:
    """Menggantikan ReminderRepository dengan list in-memory."""

    def __init__(self) -> None:
        self.reminders: list[Reminder] = []
        self._next_id = 1

    async def create(
        self,
        *,
        owner_id: int,
        chat_id: int,
        thread_id: int,
        title: str,
        due_at: datetime,
        recurrence: Recurrence | None = None,
    ) -> Reminder:
        reminder = Reminder(
            id=self._next_id,
            owner_user_id=owner_id,
            chat_id=chat_id,
            thread_id=thread_id,
            title=title,
            due_at=due_at,
            recurrence=recurrence,
        )
        self._next_id += 1
        self.reminders.append(reminder)
        return reminder

    async def list_active(
        self, *, owner_id: int, chat_id: int, thread_id: int, limit: int, offset: int
    ) -> tuple[list[Reminder], int]:
        active = [
            item
            for item in self.reminders
            if item.owner_user_id == owner_id
            and item.chat_id == chat_id
            and item.thread_id == thread_id
            and item.status in ("pending", "sent")
        ]
        active.sort(key=lambda item: (item.due_at, item.id))
        return active[offset : offset + limit], len(active)

    async def get(self, reminder_id: int) -> Reminder | None:
        return next((item for item in self.reminders if item.id == reminder_id), None)

    async def _update(
        self, reminder_id: int, owner_id: int, **changes: object
    ) -> bool:
        for index, item in enumerate(self.reminders):
            if item.id != reminder_id or item.owner_user_id != owner_id:
                return False
            if item.status not in ("pending", "sent"):
                return False
            self.reminders[index] = replace(item, **changes)  # type: ignore[arg-type]
            return True
        return False

    async def set_status(self, reminder_id: int, owner_id: int, status: str) -> bool:
        return await self._update(reminder_id, owner_id, status=status)

    async def snooze(self, reminder_id: int, owner_id: int, due_at: datetime) -> bool:
        return await self._update(
            reminder_id, owner_id, status="pending", due_at=due_at, sent_at=None
        )

    async def reschedule(
        self, reminder_id: int, owner_id: int, next_due_at: datetime
    ) -> bool:
        return await self._update(
            reminder_id, owner_id, status="pending", due_at=next_due_at, sent_at=None
        )

    async def claim_due(self, now: datetime, limit: int) -> list[Reminder]:
        due = [
            item
            for item in self.reminders
            if item.status == "pending" and item.due_at <= now
        ]
        due.sort(key=lambda item: (item.due_at, item.id))
        claimed = due[:limit]
        for item in claimed:
            index = self.reminders.index(item)
            self.reminders[index] = replace(item, status="sent", sent_at=now)
        return claimed


class FakeAIResponder:
    """Mengembalikan AICompletion dari antrian yang disiapkan test."""

    def __init__(self, completions: Iterable[AICompletion] | None = None) -> None:
        self._completions = list(completions or [])
        self.calls: list[dict[str, object]] = []

    async def complete(
        self,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]],
        persona: str | None = None,
        is_admin: bool = False,
        web_search: bool = False,
    ) -> AICompletion:
        # Snapshot.deepcopy: use case mengubah list ``messages`` yang sama
        # antar-iterasi, jadi rekam salinannya agar assert melihat isi
        # pada saat panggilan dibuat.
        self.calls.append(
            {
                "messages": copy.deepcopy(messages),
                "tools": copy.deepcopy(tools),
                "persona": persona,
                "is_admin": is_admin,
                "web_search": web_search,
            }
        )
        if self._completions:
            return self._completions.pop(0)
        return AICompletion(text="jawaban default", tool_calls=[])


class FakeUserPreferencesRepository:
    """Menyimpan persona di dict biasa, bukan di MySQL."""

    def __init__(self, personas: dict[int, str] | None = None) -> None:
        self.personas = dict(personas or {})
        self.get_calls: list[int] = []
        self.set_calls: list[tuple[int, str | None]] = []

    async def get_persona(self, user_id: int) -> str | None:
        self.get_calls.append(user_id)
        return self.personas.get(user_id)

    async def set_persona(self, user_id: int, persona: str | None) -> None:
        self.set_calls.append((user_id, persona))
        if persona is None:
            self.personas.pop(user_id, None)
        else:
            self.personas[user_id] = persona


class FakeAudioTranscriber:
    """Mengembalikan transkrip yang disiapkan test, tanpa layanan AI."""

    def __init__(self, transcript: str = "halo dunia") -> None:
        self.transcript = transcript
        self.calls: list[dict[str, object]] = []

    async def transcribe(
        self, audio_data: bytes, filename: str, content_type: str
    ) -> str:
        self.calls.append(
            {
                "audio_data": audio_data,
                "filename": filename,
                "content_type": content_type,
            }
        )
        return self.transcript


class FakeChatAccessRepository:
    """Menggantikan ChatAccessRepository dengan data in-memory."""

    def __init__(
        self,
        *,
        users: Iterable[dict[str, object]] | None = None,
        chats: Iterable[dict[str, object]] | None = None,
        allowed_private_ids: Iterable[int] = (),
        allowed_group_ids: Iterable[int] = (),
        usernames: dict[str, int] | None = None,
    ) -> None:
        self._users = [dict(user) for user in users or []]
        self._chats = [dict(chat) for chat in chats or []]
        self._allowed_private_ids = set(allowed_private_ids)
        self._allowed_group_ids = set(allowed_group_ids)
        self._usernames = {
            name.lstrip("@").casefold(): chat_id
            for name, chat_id in (usernames or {}).items()
        }
        self.recorded_users: list[TelegramUserProfile] = []
        self.observed_groups: list[tuple[int, str | None]] = []
        self.set_access_calls: list[tuple[int, str, bool, int]] = []
        self.is_allowed_calls: list[tuple[int, str]] = []

    async def record_user(self, user: TelegramUserProfile) -> None:
        self.recorded_users.append(user)

    async def observe_group(self, chat_id: int, title: str | None) -> bool:
        self.observed_groups.append((chat_id, title))
        return chat_id in self._allowed_group_ids

    async def set_access(
        self, chat_id: int, chat_type: str, enabled: bool, granted_by: int
    ) -> None:
        self.set_access_calls.append((chat_id, chat_type, enabled, granted_by))

    async def is_allowed(self, chat_id: int, chat_type: str) -> bool:
        self.is_allowed_calls.append((chat_id, chat_type))
        if chat_type == "private":
            return chat_id in self._allowed_private_ids
        return chat_id in self._allowed_group_ids

    async def find_user_chat_id(self, username: str) -> int | None:
        return self._usernames.get(username.lstrip("@").casefold())

    async def list_chats(self) -> list[dict[str, object]]:
        return [dict(chat) for chat in self._chats]

    async def list_users(
        self, limit: int = 8, offset: int = 0
    ) -> tuple[list[dict[str, object]], int]:
        page = [dict(user) for user in self._users[offset : offset + limit]]
        return page, len(self._users)
