from situation_bot.bot import build_application
from situation_bot.config import load_settings


def main() -> None:
    settings = load_settings()
    application = build_application(settings)
    if settings.bot_mode == "webhook":
        if not settings.webhook_url:
            raise RuntimeError("WEBHOOK_BASE_URL is not configured for webhook mode")
        application.run_webhook(
            listen=settings.webhook_listen,
            port=settings.webhook_port,
            url_path=settings.webhook_path_clean,
            webhook_url=settings.webhook_url,
            secret_token=settings.webhook_secret_token or None,
            allowed_updates=["message", "callback_query"],
            drop_pending_updates=False,
        )
        return

    application.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
