"""Test build_menu/build_section_text (fungsi murni; tidak mengirim apa pun)."""

import unittest

from app.presentation.telegram.menu import build_menu, build_section_text


class TestBuildMenu(unittest.TestCase):
    def test_without_welcome_starts_with_menu_title(self) -> None:
        menu = build_menu("Penguji")
        self.assertTrue(menu.startswith("<b>Menu — kemampuan bot</b>"))
        self.assertNotIn("Halo,", menu)

    def test_menu_lists_main_features_and_commands(self) -> None:
        menu = build_menu("Penguji")
        for expected in (
            "Pengingat",
            "<code>/remind 30m &lt;teks&gt;</code>",
            "<code>/search</code>",
            "<code>/transcribe</code>",
            "<code>/persona</code>",
            "tombol",
            "command lama tetap bisa dipakai",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, menu)

    def test_section_texts_keep_feature_details(self) -> None:
        self.assertIn("<code>/search kata kunci</code>", build_section_text("search") or "")
        self.assertIn("maksimal 90 hari dan 100 pesan", build_section_text("rekap") or "")
        self.assertIn("<code>/allowchat</code>", build_section_text("akses") or "")
        self.assertIn("Grup baru nonaktif", build_section_text("akses") or "")
        self.assertIsNone(build_section_text("bukan-bagian"))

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
