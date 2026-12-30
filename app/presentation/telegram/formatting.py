"""Formatting respons AI menjadi HTML Telegram."""

import html
import re


def format_ai_response(text: str) -> str:
    """Render common Markdown emphasis as Telegram HTML without trusting raw HTML."""
    escaped = html.escape(text)
    replacements = (
        (r"\*\*(.+?)\*\*", r"<b>\1</b>"),
        (r"__(.+?)__", r"<b>\1</b>"),
        (r"~~(.+?)~~", r"<s>\1</s>"),
        (r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>"),
        (r"(?<!_)_([^_\n]+)_(?!_)", r"<i>\1</i>"),
        (r"`([^`\n]+)`", r"<code>\1</code>"),
    )
    for pattern, replacement in replacements:
        escaped = re.sub(pattern, replacement, escaped)
    return escaped
