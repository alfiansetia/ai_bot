# AI dan aturan proyek

Folder ini menampung instruksi yang dipakai AI saat menjawab pengguna serta aturan pemeliharaan proyek.

- `prompts/system.md`: system prompt bot. Ubah aturan perilaku bot di sini, bukan di adapter provider.
- `prompts/non_admin.md`: guardrail khusus untuk pengguna non-admin di grup.
- `architecture.md`: aturan arsitektur dan batas tanggung jawab folder.

Runtime default menggunakan OpenAI API: `gpt-4o-mini` untuk chat dan `whisper-1` untuk transkripsi. Endpoint dapat dioverride lewat environment variables.

Jangan menaruh API key, token, password, atau data percakapan nyata di folder ini.
