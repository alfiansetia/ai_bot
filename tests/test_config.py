"""Test parsing konfigurasi. Dilewati bila pydantic-settings belum terpasang."""

import importlib.util
import unittest

HAS_PYDANTIC_SETTINGS = importlib.util.find_spec("pydantic_settings") is not None

if HAS_PYDANTIC_SETTINGS:
    from app.config import Settings
else:  # pragma: no cover - hanya untuk registrasi skip di bawah
    Settings = None  # type: ignore[assignment]


@unittest.skipUnless(HAS_PYDANTIC_SETTINGS, "pydantic-settings belum terinstal")
class TestAllowedAdminIds(unittest.TestCase):
    def make_settings(self, admin_user_ids: str = " ", **overrides: object) -> "Settings":
        # _env_file=None:_abaikan .env lokal agar test deterministik dan
        # tidak membaca kredensial apa pun dari mesin pengembang.
        values: dict[str, object] = {
            "telegram_bot_token": "token-uji",
            "ai_api_key": "key-uji",
            "webhook_base_url": "https://bot.example.com",
            "webhook_secret_token": "secret-uji",
            "admin_user_ids": admin_user_ids,
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    def test_parses_comma_separated_ids(self) -> None:
        settings = self.make_settings("123, 456,,789 ")
        self.assertEqual(settings.allowed_admin_ids, {123, 456, 789})

    def test_empty_value_means_no_admins(self) -> None:
        self.assertEqual(self.make_settings("").allowed_admin_ids, set())
        self.assertEqual(self.make_settings("   ").allowed_admin_ids, set())

    def test_non_numeric_id_is_rejected(self) -> None:
        settings = self.make_settings("123,bukan-angka")
        with self.assertRaisesRegex(ValueError, "ADMIN_USER_IDS"):
            _ = settings.allowed_admin_ids


@unittest.skipUnless(HAS_PYDANTIC_SETTINGS, "pydantic-settings belum terinstal")
class TestRequireConfigured(unittest.TestCase):
    def make_settings(self, **overrides: object) -> "Settings":
        values: dict[str, object] = {
            "telegram_bot_token": "token-uji",
            "ai_api_key": "key-uji",
            "webhook_base_url": "https://bot.example.com",
            "webhook_secret_token": "secret-uji",
            "admin_user_ids": "123456789",
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    def test_valid_configuration_passes(self) -> None:
        self.make_settings().require_configured()

    def test_missing_secrets_are_reported_together(self) -> None:
        settings = self.make_settings(telegram_bot_token="", ai_api_key="  ")
        with self.assertRaisesRegex(ValueError, "TELEGRAM_BOT_TOKEN wajib diisi") as ctx:
            settings.require_configured()
        self.assertIn("AI_API_KEY wajib diisi", str(ctx.exception))

    def test_non_https_webhook_url_is_rejected(self) -> None:
        settings = self.make_settings(webhook_base_url="http://bot.example.com")
        with self.assertRaisesRegex(ValueError, "WEBHOOK_BASE_URL harus berupa URL HTTPS"):
            settings.require_configured()

    def test_webhook_path_must_start_with_slash(self) -> None:
        settings = self.make_settings(webhook_path="telegram/webhook")
        with self.assertRaisesRegex(ValueError, "WEBHOOK_PATH harus dimulai dengan '/'"):
            settings.require_configured()

    def test_webhook_secret_with_invalid_characters_is_rejected(self) -> None:
        settings = self.make_settings(webhook_secret_token="rahasia!@#")
        with self.assertRaisesRegex(ValueError, "WEBHOOK_SECRET_TOKEN wajib"):
            settings.require_configured()

    def test_invalid_admin_ids_are_reported(self) -> None:
        settings = self.make_settings(admin_user_ids="satu,dua")
        with self.assertRaisesRegex(ValueError, "ADMIN_USER_IDS"):
            settings.require_configured()

    def test_empty_mysql_password_is_allowed_for_local_dev(self) -> None:
        # Laragon/MySQL lokal sering tanpa password; kegagalan koneksi
        # akan muncul saat startup container, bukan di validasi ini.
        self.make_settings(mysql_password="").require_configured()

    def test_default_retention_is_365_days(self) -> None:
        self.assertEqual(self.make_settings().data_retention_days, 365)


if __name__ == "__main__":
    unittest.main()
