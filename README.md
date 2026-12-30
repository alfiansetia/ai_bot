# Telegram AI Bot

Backend bot Telegram berbasis Python dengan Clean Architecture dan **webhook saja**. Bot memakai MySQL, OpenAI, OpenAI web search, transkripsi voice, persona per user, dan tool untuk rekap chat.

## Deploy di VPS dengan Docker Compose

### Prasyarat
- VPS Linux dengan Docker Engine dan Docker Compose plugin.
- Repository GitHub sudah bisa diakses lewat SSH (public key VPS ditambahkan ke akun/deploy keys GitHub).
- Service MySQL dan Cloudflare Tunnel/reverse proxy sudah tersedia, atau siapkan service tersebut pada Docker network yang sama.
- Domain HTTPS publik untuk webhook Telegram.

### 1. Clone repository lewat SSH

Uji akses SSH ke GitHub, lalu clone repository:

```bash
ssh -T git@github.com
git clone git@github.com:OWNER/REPOSITORY.git ai_bot
cd ai_bot
```

Ganti `OWNER/REPOSITORY` dengan alamat repository yang sebenarnya.

### 2. Siapkan Docker network

Compose menggunakan external network bernama `app-network` agar bot dapat dijangkau MySQL dan tunnel/reverse proxy. Jika network belum ada:

```bash
docker network inspect app-network >/dev/null 2>&1 || docker network create app-network
```

Pastikan container MySQL dan Cloudflare Tunnel/reverse proxy juga terhubung ke `app-network`. `MYSQL_HOST` harus memakai nama service/container atau network alias MySQL yang bisa di-resolve di network itu—**jangan gunakan `127.0.0.1`** dari dalam container bot.

### 3. Buat `.env`

```bash
cp .env.example .env
openssl rand -hex 32
nano .env
```

Isi setidaknya:

```env
TELEGRAM_BOT_TOKEN=token-dari-botfather
ADMIN_USER_IDS=123456789
WEBHOOK_BASE_URL=https://bot.domain-anda.com
WEBHOOK_PATH=/telegram/webhook
WEBHOOK_SECRET_TOKEN=hasil-openssl-rand

MYSQL_HOST=nama-service-mysql
MYSQL_PORT=3306
MYSQL_DATABASE=telegram_ai_bot
MYSQL_USER=...
MYSQL_PASSWORD=...

AI_API_KEY=...
AI_MODEL=gpt-4o-mini
WEB_SEARCH_MODEL=gpt-6.3-astra
CONTEXT_TOKEN_BUDGET=8000
RATE_LIMIT_MAX_REQUESTS=20
RATE_LIMIT_WINDOW_SECONDS=60
DATA_RETENTION_DAYS=365
RETENTION_CLEANUP_INTERVAL_HOURS=24
```

`WEBHOOK_BASE_URL` harus origin HTTPS publik **tanpa** path `/telegram/webhook`; aplikasi menambahkan `WEBHOOK_PATH` sendiri. Jangan commit `.env`. `.dockerignore` juga mencegah file itu masuk image.

### 4. Siapkan schema MySQL

Jalankan `schema.sql` pada database MySQL `telegram_ai_bot` sebelum aplikasi dinyalakan. Jika database sudah dipakai versi sebelumnya, jalankan ulang schema agar tabel tambahan seperti `user_preferences`, `processed_webhook_updates`, dan `bot_chat_access` tersedia. Semua tabel memakai `CREATE TABLE IF NOT EXISTS`.

Jalankan lewat MySQL client/admin tool yang dapat terhubung ke database:

```bash
mysql -h HOST_MYSQL -P 3306 -u USER_MYSQL -p < schema.sql
```

Alternatif yang direkomendasikan untuk perubahan schema berikutnya adalah migrasi Alembic di folder `migrations/` (`0001_initial` selaras dengan `schema.sql`). Migrasi membaca `MYSQL_*` dari environment shell:

```bash
pip install -r requirements-dev.txt
# Ekspor MYSQL_HOST/MYSQL_PORT/MYSQL_DATABASE/MYSQL_USER/MYSQL_PASSWORD dari .env ke shell, lalu:
alembic upgrade head
```

Database yang sudah dibuat dari `schema.sql` tidak perlu di-stamp manual: workflow deploy menjalankan `alembic upgrade head` otomatis di VPS setiap deploy (lihat bagian Auto-deploy di bawah), dan migrasi `0001_initial` hanya berisi `CREATE TABLE IF NOT EXISTS` sehingga aman untuk database yang sudah terisi. Jangan pernah menjalankan `alembic downgrade` di produksi karena isinya `DROP TABLE`.

### 5. Build dan jalankan container

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 -f ai-bot
```

Saat startup, aplikasi mendaftarkan webhook ke Telegram. Compose tidak mem-publish port ke host; tunnel/reverse proxy harus meneruskan domain publik ke:

```text
http://ai-bot:8000
```

**Tidak perlu menjalankan `setWebhook` secara manual.** Setelah konfigurasi `.env` valid dan container start, aplikasi memanggil Telegram Bot API `setWebhook` dengan URL gabungan `WEBHOOK_BASE_URL` + `WEBHOOK_PATH` dan secret token. Ini terjadi setiap startup. Jika URL atau secret berubah, recreate container:

```bash
docker compose up -d
```

Pastikan tunnel/reverse proxy berada di `app-network` dan TLS HTTPS berakhir di sana. Aplikasi menyediakan `/healthz` untuk mengecek proses HTTP hidup dan `/readyz` untuk mengecek koneksi MySQL serta tabel deduplikasi webhook. Docker healthcheck dan workflow deploy memakai `/readyz`, sehingga deploy dianggap sehat hanya jika database siap.

```bash
curl -i https://bot.domain-anda.com/healthz
curl -i https://bot.domain-anda.com/readyz
```

Respons readiness normal: `{"status":"ready","checks":{"mysql":"ok","schema":"ok"}}`. Jika MySQL atau schema wajib belum siap, `/readyz` mengembalikan HTTP `503` tanpa menampilkan detail/credential database.

Telegram mengirim update ke `https://bot.domain-anda.com/telegram/webhook` dan secret header divalidasi oleh aplikasi. Jika reverse proxy tidak berada di localhost, sesuaikan `TRUSTED_PROXY_IPS` hanya dengan alamat proxy yang dipercaya.

Untuk memeriksa status webhook di Telegram, panggil `getWebhookInfo` menggunakan Bot API token. Jangan membagikan URL pemeriksaan karena URL itu memuat token bot. Log aplikasi juga mencatat bahwa webhook berhasil didaftarkan (tanpa mencatat token).

### Konfigurasi Cloudflare Tunnel

Bot tidak membuka port ke host. `cloudflared` harus bisa resolve dan mengakses `ai-bot:8000` lewat Docker network `app-network`.

**Lewat Cloudflare Zero Trust Dashboard:**

1. Buka **Networks → Tunnels**, lalu pilih tunnel yang digunakan.
2. Tambahkan **Public Hostname** / **Published application route**.
3. Isi hostname, misalnya `bot.domain-anda.com`.
4. Pilih service type `HTTP` dan target `ai-bot:8000`.
5. Pastikan container `cloudflared` ikut berada di network Docker external `app-network`.

**Lewat konfigurasi ingress `cloudflared`:** tambahkan rule pada konfigurasi tunnel yang sudah ada. Pertahankan rule hostname lain yang sudah dipakai:

```yaml
ingress:
  - hostname: bot.domain-anda.com
    service: http://ai-bot:8000
  # Pertahankan rule tunnel lain yang sudah ada di sini.
  - service: http_status:404
```

Jika container tunnel sudah berjalan tapi belum join network, sambungkan sekali dari server:

```bash
docker network connect app-network NAMA_CONTAINER_CLOUDFLARED
```

Isi `.env` dengan hostname publik yang sama:

```env
WEBHOOK_BASE_URL=https://bot.domain-anda.com
WEBHOOK_PATH=/telegram/webhook
```

Jangan isi `WEBHOOK_BASE_URL` dengan URL internal `http://ai-bot:8000`; itu hanya target internal untuk tunnel. Aplikasi otomatis mendaftarkan URL publik `https://bot.domain-anda.com/telegram/webhook` ke Telegram saat startup.

### Operasional container

Lihat status dan log:

```bash
docker compose ps
docker compose logs -f ai-bot
```

#### Live log

Lihat log berjalan secara langsung (streaming) dari container bot:

```bash
docker compose logs -f ai-bot
```

Kombinasi yang berguna:

```bash
# 500 baris terakhir lalu lanjut streaming, dengan timestamp Docker
docker compose logs -f --tail=500 -t ai-bot

# Hanya log 1 jam terakhir, lanjut streaming
docker compose logs -f --since=1h ai-bot

# Streaming lalu saring baris metrik AI / error di shell (Linux/macOS)
docker compose logs -f ai-bot | grep ai_request
docker compose logs -f ai-bot | grep -E "ai_response|ERROR|Gagal"
```

Hentikan streaming dengan `Ctrl+C` (container tetap berjalan). Level detail log mengikuti `LOG_LEVEL` di `.env` (default `INFO`); ubah bila perlu mendiagnosis, lalu recreate container dengan `docker compose up -d`.

Jika hanya perlu restart proses tanpa perubahan konfigurasi/image:

```bash
docker compose restart ai-bot
```

Setelah mengubah `.env`, recreate container agar environment baru terbaca:

```bash
docker compose up -d
```

Update source dari GitHub dan rebuild image (restart saja tidak mengambil perubahan source):

```bash
git pull --ff-only
docker compose up -d --build --remove-orphans
```

### Auto-deploy dari GitHub Actions

Workflow `.github/workflows/deploy.yml` otomatis deploy saat ada push ke branch `main`. Di repository GitHub, tambahkan **Actions repository secrets** berikut:

- `SSH_HOST`: IP atau hostname VPS.
- `SSH_USER`: user SSH untuk deploy.
- `SSH_KEY`: private key yang bisa login dari GitHub Actions ke VPS (jangan isi file `.pub`).
- `SSH_PORT`: port SSH; boleh dikosongkan untuk default `22`.
- `PROJECT_PATH`: path checkout project di VPS, misalnya `/opt/ai_bot`.

Selain itu, VPS harus bisa menjalankan `git pull` dari repository. Pasang public key VPS sebagai deploy key read-only di GitHub, atau siapkan kredensial Git lain yang aman. Pastikan project sudah di-clone di `PROJECT_PATH`, `.env` sudah ada, dan network Docker `app-network` tersedia. Workflow memeriksa semuanya, lalu melakukan fast-forward pull, menjalankan migrasi Alembic otomatis (`docker compose run --rm ai-bot alembic upgrade head` — idempoten, dan deploy berhenti sebelum restart bila migrasi gagal), rebuild container, dan health check. Jika deploy gagal, lihat output job di tab **Actions**.

Hentikan stack bot:

```bash
docker compose down
```

## Perilaku bot

- Di private, superadmin pada `ADMIN_USER_IDS` selalu diizinkan; user lain perlu di-whitelist dengan `/allowchat <user_id>` atau `/allowchat @username`.
- `/start` menampilkan sambutan dan menu; akses private tetap dibatasi ke admin.
- Admin dapat melihat chat grup yang sudah terdeteksi dengan `/chats` dan melihat ID chat dengan `/chatid`. Grup baru **nonaktif secara default**; akun yang tercantum di `ADMIN_USER_IDS` harus menjalankan `/allowchat` di grup untuk mengaktifkannya. `/denychat` menonaktifkan grup dan menghentikan bot menjawab maupun mengarsipkan pesannya. Untuk private, admin dapat memakai `/allowchat @username` atau `/allowchat <user_chat_id>`; cabut akses dengan `/denychat @username` atau `/denychat <user_chat_id>`. Username hanya bisa dicari jika bot pernah melihat user itu di grup dan menyimpan username-nya. User tetap harus membuka private chat bot dan mengirim `/start` terlebih dahulu karena batasan Telegram.
- Superadmin dapat menjalankan `/users` di private untuk melihat user yang sudah tercatat, 8 per halaman, lalu memakai tombol inline untuk grant/cabut akses private. `/start` mencatat profil user baru ke database tetapi tidak otomatis memberi akses. Daftar ini bukan daftar semua anggota grup; hanya user yang pernah menjalankan `/start` atau tercatat saat bot memproses/menyimpan pesan.
- Di grup yang admin sudah aktifkan, semua anggota bisa mention bot untuk pertanyaan umum dan memakai `/search` untuk pencarian publik. Non-admin memiliki guardrail dan tidak mendapat tool rekap chat. Mengundang bot ke grup tidak otomatis mengaktifkan bot di sana.
- Di private yang sudah diizinkan dan grup yang sudah diaktifkan, semua user dapat memakai `/ask`, `/persona`, dan `/transcribe`. Persona tersimpan per user. Non-superadmin tetap memakai guardrail dan tidak mendapat akses tool rekap chat; superadmin pada `ADMIN_USER_IDS` dapat memakai tool rekap.
- Di private yang sudah diizinkan, voice note langsung ditranskrip dan dijawab; teks transkrip juga ditampilkan. Di grup, balas voice note dengan `/transcribe`. Audio hanya disimpan sementara di memori, bukan disk.
- `/menu` dan `/start` menampilkan hub inline (tombol Reminder, Persona, Chat, Search, Rekap, Voice, dan Akses untuk admin) yang mengedit pesan yang sama; semua command lama tetap bekerja. `/persona` tanpa argumen membuka panel yang sama: preset satu tap, tulis sendiri via balasan prompt, atau reset terkonfirmasi — `/persona <gaya>` dan `/persona reset` langsung tetap bisa dipakai.
- Pengingat satu kali per user di chat/topic asal: `/remind 30m <teks>`, `/remind 1 jam lagi <teks>`, `/remind besok 09:00 <teks>`, atau lewat wizard tombol pada menu (`/reminder` untuk daftar aktif). Waktu wall-clock ditafsirkan di `REMINDER_TIMEZONE` (default `Asia/Jakarta`) dan disimpan sebagai UTC. Pola berulang didukung lewat teks (`/remind tiap hari jam 12:00 makan siang`, `/remind tiap senin jumat 09:00 briefing`, `/remind tiap 30 menit minum air`): menyelesaikan satu kemunculan menjadwalkan kemunculan berikutnya, tombol 🗑️ pada pengingat berulang menghentikan seluruh seri, dan snooze tidak menggeser jam jadwal. Scheduler mengirim pengingat jatuh tempo tiap `REMINDER_POLL_SECONDS` (default 30) dengan tombol ✅ Selesai, ⏰ Tunda 10m, dan 🗑️ Batal/Berhenti yang hanya bisa dipakai pemiliknya; isi pesannya disusun AI mengikuti persona pemilik (prompt di `.ai/prompts/reminder.md`) dan otomatis memakai template statis bila AI gagal. Pengingat ikut terhapus oleh `/deletedata`; yang sudah selesai/dibatalkan ikut dibersihkan retensi.
- Berita/info yang meminta “terbaru”, “hari ini”, atau “sekarang” memicu web search; jawaban menyertakan sumber bila tersedia. Model web default `gpt-6.3-astra`, bisa diganti dengan `WEB_SEARCH_MODEL`.
- Admin bot dapat menjalankan `/rekap` atau `/rekap 7 hari` di grup untuk membuat rekap on-demand dari maksimal 100 pesan tercatat dalam maksimal 90 hari terakhir. Rekap hanya mengambil arsip dari grup tempat command dipanggil.
- Balas pesan teks/caption lalu mention bot atau gunakan `/ask` untuk bertanya tentang pesan itu. Teks kutipan dibatasi 2.000 karakter dan dipakai sebagai konteks pertanyaan.
- Pesan teks grup disimpan untuk rekap. Bot tidak menerima pesan lama sebelum diaktifkan, dan media tidak diarsipkan. Beri tahu anggota grup tentang pengarsipan; retensi default 365 hari.
- Hanya admin bot dapat menjalankan `/deletedata`; command menghapus data milik admin yang memanggilnya (riwayat pesan, arsip grup, ringkasan konteks, persona, dan profil). Hak akses chat tidak ikut dicabut.
- Pembersihan retensi berjalan saat startup lalu tiap `RETENTION_CLEANUP_INTERVAL_HOURS` jam: `messages`, `group_messages`, dan conversation kosong yang lebih tua dari `DATA_RETENTION_DAYS` (default 365) dihapus.
- Permintaan AI dibatasi `RATE_LIMIT_MAX_REQUESTS` per user+chat dalam jendela `RATE_LIMIT_WINDOW_SECONDS` detik (default 20/60), dan konteks percakapan dibatasi `CONTEXT_TOKEN_BUDGET` token (default 8000) selain `CONTEXT_MESSAGE_LIMIT` pesan.
- Pesan lama yang terpotong dari jendela konteks diringkas secara berkala per chat/topic dan ringkasan disimpan sebagai konteks lanjutan. Ringkasan ikut dihapus bila data asalnya dihapus melalui retensi atau `/deletedata`.
- Riwayat chat AI dipisah per chat/topic dan dibatasi oleh `CONTEXT_MESSAGE_LIMIT`. Pertanyaan private yang merujuk ke hal sebelumnya juga memicu pencarian kata kunci di riwayat chat private user itu. Tool rekap grup dibatasi ke grup asal, maksimal 90 hari dan 100 pesan per pencarian.
- Webhook menyimpan `update_id` yang sudah diproses selama 30 hari agar retry Telegram tidak membuat balasan duplikat.

## Pengembangan lokal

Prasyarat: Python 3.11+, MySQL 8.0.19+, bot token, dan OpenAI API key.

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
# .venv\Scripts\Activate.ps1
pip install -r requirements.lock -r requirements-dev.txt
cp .env.example .env
```

Isi `.env`, termasuk `WEBHOOK_BASE_URL` HTTPS publik dan `WEBHOOK_SECRET_TOKEN`, siapkan schema MySQL, lalu jalankan:

```bash
python -m app
```

Jalankan test offline (fake in-memory, tanpa MySQL/Telegram/OpenAI asli) dan lint:

```bash
python -m unittest discover -s tests -t .
ruff check app tests migrations
```

Aplikasi ini webhook-only; untuk development lokal gunakan tunnel HTTPS menuju port `8000`.

## Struktur proyek

```text
app/
  application/       # use cases dan ports
  domain/            # domain models
  infrastructure/    # MySQL dan adapter AI
  presentation/
    telegram/        # Telegram handlers
    webhook/         # FastAPI webhook server
  container.py       # dependency composition
.ai/
  architecture.md
  prompts/
PRD.md
schema.sql
migrations/          # migrasi Alembic (0001_initial selaras schema.sql)
tests/               # unit test offline dengan fake in-memory
requirements.lock    # pin dependensi runtime (Linux, Python 3.13)
requirements-dev.txt # alembic, pymysql, ruff
pyproject.toml       # konfigurasi ruff
```

Prompt dan guardrail dikelola di `.ai/prompts/`; arsitektur dan aturan pemeliharaan ada di `.ai/architecture.md`.
