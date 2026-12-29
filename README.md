# Telegram AI Bot

Kerangka backend bot Telegram berbasis Python. Target MVP: bot menjawab ketika di-mention, menggunakan konteks dari MySQL, dan meneruskan permintaan ke AI provider.

## Prasyarat
- Python 3.11+
- MySQL 8+
- Token bot dari BotFather
- API key dari AI provider yang akan dipilih

## Setup awal

1. Buat dan aktifkan virtual environment.
2. Pasang dependency:

   ```bash
   pip install -r requirements.txt
   ```

3. Buat database/tabel dengan menjalankan `schema.sql` pada MySQL.
4. Salin `.env.example` menjadi `.env`, lalu isi konfigurasi.
5. Jalankan aplikasi:

   ```bash
   python -m app
   ```

Catatan: adapter AI dan handler percakapan masih berupa fondasi; tentukan provider/model terlebih dahulu sebelum mengaktifkan integrasi AI.

## Struktur

```text
app/
  __init__.py
  __main__.py
  config.py
  bot/
    __init__.py
  db/
    __init__.py
  providers/
    __init__.py
PRD.md
schema.sql
```

Lihat [PRD.md](PRD.md) untuk ruang lingkup, kebutuhan, dan kriteria penerimaan MVP.
