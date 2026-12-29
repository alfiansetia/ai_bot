from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    telegram_bot_token: str = ""
    admin_user_ids: str = ""

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_database: str = "telegram_ai_bot"
    mysql_user: str = "root"
    mysql_password: str = ""

    ai_provider: str = ""
    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"
    transcription_base_url: str = ""
    transcription_model: str = "whisper-1"
    context_message_limit: int = 10
    log_level: str = "INFO"
    request_timeout_seconds: float = 60.0
    max_voice_bytes: int = 20 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def allowed_admin_ids(self) -> set[int]:
        ids: set[int] = set()
        for value in self.admin_user_ids.split(","):
            value = value.strip()
            if value:
                try:
                    ids.add(int(value))
                except ValueError as error:
                    raise ValueError(
                        "ADMIN_USER_IDS harus berisi Telegram user ID numerik, dipisahkan koma"
                    ) from error
        return ids


settings = Settings()
