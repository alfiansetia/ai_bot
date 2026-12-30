"""Teks menu bot: hub singkat + teks per bagian (keyboard di menu_keyboards)."""

import html

MENU_SECTIONS = ("chat", "search", "rekap", "voice", "akses")


def build_menu(
    display_name: str,
    *,
    include_welcome: bool = False,
    welcome_prefix: str = "",
) -> str:
    welcome = (
        welcome_prefix
        + f"Halo, <b>{html.escape(display_name)}</b>! "
        "Bot AI sudah aktif. Pilih tombol di bawah atau tetap pakai command "
        "seperti biasa.\n\n"
        if include_welcome
        else ""
    )
    return welcome + (
        "<b>Menu — kemampuan bot</b>\n\n"
        "💬 Tanya jawab AI di private dan grup\n"
        "🔍 Cari info terbaru di web dengan <code>/search</code>\n"
        "📅 Pengingat dengan <code>/remind 30m &lt;teks&gt;</code> atau tombol Reminder\n"
        "🎭 Gaya jawabanmu dengan <code>/persona</code>\n"
        "🎤 Transkrip voice note dengan <code>/transcribe</code>\n\n"
        "Semua command lama tetap bisa dipakai persis seperti sebelumnya."
    )


def build_section_text(section: str) -> str | None:
    """Teks satu bagian menu generik; None bila bagian tidak dikenal.

    Bagian persona/reminder tidak lewat sini karena panelnya butuh data
    per user dan ditangani modulnya masing-masing.
    """
    sections = {
        "chat": (
            "<b>💬 Chat dan tanya jawab</b>\n\n"
            "• Private: kirim pesan teks langsung untuk bertanya.\n"
            "• Grup: mention <code>@NamaBot pertanyaan</code> atau pakai "
            "<code>/ask pertanyaan</code>; non-superadmin memakai guardrail.\n"
            "• Balas pesan lain lalu mention saya soal pesan itu, misalnya "
            "<code>@NamaBot jelaskan ini</code> sebagai balasan.\n"
            "• Voice note di private langsung ditranskrip dan dijawab; "
            "di grup balas dengan <code>/transcribe</code>."
        ),
        "search": (
            "<b>🔍 Cari informasi terbaru di web</b>\n\n"
            "• <code>/search kata kunci</code> di chat yang sudah diizinkan.\n"
            "• Pertanyaan yang menyebut berita/info “terbaru”, “hari ini”, "
            "atau “sekarang” memicu pencarian otomatis.\n"
            "• Jawaban menyertakan sumber jika tersedia."
        ),
        "rekap": (
            "<b>📋 Rekap chat grup (admin bot)</b>\n\n"
            "• <code>/rekap</code> — rekap sehari terakhir; "
            "<code>/rekap 7 hari</code> untuk rentang lain.\n"
            "• Mention saya dan minta rekap, misalnya "
            "<code>@NamaBot rekap obrolan selama 7 hari terakhir</code>.\n"
            "• Hanya untuk grup asal tempat command dipanggil; "
            "maksimal 90 hari dan 100 pesan."
        ),
        "voice": (
            "<b>🎤 Transkrip voice</b>\n\n"
            "• Private: kirim voice note langsung untuk ditranskrip dan dijawab.\n"
            "• Grup: balas voice note dengan <code>/transcribe</code>.\n"
            "• Teks transkrip ditampilkan; audio diproses sementara di memori, "
            "tidak disimpan ke disk."
        ),
        "akses": (
            "<b>👥 Kontrol akses chat (admin bot)</b>\n\n"
            "• <code>/chats</code> — daftar grup yang terdeteksi dan private yang diizinkan.\n"
            "• <code>/users</code> — daftar user yang tercatat (superadmin, private), "
            "dengan tombol grant/cabut akses.\n"
            "• <code>/chatid</code> — tampilkan ID chat saat ini.\n"
            "• <code>/allowchat</code> / <code>/denychat</code> — aktifkan/nonaktifkan "
            "grup ini; di private sertakan ID atau <code>@username</code>.\n"
            "• <code>/deletedata</code> — hapus data milikmu sendiri.\n\n"
            "Grup baru nonaktif sampai admin menjalankan <code>/allowchat</code> di sana."
        ),
    }
    return sections.get(section)
