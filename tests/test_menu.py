"""Test build_menu (fungsi murni; tidak mengirim apa pun ke Telegram)."""

import unittest

from app.presentation.telegram.menu import build_menu


class TestBuildMenu(unittest.TestCase):
    def test_without_welcome_starts_with_menu_title(self) -> None:
        menu = build_menu("Penguji")
        self.assertTrue(menu.startswith("<b>Menu — kemampuan bot</b>"))
        self.assertNotIn("Halo,", menu)

    def test_menu_lists_main_features_and_commands(self) -> None:
        menu = build_menu("Penguji")
        for expected in (
            "<b>1. Chat dan tanya jawab</b>",
            "<code>/search kata kunci</code>",
            "Balas pesan lain lalu mention saya",
            "<code>/transcribe</code>",
            "<code>/rekap</code>",
            "<code>/deletedata</code>",
            "admin bot",
            "<code>/persona</code>",
            "<code>/allowchat</code>",
            "Grup baru nonaktif sampai admin menjalankan",
            "maksimal 90 hari dan 100 pesan",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, menu)

    def test_welcome_prefix_and_escaped_name_prepended(self) -> None:
        menu = build_menu(
            "Penguji <script>",
            include_welcome=True,
            welcome_prefix="<b>Profil Telegram</b>\n\n",
        )
        self.assertTrue(menu.startswith("<b>Profil Telegram</b>"))
        self.assertIn("Halo, <b>Penguji &lt;script&gt;</b>!", menu)
        self.assertNotIn("<script>", menu)
        self.assertIn("<b>Menu — kemampuan bot</b>", menu)


if __name__ == "__main__":
    unittest.main()
