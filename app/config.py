import re

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.domain.timezones import resolve_timezone


class Settings(BaseSettings):
    telegram_bot_token: str = ""
    admin_user_ids: str = ""
    webhook_base_url: str = ""
    webhook_path: str = "/telegram/webhook"
    webhook_secret_token: str = ""
    webhook_drop_pending_updates: bool = False
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    trusted_proxy_ips: str = "127.0.0.1"

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_database: str = "telegram_ai_bot"
    mysql_user: str = "root"
    mysql_password: str = ""

    ai_provider: str = ""
    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"
    web_search_model: str = "gpt-6.3-astra"
    transcription_base_url: str = ""
    transcription_model: str = "whisper-1"
    context_message_limit: int = 10
    context_token_budget: int = 8000
    rate_limit_max_requests: int = 20
    rate_limit_window_seconds: float = 60.0
    data_retention_days: int = 365
    retention_cleanup_interval_hours: float = 24.0
    # Zona waktu penafsiran jam pengingat (disimpan sebagai UTC di DB).
    reminder_timezone: str = "Asia/Jakarta"
    reminder_poll_seconds: float = 30.0
    log_level: str = "INFO"
    request_timeout_seconds: float = 60.0
    max_voice_bytes: int = 20 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def require_configured(self) -> None:
        """Gagal lebih awal bila konfigurasi wajib belum valid.

        Dipanggil saat startup (bukan saat Settings dibuat) agar
        modul dapat diimpor oleh test/alat tanpa kredensial asli.
        """
        errors: list[str] = []
        if not self.telegram_bot_token.strip():
            errors.append("TELEGRAM_BOT_TOKEN wajib diisi")
        if not self.ai_api_key.strip():
            errors.append("AI_API_KEY wajib diisi")
        if not self.webhook_base_url.startswith("https://"):
            errors.append("WEBHOOK_BASE_URL harus berupa URL HTTPS publik")
        if not self.webhook_path.startswith("/"):
            errors.append("WEBHOOK_PATH harus dimulai dengan '/'")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", self.webhook_secret_token):
            errors.append(
                "WEBHOOK_SECRET_TOKEN wajib 1-256 karakter: huruf, angka, '_' atau '-'"
            )
        if self.context_token_budget <= 0:
            errors.append("CONTEXT_TOKEN_BUDGET harus lebih besar dari 0")
        if self.rate_limit_max_requests <= 0:
            errors.append("RATE_LIMIT_MAX_REQUESTS harus lebih besar dari 0")
        if self.rate_limit_window_seconds <= 0:
            errors.append("RATE_LIMIT_WINDOW_SECONDS harus lebih besar dari 0")
        if self.data_retention_days < 1:
            errors.append("DATA_RETENTION_DAYS minimal 1")
        if self.retention_cleanup_interval_hours <= 0:
            errors.append("RETENTION_CLEANUP_INTERVAL_HOURS harus lebih besar dari 0")
        if self.reminder_poll_seconds <= 0:
            errors.append("REMINDER_POLL_SECONDS harus lebih besar dari 0")
        try:
            resolve_timezone(self.reminder_timezone)
        except ValueError as error:
            errors.append(f"REMINDER_TIMEZONE tidak valid: {error}")
        try:
            _ = self.allowed_admin_ids
        except ValueError as error:
            errors.append(str(error))
        if errors:
            raise ValueError(
                "Konfigurasi belum valid:\n- " + "\n- ".join(errors)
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
