"""Formatting respons AI menjadi HTML Telegram."""

import html
import re

MAX_REPLIED_TEXT_CHARS = 2000


def build_reply_context_prompt(replied_text: str | None, prompt: str) -> str:
    """Sertakan isi pesan yang dibalas sebagai konteks khusus pada pertanyaan.

    Tanpa pesan balasan, prompt dikembalikan apa adanya. Bila pengguna hanya
    membalas/mention tanpa pertanyaan, beri instruksi default agar pesan itu
    dijelaskan.
    """
    quoted = (replied_text or "").strip()
    if not quoted:
        return prompt
    effective = prompt.strip() or "Jelaskan pesan yang saya balas ini."
    return (
        "Pesan yang dibalas:\n"
        f'"""{quoted[:MAX_REPLIED_TEXT_CHARS]}"""\n\n'
        f"Pertanyaan saya: {effective}"
    )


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
