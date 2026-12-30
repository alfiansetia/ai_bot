"""Input lanjutan wizard (ForceReply) tanpa FSM aiogram.

Bot mengirim prompt dengan ``ForceReply`` lalu mencatat ``message_id``
prompt itu. Pesan balasan berikutnya dari user yang sama di chat yang
sama hanya diterima sebagai input wizard bila membalas prompt tersebut
persis (dicek via ``reply_to_message``), jadi chat biasa tidak tertelan
sebagai input. State hanya di memori proses (bot diasumsikan satu
instance; lihat PRD) dan kedaluwarsa setelah ``TTL_SECONDS`` — restart
di tengah wizard paling buruk membuat user mengulang dari awal.
"""

import logging
import time
from dataclasses import dataclass, field

from aiogram.filters import BaseFilter
from aiogram.types import Message

logger = logging.getLogger(__name__)


@dataclass
class PendingInput:
    kind: str
    prompt_message_id: int
    payload: dict[str, object] = field(default_factory=dict)
    expires_at: float = 0.0


class PendingInputStore:
    TTL_SECONDS = 600.0

    def __init__(self) -> None:
        self._entries: dict[tuple[int, int], PendingInput] = {}

    def begin(
        self,
        *,
        chat_id: int,
        user_id: int,
        kind: str,
        prompt_message_id: int,
        payload: dict[str, object] | None = None,
    ) -> None:
        self._entries[(chat_id, user_id)] = PendingInput(
            kind=kind,
            prompt_message_id=prompt_message_id,
            payload=dict(payload or {}),
            expires_at=time.monotonic() + self.TTL_SECONDS,
        )

    def _match(
        self, message: Message, kinds: set[str] | None
    ) -> PendingInput | None:
        if message.from_user is None or message.reply_to_message is None:
            return None
        key = (message.chat.id, message.from_user.id)
        entry = self._entries.get(key)
        if entry is None:
            return None
        if entry.expires_at < time.monotonic():
            self._entries.pop(key, None)
            return None
        if kinds is not None and entry.kind not in kinds:
            return None
        if entry.prompt_message_id != message.reply_to_message.message_id:
            return None
        return entry

    def matches(self, message: Message, kinds: set[str]) -> bool:
        return self._match(message, kinds) is not None

    def pop(self, message: Message, kinds: set[str]) -> PendingInput | None:
        entry = self._match(message, kinds)
        if entry is not None and message.from_user is not None:
            self._entries.pop((message.chat.id, message.from_user.id), None)
        return entry

    def clear(self, chat_id: int, user_id: int) -> None:
        self._entries.pop((chat_id, user_id), None)


class PendingInputFilter(BaseFilter):
    """Filter pesan yang merupakan balasan ke prompt wizard yang aktif."""

    def __init__(self, store: PendingInputStore, kinds: set[str]) -> None:
        self.store = store
        self.kinds = kinds

    async def __call__(self, message: Message) -> bool:
        return self.store.matches(message, self.kinds)
