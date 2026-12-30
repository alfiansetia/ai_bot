"""Fake in-memory untuk port aplikasi.

Semua fake di sini tidak membuka koneksi apa pun: tidak ada MySQL,
tidak ada Telegram, dan tidak ada provider AI asli. Fake hanya
merekam panggilan dan mengembalikan jawaban yang sudah disiapkan
oleh test.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable

from app.domain.models import AICompletion, IncomingQuestion, TelegramUserProfile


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
    ) -> None:
        self._history = [dict(item) for item in history or []]
        self._search_results = [dict(item) for item in search_results or []]
        self._search_error = search_error
        self.conversation_id = conversation_id
        self.context_calls: list[tuple[IncomingQuestion, int]] = []
        self.saved_assistant: list[tuple[int, str]] = []
        self.saved_group_messages: list[IncomingQuestion] = []
        self.search_calls: list[dict[str, object]] = []

    async def get_context_and_save_user_message(
        self, question: IncomingQuestion, limit: int
    ) -> tuple[int, list[dict[str, str]]]:
        self.context_calls.append((question, limit))
        return self.conversation_id, [dict(item) for item in self._history]

    async def save_assistant_message(self, conversation_id: int, content: str) -> None:
        self.saved_assistant.append((conversation_id, content))

    async def save_group_message(self, question: IncomingQuestion) -> None:
        self.saved_group_messages.append(question)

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
