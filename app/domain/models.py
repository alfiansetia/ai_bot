from dataclasses import dataclass


@dataclass(frozen=True)
class TelegramUserProfile:
    user_id: int
    username: str | None
    first_name: str | None
    last_name: str | None
    language_code: str | None


@dataclass(frozen=True)
class IncomingQuestion:
    chat_id: int
    thread_id: int
    telegram_message_id: int
    user: TelegramUserProfile
    text: str
    allow_history_search: bool = False
    is_admin: bool = False
    force_web_search: bool = False


@dataclass(frozen=True)
class Answer:
    conversation_id: int
    text: str


@dataclass(frozen=True)
class AICompletion:
    text: str | None
    tool_calls: list[dict[str, object]]
