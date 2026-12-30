"""Test format_ai_response (fungsi murni; tidak mengirim apa pun ke Telegram).

Dilewati bila aiogram belum terpasang, karena modul handler mengimpornya.
"""

import importlib.util
import unittest

HAS_AIOGRAM = importlib.util.find_spec("aiogram") is not None

if HAS_AIOGRAM:
    from app.presentation.telegram.formatting import format_ai_response
else:  # pragma: no cover - hanya untuk registrasi skip di bawah
    format_ai_response = None  # type: ignore[assignment]


@unittest.skipUnless(HAS_AIOGRAM, "aiogram belum terinstal")
class TestFormatAiResponse(unittest.TestCase):
    def test_plain_text_unchanged(self) -> None:
        self.assertEqual(format_ai_response("halo apa kabar"), "halo apa kabar")

    def test_raw_html_is_escaped(self) -> None:
        result = format_ai_response("<b>berani</b> & <script>alert(1)</script>")
        self.assertNotIn("<script>", result)
        self.assertIn("&lt;script&gt;", result)
        self.assertIn("&amp;", result)

    def test_common_markdown_emphasis_becomes_telegram_html(self) -> None:
        cases = {
            "**tebal**": "<b>tebal</b>",
            "__tebal__": "<b>tebal</b>",
            "*miring*": "<i>miring</i>",
            "_miring_": "<i>miring</i>",
            "`kode`": "<code>kode</code>",
            "~~coret~~": "<s>coret</s>",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(format_ai_response(source), expected)


if __name__ == "__main__":
    unittest.main()
