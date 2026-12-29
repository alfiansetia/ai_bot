import asyncio

from app.config import settings


async def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN belum diisi di file .env")

    # Bot dispatcher dan lifecycle database/provider akan ditambahkan saat
    # provider AI serta alur handler ditentukan.
    raise NotImplementedError(
        "Kerangka proyek siap. Integrasi bot/provider belum diimplementasikan."
    )


if __name__ == "__main__":
    asyncio.run(main())
