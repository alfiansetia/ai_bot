import asyncio
import html
import logging
import secrets
from contextlib import asynccontextmanager
from typing import AsyncIterator

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Update
from fastapi import FastAPI, HTTPException, Request

from app.config import settings
from app.container import ApplicationContainer
from app.presentation.telegram.handlers import create_router
from app.presentation.telegram.reminder_commands import (
    build_fired_keyboard,
    build_fired_text,
)

logger = logging.getLogger(__name__)


async def _retention_loop(container: ApplicationContainer) -> None:
    assert container.cleanup_expired_data is not None
    while True:
        try:
            counts = await container.cleanup_expired_data.execute(
                settings.data_retention_days
            )
            logger.info("Pembersihan retensi data selesai: %s", counts)
        except Exception:
            logger.exception("Pembersihan retensi data gagal")
        await asyncio.sleep(settings.retention_cleanup_interval_hours * 3600)


async def _reminder_loop(container: ApplicationContainer, bot: Bot) -> None:
    assert container.manage_reminders is not None
    manage_reminders = container.manage_reminders
    compose = container.compose_reminder_message
    while True:
        try:
            due = await manage_reminders.claim_due(limit=20)
            for reminder in due:
                try:
                    text = build_fired_text(manage_reminders, reminder)
                    if compose is not None:
                        try:
                            # Teks AI adalah teks biasa (bisa berisi <>&);
                            # escape karena pesan dikirim sebagai HTML.
                            text = html.escape(await compose.execute(reminder))
                        except Exception:
                            logger.warning(
                                "Gagal menyusun pesan pengingat dengan AI "
                                "id=%s; pakai teks cadangan",
                                reminder.id,
                            )
                    await bot.send_message(
                        reminder.chat_id,
                        text,
                        message_thread_id=reminder.thread_id or None,
                        reply_markup=build_fired_keyboard(
                            reminder.id, recurring=reminder.recurrence is not None
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    # Klaim sudah berstatus sent; gagal kirim (bot diblokir/
                    # chat hilang) tidak diulang tiap polling agar tidak spam.
                    logger.warning(
                        "Gagal mengirim pengingat id=%s ke chat=%s",
                        reminder.id,
                        reminder.chat_id,
                    )
            if due:
                logger.info("Pengingat terkirim: %s", len(due))
        except Exception:
            logger.exception("Loop pengingat gagal")
        await asyncio.sleep(settings.reminder_poll_seconds)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    try:
        settings.require_configured()
    except ValueError as error:
        raise RuntimeError(str(error)) from error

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
        assert container.manage_user_persona is not None
        assert container.webhook_update_tracker is not None
        assert container.chat_access is not None
        assert container.cleanup_expired_data is not None
        assert container.delete_user_data is not None
        assert container.recap_group_chat is not None
        assert container.manage_reminders is not None
        dispatcher.include_router(
            create_router(
                container.respond_to_message,
                container.archive_group_message,
                container.transcribe_voice_message,
                container.manage_user_persona,
                container.chat_access,
                container.delete_user_data,
                container.recap_group_chat,
                container.manage_reminders,
            )
        )
        webhook_url = f"{settings.webhook_base_url.rstrip('/')}{settings.webhook_path}"
        await bot.set_webhook(
            url=webhook_url,
            secret_token=settings.webhook_secret_token,
            allowed_updates=dispatcher.resolve_used_update_types(),
            drop_pending_updates=settings.webhook_drop_pending_updates,
        )
        application.state.bot = bot
        application.state.dispatcher = dispatcher
        application.state.container = container
        application.state.webhook_update_tracker = container.webhook_update_tracker
        logger.info("Telegram webhook registered at %s", settings.webhook_path)
        retention_task = asyncio.create_task(_retention_loop(container))
        reminder_task = asyncio.create_task(_reminder_loop(container, bot))
        try:
            yield
        finally:
            retention_task.cancel()
            reminder_task.cancel()
            await asyncio.gather(
                retention_task, reminder_task, return_exceptions=True
            )
    finally:
        await container.close()
        await bot.session.close()


app = FastAPI(title="Telegram AI Bot", lifespan=lifespan)


@app.get("/healthz")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
async def readiness_check(request: Request) -> dict[str, object]:
    container: ApplicationContainer = request.app.state.container
    pool = container.pool
    if pool is None:
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "checks": {"mysql": "unavailable"}},
        )
    try:
        async with pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute("SELECT 1")
                row = await cursor.fetchone()
        if not row or row[0] != 1:
            raise RuntimeError("Unexpected MySQL health response")
    except Exception as error:
        logger.warning("MySQL readiness check failed: %s", type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "checks": {"mysql": "unavailable"}},
        ) from error
    try:
        async with pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    "SELECT update_id FROM processed_webhook_updates LIMIT 0"
                )
                await cursor.execute(
                    "SELECT telegram_chat_id FROM bot_chat_access LIMIT 0"
                )
                await cursor.execute("SELECT id FROM reminders LIMIT 0")
    except Exception as error:
        logger.warning("Required database schema is missing: %s", type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "checks": {"mysql": "ok", "schema": "missing"},
            },
        ) from error
    return {"status": "ready", "checks": {"mysql": "ok", "schema": "ok"}}


@app.post(settings.webhook_path)
async def telegram_webhook(request: Request) -> dict[str, bool]:
    provided_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not secrets.compare_digest(provided_secret, settings.webhook_secret_token):
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        payload = await request.json()
        update = Update.model_validate(payload, context={"bot": request.app.state.bot})
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid Telegram update")

    tracker = request.app.state.webhook_update_tracker
    if not await tracker.claim(update.update_id):
        logger.info("Ignoring duplicate Telegram update_id=%s", update.update_id)
        return {"ok": True}
    try:
        await request.app.state.dispatcher.feed_update(request.app.state.bot, update)
    except Exception:
        try:
            await tracker.release(update.update_id)
        except Exception:
            logger.exception(
                "Failed to release Telegram update_id=%s after handler error",
                update.update_id,
            )
        logger.exception("Telegram update_id=%s handler failed", update.update_id)
        raise
    return {"ok": True}
