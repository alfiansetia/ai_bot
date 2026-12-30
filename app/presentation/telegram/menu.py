"""Teks menu bot yang ditampilkan oleh command /start dan /menu."""

import html


def build_menu(
    display_name: str,
    *,
    include_welcome: bool = False,
    welcome_prefix: str = "",
) -> str:
    welcome = (
        welcome_prefix
        + f"Halo, <b>{html.escape(display_name)}</b>! "
        "Bot AI sudah aktif. Berikut kemampuan yang tersedia:\n\n"
        if include_welcome
        else ""
    )
    return welcome + (
        "<b>Menu — kemampuan bot</b>\n\n"
        "<b>1. Chat dan tanya jawab</b>\n"
        "• Private: user yang sudah diizinkan bisa mengirim pesan teks langsung.\n"
        "• Grup: semua anggota bisa mention <code>@NamaBot pertanyaan</code> untuk "
        "pertanyaan umum. Non-admin memakai guardrail tambahan.\n"
        "• Semua anggota grup aktif bisa memakai <code>/ask pertanyaan</code>; "
        "non-superadmin tetap memakai guardrail.\n"
        "• Balas pesan lain lalu mention saya soal pesan itu, misalnya "
        "<code>@NamaBot jelaskan ini</code> sebagai balasan.\n\n"
        "<b>2. Cari informasi terbaru di web</b>\n"
        "• Gunakan <code>/search kata kunci</code> di chat yang sudah diizinkan.\n"
        "• Pertanyaan yang menyebut berita/info “terbaru”, “hari ini”, atau “sekarang” "
        "akan memicu pencarian otomatis.\n"
        "• Jawaban menyertakan sumber jika tersedia.\n\n"
        "<b>3. Rekap chat grup (admin)</b>\n"
        "• <code>/rekap</code> — rekap pesan grup tercatat sehari terakhir; "
        "tambah jumlah hari, misalnya <code>/rekap 7 hari</code>.\n"
        "• Mention saya dan minta rekap, misalnya "
        "<code>@NamaBot rekap obrolan saya dan ABC selama 7 hari terakhir</code>.\n"
        "• Pencarian hanya untuk grup asal; maksimal 90 hari dan 100 pesan.\n\n"
        "<b>4. Transkrip voice</b>\n"
        "• Private: kirim voice note langsung untuk ditranskrip dan dijawab.\n"
        "• Grup: balas voice note dengan <code>/transcribe</code>.\n"
        "• Teks transkrip ditampilkan; audio diproses sementara di memori.\n\n"
        "<b>5. Persona pribadi</b>\n"
        "• <code>/persona</code> — lihat persona saat ini.\n"
        "• <code>/persona gaya yang diinginkan</code> — atur gaya jawaban pribadi.\n"
        "• <code>/persona reset</code> — hapus persona dan kembali ke default.\n\n"
        "<b>6. Kontrol akses chat (admin)</b>\n"
        "• <code>/chats</code> — daftar grup yang terdeteksi dan private yang diizinkan.\n"
        "• <code>/users</code> — daftar user yang tercatat (superadmin, private).\n"
        "• <code>/chatid</code> — tampilkan ID chat saat ini.\n"
        "• <code>/allowchat</code> / <code>/denychat</code> — atur grup ini; "
        "di private sertakan ID atau <code>@username</code>.\n\n"
        "Grup baru nonaktif sampai admin menjalankan <code>/allowchat</code> di sana.\n\n"
        "<b>Command yang tersedia</b>\n"
        "• <code>/menu</code> — tampilkan menu ini.\n"
        "• <code>/start</code> — mulai bot dan tampilkan menu.\n"
        "• <code>/ask pertanyaan</code> — tanya di chat yang sudah diizinkan.\n"
        "• <code>/search kata kunci</code> — cari web di chat yang sudah diizinkan.\n"
        "• <code>/transcribe</code> — balas voice note di grup untuk transkripsi.\n"
        "• <code>/rekap [hari]</code> — rekap obrolan grup tercatat (admin bot).\n"
        "• <code>/deletedata</code> — hapus riwayat, persona, dan profil kamu dari bot.\n"
        "• <code>/persona</code>, <code>/persona gaya</code>, "
        "<code>/persona reset</code> — kelola persona sendiri.\n\n"
        "• <code>/chats</code>, <code>/users</code>, <code>/chatid</code>, "
        "<code>/allowchat [chat_id]</code>, <code>/denychat [chat_id]</code> "
        "— kontrol akses chat (admin; target bisa ID atau @username).\n\n"
        "Di private, superadmin selalu diizinkan; user lain perlu didaftarkan dengan "
        "<code>/allowchat</code> oleh superadmin."
    )
