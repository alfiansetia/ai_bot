"""Test keamanan endpoint webhook tanpa database dan tanpa Telegram.

``TestClient`` dipakai *tanpa* context manager, sehingga lifespan
aplikasi tidak pernah jalan: tidak ada ``ApplicationContainer.start()``
(tidak ada koneksi MySQL) dan tidak ada ``bot.set_webhook`` (tidak ada
panggilan ke Telegram). Request dengan secret yang salah ditolak
sebelum tracker/bot tersentuh.

Dilewati bila dependensi runtime (aiogram/fastapi/httpx/aiomysql)
belum terpasang.
"""

import importlib.util
import unittest

REQUIRED_MODULES = ("aiogram", "fastapi", "httpx", "aiomysql")
HAS_WEBHOOK_DEPS = all(importlib.util.find_spec(name) is not None for name in REQUIRED_MODULES)

if HAS_WEBHOOK_DEPS:
    from fastapi.testclient import TestClient

    from app.presentation.webhook import server as webhook_server
else:  # pragma: no cover - hanya untuk registrasi skip di bawah
    TestClient = None  # type: ignore[assignment]
    webhook_server = None  # type: ignore[assignment]


@unittest.skipUnless(HAS_WEBHOOK_DEPS, "dependensi webhook belum terinstal")
class TestWebhookEndpoint(unittest.TestCase):
    SECRET = "test-secret-token"

    def setUp(self) -> None:
        self._original_secret = webhook_server.settings.webhook_secret_token
        webhook_server.settings.webhook_secret_token = self.SECRET
        self.addCleanup(self._restore_secret)
        # Tanpa ``with``: lifespan tidak dijalankan.
        self.client = TestClient(webhook_server.app)
        self.webhook_path = webhook_server.settings.webhook_path

    def _restore_secret(self) -> None:
        webhook_server.settings.webhook_secret_token = self._original_secret

    def test_healthz_without_lifespan_or_database(self) -> None:
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_wrong_secret_is_forbidden(self) -> None:
        response = self.client.post(
            self.webhook_path,
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "bukan-secret"},
        )
        self.assertEqual(response.status_code, 403)

    def test_missing_secret_is_forbidden(self) -> None:
        response = self.client.post(self.webhook_path, json={"update_id": 1})
        self.assertEqual(response.status_code, 403)

    def test_correct_secret_with_invalid_json_is_bad_request(self) -> None:
        # Payload tidak valid ditolak sebelum bot/tracker dipakai.
        response = self.client.post(
            self.webhook_path,
            content="bukan-json",
            headers={
                "X-Telegram-Bot-Api-Secret-Token": self.SECRET,
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
