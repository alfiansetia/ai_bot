# Telegram AI Bot

Backend bot Telegram berbasis Python dengan pemisahan Clean Architecture dan **webhook saja** (long polling tidak digunakan). Bot menjawab ketika di-mention di grup (atau `/ask`), memakai konteks dari MySQL, dan meneruskan permintaan ke OpenAI.

## Prasyarat
- Python 3.11+
- MySQL 8+
- Token bot dari BotFather
- API key dan model dari AI provider. Provider perlu mendukung format OpenAI Chat Completions.

## Setup awal

1. Buat dan aktifkan virtual environment.
2. Pasang dependency:

   ```bash
   pip install -r requirements.txt
   ```

3. Buat database/tabel dengan menjalankan `schema.sql` pada MySQL, misalnya:

   ```bash
   mysql -u root -p < schema.sql
   ```

4. Salin `.env.example` menjadi `.env`, lalu isi `TELEGRAM_BOT_TOKEN`, `ADMIN_USER_IDS`, `AI_API_KEY`, `WEBHOOK_BASE_URL`, dan `WEBHOOK_SECRET_TOKEN`. Default model chat adalah `gpt-4o-mini`; `AI_MODEL` dan `AI_BASE_URL` bisa diubah bila perlu. `ADMIN_USER_IDS` berisi Telegram user ID numerik yang boleh memakai bot, dipisahkan koma.
5. Jalankan aplikasi:

   ```bash
   python -m app
   ```

Di private, hanya Telegram user ID pada `ADMIN_USER_IDS` yang bisa memakai bot. Di grup, semua anggota dapat mention bot untuk pertanyaan umum dengan guardrail non-admin; semua anggota juga bisa mencari informasi publik lewat `/search`, sedangkan `/ask`, rekap chat, voice transcription, dan pengaturan persona hanya untuk admin. Admin bisa mention bot di grup atau mengirim pesan teks biasa di private. Persona per user dapat diatur dengan `/persona gaya yang diinginkan` dan dihapus memakai `/persona reset`; persona itu tidak mengubah gaya user lain. Voice tidak ditranskrip otomatis: admin harus membalas voice note dengan `/transcribe`. Setelah diminta, transkrip dikirim sebagai pertanyaan ke AI. Pesan teks grup tetap diarsipkan dari semua anggota agar bisa dipakai saat admin meminta rekap. Riwayat percakapan dengan bot dipisahkan per chat/topic dan dibatasi oleh `CONTEXT_MESSAGE_LIMIT`. Tool rekap dibatasi ke grup asal, maksimal 90 hari dan 100 hasil per pencarian.

## Webhook deployment

Aplikasi mendaftarkan webhook ke Telegram saat startup. Endpoint POST dibentuk dari `WEBHOOK_BASE_URL` + `WEBHOOK_PATH`; default path-nya `/telegram/webhook`. Contoh:

```text
https://bot.example.com/telegram/webhook
```

Domain harus mengarah ke server/reverse proxy dengan HTTPS valid. Proxy meneruskan request ke aplikasi pada `APP_HOST:APP_PORT` (default `0.0.0.0:8000`). Endpoint `GET /healthz` tersedia untuk health check. Telegram mengirim secret di header `X-Telegram-Bot-Api-Secret-Token`, yang divalidasi aplikasi. Jalankan dengan:

```bash
python -m app
```

Pastikan `WEBHOOK_BASE_URL` adalah origin HTTPS publik (jangan tambahkan `WEBHOOK_PATH` karena aplikasi menambahkannya sendiri). Atur `TRUSTED_PROXY_IPS` ke alamat proxy yang memang dipercaya jika memakai reverse proxy.

Gunakan `/menu` untuk melihat kemampuan dan contoh pemakaian. Di grup, `@NamaBot /menu` juga menampilkan menu.

Untuk pencarian web, anggota grup dapat menggunakan `/search kata kunci`; di private, fitur tetap hanya untuk admin. Mention yang menyebut berita/info “terbaru”, “hari ini”, atau “sekarang” juga memicu web search otomatis. Jawaban pencarian menyertakan sumber jika dikembalikan oleh OpenAI. Model web default `gpt-6.3-astra`, dapat diganti melalui `WEB_SEARCH_MODEL`.

Audio tidak disimpan ke disk: setelah admin membalas dengan `/transcribe`, bot mengambil file Telegram ke buffer memori dan langsung mengirimkannya ke endpoint transkripsi (`/audio/transcriptions`). `TRANSCRIPTION_MODEL` default-nya `whisper-1`; `TRANSCRIPTION_BASE_URL` opsional untuk endpoint audio yang berbeda. Ukuran voice dibatasi oleh `MAX_VOICE_BYTES`.

**Privasi Telegram:** agar bisa mengarsipkan pesan grup yang tidak me-mention bot, nonaktifkan Privacy Mode lewat BotFather atau jadikan bot admin grup. Bot hanya menyimpan pesan teks baru yang diterima setelah konfigurasi ini; pesan lama tidak otomatis tersedia. Beri tahu anggota grup bahwa pesan diarsipkan dan tentukan kebijakan retensi sebelum penggunaan produksi. Pesan media tidak diarsipkan.

Adapter default memakai `POST {AI_BASE_URL}/chat/completions`. Provider lain dapat digunakan jika kompatibel dengan format tersebut. Aturan prompt dapat diubah di `.ai/prompts/system.md`; panduan arsitektur ada di `.ai/architecture.md`.

## Contoh konfigurasi

```env
TELEGRAM_BOT_TOKEN=...
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=telegram_ai_bot
MYSQL_USER=root
MYSQL_PASSWORD=...
ADMIN_USER_IDS=123456789
AI_BASE_URL=https://api.openai.com/v1
AI_API_KEY=...
AI_MODEL=gpt-4o-mini
WEB_SEARCH_MODEL=gpt-6.3-astra
TRANSCRIPTION_MODEL=whisper-1
CONTEXT_MESSAGE_LIMIT=10
```

Schema `user_preferences` menyimpan persona per user. Guardrail non-admin berada di `.ai/prompts/non_admin.md`. Jalankan ulang `schema.sql` pada database yang sudah ada agar tabel preferensi dibuat.

## Struktur

```text
app/
  __init__.py
  __main__.py
  config.py
  domain/
  application/
    use_cases/
  infrastructure/
    ai/
      openai_audio_transcriber.py
    persistence/
  presentation/
    telegram/
    webhook/
  container.py
.ai/
  architecture.md
  prompts/system.md
PRD.md
schema.sql
```

Lihat [PRD.md](PRD.md) untuk ruang lingkup, kebutuhan, dan kriteria penerimaan MVP.
