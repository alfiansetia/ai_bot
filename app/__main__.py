import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.container import ApplicationContainer
from app.config import settings
from app.presentation.telegram.handlers import create_router

async def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN belum diisi di file .env")
    if not settings.ai_api_key or not settings.ai_model:
        raise RuntimeError("AI_API_KEY dan AI_MODEL harus diisi di file .env")

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    container = ApplicationContainer()
    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()
    try:
        await container.start()
        assert container.respond_to_message is not None
        assert container.archive_group_message is not None
        assert container.transcribe_voice_message is not None
        dispatcher.include_router(
            create_router(
                container.respond_to_message,
                container.archive_group_message,
                container.transcribe_voice_message,
            )
        )
        await dispatcher.start_polling(bot)
    finally:
        await container.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
