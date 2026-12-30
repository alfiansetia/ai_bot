# Product Requirements Document — Telegram AI Bot

## 1. Ringkasan
Bot Telegram untuk menjawab pertanyaan ketika disebut/di-mention di grup. Bot menggunakan AI provider melalui backend Python dan menyimpan profil pengguna serta riwayat percakapan di MySQL agar konteks sebelumnya dapat digunakan.

## 2. Tujuan
- Menjawab pertanyaan yang secara eksplisit ditujukan kepada bot.
- Menjaga konteks percakapan secara terpisah per chat dan topic Telegram.
- Menyediakan fondasi yang sederhana untuk dijalankan dan dikembangkan.
- Menjaga kredensial dan data pengguna dengan aman.

## 3. Pengguna dan skenario
- Anggota grup Telegram yang menyebut bot untuk bertanya.
- Pengelola bot yang mengatur token, provider AI, dan koneksi database melalui environment variables.

### Skenario utama
1. Anggota mengirim pesan yang me-mention bot di grup.
2. Bot mengambil sejumlah pesan terakhir dari chat/topic yang sama.
3. Bot mengirim konteks dan pertanyaan ke AI provider.
4. Bot membalas di chat/topic asal dan menyimpan pertanyaan serta jawaban.
5. Profil Telegram pengirim diperbarui dari informasi yang tersedia pada update Telegram.

## 4. Ruang lingkup MVP
- Telegram bot menggunakan Python dan `aiogram`.
- MySQL sebagai penyimpanan users, conversations, dan messages.
- Hanya merespons mention bot atau command `/ask` di grup; chat pribadi menerima pesan teks biasa.
- Mengarsipkan pesan teks grup secara terpisah untuk pencarian/rekap dengan tool calling.
- Hanya Telegram user ID yang di-allowlist dapat menggunakan bot di private dan fitur admin; semua anggota grup boleh mention bot untuk penggunaan umum dengan guardrail.
- Voice note hanya ditranskrip setelah admin membalasnya dengan `/transcribe`; audio diproses dari buffer memori tanpa disimpan ke disk, lalu transkrip diproses seperti pertanyaan teks.
- Command `/menu` dan mention `@bot /menu` menampilkan daftar kemampuan dan cara pakainya.
- Pencarian informasi terbaru menggunakan web search OpenAI Responses API dan mengembalikan sumber bila tersedia.
- Persona/style dapat disimpan per user tanpa mengubah system prompt global atau preferensi user lain.
- Konteks disekat berdasarkan `telegram_chat_id` dan `thread_id`.
- Riwayat yang dikirim ke provider dibatasi, dengan konfigurasi jumlah pesan.
- AI provider dipanggil melalui adapter agar provider dapat diganti.
- Prompt sistem dan aturan perilaku AI dikelola sebagai file di folder `.ai/`.
- Struktur aplikasi mengikuti Clean Architecture dengan use case dan port terpisah dari adapter.
- Telegram menerima update melalui webhook HTTPS; long polling tidak digunakan.
- Konfigurasi dan secret hanya berasal dari environment variables.
- Admin bot dapat menghapus data miliknya sendiri dengan `/deletedata`.
- Retensi data: pesan yang lebih tua dari `DATA_RETENTION_DAYS` (default 365 hari) dibersihkan secara berkala; conversation kosong ikut dihapus.
- Batas laju permintaan AI per user+chat (rate limiting) dan batas token konteks (`CONTEXT_TOKEN_BUDGET`).
- Rekap grup on-demand dengan `/rekap` untuk admin bot.
- Pertanyaan dapat merujuk pada pesan yang dibalas di Telegram.
- Ringkasan persisten per conversation mempertahankan konteks lama ketika riwayat dipangkas.
- Logging dasar dan penanganan error tanpa membocorkan secret.

## 5. Di luar ruang lingkup MVP
- Menyimpan file media, pesan yang dihapus, atau riwayat sebelum bot diaktifkan.
- Dashboard/admin panel, billing, multi-provider failover, dan moderasi otomatis.
- Penyimpanan file/media Telegram.
- Profil sensitif seperti email atau nomor telepon.
- Ringkasan otomatis riwayat panjang (dapat ditambahkan kemudian).

## 6. Persyaratan fungsional
- **FR-1:** Bot memproses mention dan command yang didukung, mengabaikan pesan grup lain.
- **FR-2:** Bot mempertahankan konteks terpisah per chat dan topic.
- **FR-3:** Pesan user dan jawaban assistant disimpan dalam urutan yang dapat diambil kembali.
- **FR-4:** Data profil Telegram di-upsert berdasarkan `telegram_user_id`.
- **FR-5:** Riwayat yang dikirim ke AI dibatasi agar tidak melewati batas konteks provider.
- **FR-6:** Bot membalas pada topic asal bila pesan datang dari forum/topic.
- **FR-7:** Kegagalan database/provider ditangani dengan pesan error singkat yang aman.
- **FR-8:** Prompt sistem dapat diubah tanpa mengubah kode adapter/provider.
- **FR-9:** Tool AI hanya mencari dalam grup asal, dengan periode dan jumlah hasil yang dibatasi.
- **FR-10:** Update pemicu AI hanya diproses jika `telegram_user_id` tercantum di `ADMIN_USER_IDS`.
- **FR-11:** Voice note hanya ditranskrip setelah command `/transcribe` eksplisit dari admin; file audio tidak ditulis ke disk.
- **FR-12:** Admin dapat meminta daftar aksi bot melalui `/menu` di private/grup atau mention `/menu` di grup.
- **FR-13:** Aplikasi menyediakan endpoint webhook Telegram yang memvalidasi secret token dan endpoint health check.
- **FR-14:** Admin dapat membaca, mengatur, dan mereset persona pribadinya melalui `/persona`.
- **FR-15:** Pesan grup dari non-admin hanya memanggil AI dengan kebijakan guardrail khusus; tool pencarian riwayat dan tool admin tidak tersedia.
- **FR-16:** Permintaan `/search` dan pertanyaan yang jelas meminta informasi terkini menggunakan web search; respons menyertakan citation/source bila disediakan API.
- **FR-17:** Update webhook Telegram yang sama tidak boleh diproses ulang; ID update disimpan dengan retensi terbatas.
- **FR-18:** Hanya admin bot dapat menghapus data miliknya sendiri dengan `/deletedata` (pesan, arsip grup, ringkasan konteks, persona, profil); hak akses chat yang sudah diberikan tidak ikut dicabut.
- **FR-19:** Pembersihan retensi berkala menghapus `messages`, `group_messages`, dan conversation kosong yang lebih tua dari `DATA_RETENTION_DAYS`.
- **FR-20:** Permintaan AI dibatasi per user+chat dalam jendela waktu tertentu, dan riwayat konteks dipangkas berdasarkan estimasi token selain jumlah pesan.
- **FR-21:** Admin bot dapat meminta rekap on-demand pesan grup yang tercatat, terbatas pada grup asal dan maksimal 90 hari.
- **FR-22:** Pertanyaan yang membalas pesan Telegram menyertakan teks/caption pesan itu sebagai konteks terbatas.
- **FR-23:** Pesan lama yang dikeluarkan dari jendela konteks dapat diringkas dan disimpan per conversation; ringkasan dihapus ketika pesan asal kedaluwarsa atau data pemiliknya dihapus.

## 7. Persyaratan nonfungsional
- Token Telegram dan API key tidak disimpan di source control.
- Gunakan parameterized queries/ORM; jangan menyusun query dari input mentah.
- Gunakan koneksi TLS ke database/provider bila didukung lingkungan deployment.
- Batasi log agar tidak memuat API key atau seluruh isi percakapan secara default.
- Gunakan InnoDB dan indeks pada kolom pencarian riwayat.

## 8. Data
Gunakan `schema.sql` sebagai schema awal:
- `users`: profil Telegram minimum.
- `user_preferences`: preferensi persona/style per user.
- `conversations`: satu record per chat/topic (`thread_id = 0` untuk tanpa topic).
- `messages`: pesan user dan assistant dengan relasi ke conversation dan user.
- `group_messages`: pesan teks baru di grup sebagai sumber pencarian/rekap.
- `processed_webhook_updates`: ID webhook Telegram untuk deduplikasi retry, dibersihkan setelah 30 hari.
- Voice note diproses sementara di memori; hanya transkripnya yang disimpan sebagai teks.
- Retensi isi pesan adalah 365 hari secara default (`DATA_RETENTION_DAYS`); `/deletedata` tersedia hanya untuk admin bot dan menghapus data milik admin pemanggil.

Schema dikelola dengan migrasi Alembic di folder `migrations/` (`0001_initial` selaras dengan `schema.sql`); workflow deploy menjalankan `alembic upgrade head` otomatis di VPS setiap deploy.

## 9. Konfigurasi yang dibutuhkan
- `TELEGRAM_BOT_TOKEN`
- `WEBHOOK_BASE_URL`, `WEBHOOK_PATH`, `WEBHOOK_SECRET_TOKEN`
- `APP_HOST`, `APP_PORT`, `TRUSTED_PROXY_IPS`
- `DATABASE_URL` atau konfigurasi host/user/password/database MySQL
- `AI_PROVIDER`
- `AI_API_KEY`
- `AI_BASE_URL` (opsional, sesuai provider)
- `AI_MODEL`
- `WEB_SEARCH_MODEL` (default `gpt-6.3-astra`)
- `TRANSCRIPTION_MODEL` (default `whisper-1`)
- `CONTEXT_MESSAGE_LIMIT` (default yang disarankan: 10)
- `CONTEXT_TOKEN_BUDGET` (default 8000)
- `RATE_LIMIT_MAX_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` (default 20 / 60)
- `DATA_RETENTION_DAYS` (default 365), `RETENTION_CLEANUP_INTERVAL_HOURS` (default 24)

## 10. Kriteria penerimaan MVP
- Aplikasi dapat dijalankan setelah dependency dan environment variables dipasang.
- Bot tidak menjawab pesan grup yang bukan mention/command.
- Mention di dua chat atau topic berbeda tidak mencampur konteks.
- Mention berikutnya pada konteks yang sama menerima riwayat terbatas yang benar.
- Profil dan pesan tersimpan di MySQL.
- Deploy menjalankan migrasi Alembic otomatis dan berhenti sebelum restart bila migrasi gagal.
- Jika provider/database gagal, bot tidak crash tanpa penanganan dan tidak menampilkan secret.

## 11. Risiko dan keputusan terbuka
- Adapter saat ini menargetkan format OpenAI Chat Completions. Provider yang tidak kompatibel memerlukan adapter khusus.
- Dengan Privacy Mode aktif, bot hanya memperoleh update yang Telegram izinkan; bot tidak dapat membangun konteks dari obrolan grup yang tidak diterimanya.
- Pengarsipan pesan grup memerlukan Privacy Mode dimatikan atau bot menjadi admin. Anggota grup perlu diberi tahu; retensi arsip dibatasi 365 hari secara default.
- Deployment webhook awal diasumsikan satu instance bot; beberapa instance memerlukan desain koordinasi dan deduplikasi update (deduplikasi webhook sudah berbasis database, tetapi rate limiter saat ini in-memory per proses).
- Retensi isi pesan ditetapkan 365 hari (dapat diubah via `DATA_RETENTION_DAYS`); `/deletedata` hanya tersedia untuk admin bot dan menghapus data milik admin pemanggil. Backup database terjadwal belum diterapkan dan menjadi pekerjaan operasional berikutnya bila diperlukan.
