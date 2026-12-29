import logging

import uvicorn

from app.config import settings


def main() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN belum diisi di file .env")
    if not settings.ai_api_key:
        raise RuntimeError("AI_API_KEY belum diisi di file .env")
    if not settings.webhook_base_url:
        raise RuntimeError("WEBHOOK_BASE_URL harus diisi dengan URL HTTPS publik")
    if not settings.webhook_secret_token:
        raise RuntimeError("WEBHOOK_SECRET_TOKEN wajib diisi untuk mengamankan endpoint")

    uvicorn.run(
        "app.presentation.webhook.server:app",
        host=settings.app_host,
        port=settings.app_port,
        proxy_headers=True,
        forwarded_allow_ips=settings.trusted_proxy_ips,
    )


if __name__ == "__main__":
    main()
