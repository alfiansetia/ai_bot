# Aturan arsitektur proyek

## Clean Architecture
- `app/domain/` berisi model dan aturan domain; tidak boleh mengimpor framework, database, Telegram, maupun provider AI.
- `app/application/` berisi use case dan port/protocol. Use case mengatur alur bisnis dan bergantung pada abstraksi.
- `app/infrastructure/` berisi implementasi port, misalnya MySQL dan AI provider.
- `app/presentation/` berisi adapter masuk/keluar seperti Telegram handler. Handler menerjemahkan update ke input use case dan hasil use case menjadi respons Telegram.
- `app/container.py` adalah composition root: satu-satunya tempat merangkai implementasi abstraksi menjadi dependency konkret.

## Batas tanggung jawab
- Jangan menaruh aturan percakapan atau pemilihan konteks di handler Telegram.
- Jangan menaruh logika penyimpanan MySQL di use case atau handler.
- Jangan menaruh alur bisnis di adapter AI. Adapter hanya membentuk request provider dan membaca hasilnya.
- Prompt sistem dan instruksi perilaku AI harus berada di `.ai/prompts/`, bukan sebagai string hard-coded di Python.
- Secret hanya berasal dari environment variables; jangan pernah menulisnya ke file source atau log.
- Gunakan query berparameter untuk seluruh input database.
- Provider baru harus mengimplementasikan port `AIResponder`, tanpa mengubah use case.
- Transkripsi audio harus memakai port/use case terpisah dari responder chat AI.
- Adapter Telegram hanya mengunduh voice ke buffer memori; jangan menyimpan file audio ke disk.
- Jangan mengunduh atau mengirim voice ke layanan transkripsi sebelum admin memanggil `/transcribe` sebagai balasan pada voice note.
- Preferensi persona disimpan per Telegram user melalui port/repository; jangan mengubah prompt global saat seorang user mengubah personanya.
- Transport baru harus memanggil use case yang sama, tanpa menggandakan aturan bisnis.
- Telegram update masuk melalui HTTP webhook; jangan menambahkan polling sebagai fallback tanpa keputusan produk eksplisit.
- Tool call dari model harus divalidasi dan dieksekusi oleh application layer melalui port; jangan izinkan model menjalankan SQL atau memanggil method arbitrary.
- Tool pencarian riwayat wajib dibatasi ke `chat_id` dari update Telegram yang sedang diproses dan memiliki batas jumlah hasil/periode.

## Perubahan dan validasi
- Pertahankan kontrak port saat mengganti adapter.
- Tambahkan/ubah tes untuk perubahan perilaku use case.
- Pastikan percakapan tetap dipisah berdasarkan chat dan topic Telegram.
