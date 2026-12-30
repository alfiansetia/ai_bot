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
    def make_settings(self, admin_user_ids: str) -> "Settings":
        # _env_file=None:_abaikan .env lokal agar test deterministik dan
        # tidak membaca kredensial apa pun dari mesin pengembang.
        return Settings(_env_file=None, admin_user_ids=admin_user_ids)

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


if __name__ == "__main__":
    unittest.main()
