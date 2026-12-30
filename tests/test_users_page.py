"""Test render_users_page dengan FakeChatAccessRepository (tanpa database).

Dilewati bila aiogram belum terpasang, karena modul users_page
mengimpor tipe keyboard aiogram.
"""

import importlib.util
import unittest

HAS_AIOGRAM = importlib.util.find_spec("aiogram") is not None

if HAS_AIOGRAM:
    from app.presentation.telegram.users_page import render_users_page
else:  # pragma: no cover - hanya untuk registrasi skip di bawah
    render_users_page = None  # type: ignore[assignment]

from tests.fakes import FakeChatAccessRepository


def make_user(user_id: int, **overrides: object) -> dict[str, object]:
    user: dict[str, object] = {
        "telegram_user_id": user_id,
        "first_name": f"User{user_id}",
        "last_name": None,
        "username": f"user{user_id}",
        "private_allowed": False,
    }
    user.update(overrides)
    return user


def all_buttons(keyboard) -> list:
    return [button for row in keyboard.inline_keyboard for button in row]


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestRenderUsersPage(unittest.IsolatedAsyncioTestCase):
    async def test_empty_repository(self) -> None:
        chat_access = FakeChatAccessRepository()
        text, keyboard, total = await render_users_page(
            chat_access, 0, admin_ids=set()
        )
        self.assertEqual(text, "<b>Belum ada user yang tercatat.</b>")
        self.assertEqual(total, 0)
        self.assertEqual(all_buttons(keyboard), [])

    async def test_statuses_and_action_buttons(self) -> None:
        chat_access = FakeChatAccessRepository(
            users=[
                {
                    "telegram_user_id": 1,
                    "first_name": "Super",
                    "last_name": "Admin",
                    "username": "boss",
                    "private_allowed": True,
                },
                {
                    "telegram_user_id": 2,
                    "first_name": "<b>Evil</b>",
                    "last_name": None,
                    "username": "evil",
                    "private_allowed": True,
                },
                {
                    "telegram_user_id": 3,
                    "first_name": None,
                    "last_name": None,
                    "username": None,
                    "private_allowed": False,
                },
            ]
        )

        text, keyboard, total = await render_users_page(
            chat_access, 0, admin_ids={1}
        )

        self.assertEqual(total, 3)
        self.assertIn("<b>User tercatat</b> — 3 total", text)
        self.assertIn("<b>Super Admin</b> (@boss)", text)
        self.assertIn("👑 superadmin", text)
        # Nama HTML dari profil Telegram harus di-escape.
        self.assertIn("&lt;b&gt;Evil&lt;/b&gt;", text)
        self.assertIn("✅ private aktif", text)
        self.assertIn("<b>Tanpa nama</b> (tanpa username)", text)
        self.assertIn("⛔ private belum aktif", text)

        buttons = all_buttons(keyboard)
        callbacks = [button.callback_data for button in buttons]
        # Superadmin tidak mendapat tombol grant/revoke.
        self.assertNotIn("users:revoke:1:0", callbacks)
        self.assertNotIn("users:grant:1:0", callbacks)
        self.assertIn("users:revoke:2:0", callbacks)
        self.assertIn("users:grant:3:0", callbacks)
        self.assertEqual(buttons[0].text, "Cabut akses: @evil")
        self.assertEqual(buttons[1].text, "Grant private: tanpa username")

    async def test_pagination_navigation(self) -> None:
        users = [make_user(100 + i) for i in range(20)]
        chat_access = FakeChatAccessRepository(users=users)

        _, keyboard, total = await render_users_page(chat_access, 0, admin_ids=set())
        self.assertEqual(total, 20)
        callbacks = [button.callback_data for button in all_buttons(keyboard)]
        self.assertIn("users:page:8", callbacks)
        self.assertNotIn("users:page:0", callbacks)

        _, keyboard, _ = await render_users_page(chat_access, 8, admin_ids=set())
        callbacks = [button.callback_data for button in all_buttons(keyboard)]
        self.assertIn("users:page:0", callbacks)
        self.assertIn("users:page:16", callbacks)

        _, keyboard, _ = await render_users_page(chat_access, 16, admin_ids=set())
        callbacks = [button.callback_data for button in all_buttons(keyboard)]
        self.assertIn("users:page:8", callbacks)
        self.assertNotIn("users:page:24", callbacks)


if __name__ == "__main__":
    unittest.main()
