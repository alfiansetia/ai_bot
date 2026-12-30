"""Test build_reply_context_prompt (fungsi murni, tanpa Telegram)."""

import unittest

from app.presentation.telegram.formatting import (
    MAX_REPLIED_TEXT_CHARS,
    build_reply_context_prompt,
)


class TestBuildReplyContextPrompt(unittest.TestCase):
    def test_without_reply_prompt_unchanged(self) -> None:
        self.assertEqual(build_reply_context_prompt(None, "apa kabar?"), "apa kabar?")
        self.assertEqual(build_reply_context_prompt("  ", "apa kabar?"), "apa kabar?")

    def test_reply_prepends_quoted_message(self) -> None:
        result = build_reply_context_prompt("harga BTC turun", "kenapa?")
        self.assertIn('"""harga BTC turun"""', result)
        self.assertIn("Pertanyaan saya: kenapa?", result)

    def test_reply_without_question_asks_to_explain(self) -> None:
        result = build_reply_context_prompt("pesan penting", "")
        self.assertIn('"""pesan penting"""', result)
        self.assertIn("Jelaskan pesan yang saya balas ini.", result)

    def test_long_reply_is_truncated(self) -> None:
        result = build_reply_context_prompt("x" * 5000, "ringkas")
        self.assertIn("x" * MAX_REPLIED_TEXT_CHARS, result)
        self.assertNotIn("x" * (MAX_REPLIED_TEXT_CHARS + 1), result)


if __name__ == "__main__":
    unittest.main()
