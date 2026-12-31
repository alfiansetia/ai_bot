"""Formatting respons AI menjadi HTML Telegram."""

import html
import re
from collections.abc import Sequence

from app.domain.models import UserMention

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


def _apply_mentions(
    rendered: str, mentions: Sequence[UserMention]
) -> tuple[str, list[str]]:
    """Ganti kemunculan pertama tiap alias dengan placeholder mention.

    Placeholder dipulihkan menjadi ``<a href="tg://user?id=...">`` setelah
    Markdown dirender, supaya format Markdown (mis. underscore pada
    username) tidak merusak tag mention.
    """
    anchors: list[str] = []
    for mention in mentions:
        aliases = sorted(
            {alias.strip() for alias in mention.aliases if alias.strip()},
            key=len,
            reverse=True,
        )
        for alias in aliases:
            pattern = re.compile(
                rf"(?<![\w@<]){re.escape(html.escape(alias))}(?![\w])",
                re.IGNORECASE,
            )

            def replace(match: re.Match[str]) -> str:
                placeholder = f"\ue000{len(anchors)}\ue001"
                # Tampilkan @username bila ada agar terlihat jelas sebagai
                # mention; tanpa username, nama adalah satu-satunya label
                # yang bisa dipakai tautan tg://user?id=... .
                label = (
                    html.escape(f"@{mention.username.lstrip('@')}")
                    if mention.username
                    else match.group(0)
                )
                anchors.append(
                    f'<a href="tg://user?id={mention.user_id}">{label}</a>'
                )
                return placeholder

            rendered, replacements = pattern.subn(replace, rendered, count=1)
            if replacements:
                break
    return rendered, anchors


def format_ai_response(
    text: str, mentions: Sequence[UserMention] = ()
) -> str:
    """Render common Markdown emphasis as Telegram HTML without trusting raw HTML.

    Nama/``@username`` anggota grup pada ``mentions`` yang muncul di teks
    diubah menjadi mention Telegram asli agar orangnya menerima notifikasi.
    """
    escaped = html.escape(text)
    anchors: list[str] = []
    if mentions:
        escaped, anchors = _apply_mentions(escaped, mentions)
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
    for index, anchor in enumerate(anchors):
        escaped = escaped.replace(f"\ue000{index}\ue001", anchor)
    return escaped
