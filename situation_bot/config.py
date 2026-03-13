from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default


def _parse_admin_ids(value: str | None) -> tuple[int, ...]:
    if not value:
        return ()

    result: list[int] = []
    for item in value.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            result.append(int(item))
        except ValueError:
            continue
    return tuple(result)


@dataclass(slots=True)
class Settings:
    telegram_bot_token: str
    bot_mode: str
    openai_api_key: str
    openai_base_url: str
    openai_model: str
    openai_max_tokens: int
    openai_timeout_seconds: int
    db_path: Path
    bot_username: str
    admin_chat_ids: tuple[int, ...]
    daily_ai_limit: int
    ai_lock_seconds: int
    default_timezone: str
    webhook_base_url: str
    webhook_path: str
    webhook_listen: str
    webhook_port: int
    webhook_secret_token: str

    @property
    def bot_link(self) -> str:
        if not self.bot_username:
            return ""
        username = self.bot_username.removeprefix("@")
        return f"https://t.me/{username}"

    @property
    def webhook_path_clean(self) -> str:
        return self.webhook_path.strip().strip("/") or "telegram/webhook"

    @property
    def webhook_url(self) -> str:
        base = self.webhook_base_url.rstrip("/")
        if not base:
            return ""
        return f"{base}/{self.webhook_path_clean}"


def load_settings() -> Settings:
    load_dotenv()

    base_dir = Path(__file__).resolve().parent.parent
    db_path_value = os.getenv("DB_PATH", "data/situation_bot.sqlite3")
    db_path = Path(db_path_value)
    if not db_path.is_absolute():
        db_path = base_dir / db_path

    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        bot_mode=os.getenv("BOT_MODE", "polling").strip().lower() or "polling",
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip(),
        openai_max_tokens=_parse_int(os.getenv("OPENAI_MAX_TOKENS"), 1800),
        openai_timeout_seconds=_parse_int(os.getenv("OPENAI_TIMEOUT_SECONDS"), 60),
        db_path=db_path,
        bot_username=os.getenv("BOT_USERNAME", "").strip(),
        admin_chat_ids=_parse_admin_ids(os.getenv("ADMIN_CHAT_IDS")),
        daily_ai_limit=_parse_int(os.getenv("DAILY_AI_LIMIT"), 20),
        ai_lock_seconds=_parse_int(os.getenv("AI_LOCK_SECONDS"), 180),
        default_timezone=os.getenv("DEFAULT_TIMEZONE", "Europe/Moscow").strip() or "Europe/Moscow",
        webhook_base_url=os.getenv("WEBHOOK_BASE_URL", "").strip(),
        webhook_path=os.getenv("WEBHOOK_PATH", "telegram/webhook").strip(),
        webhook_listen=os.getenv("WEBHOOK_LISTEN", "0.0.0.0").strip() or "0.0.0.0",
        webhook_port=_parse_int(os.getenv("WEBHOOK_PORT"), 8000),
        webhook_secret_token=os.getenv("WEBHOOK_SECRET_TOKEN", "").strip(),
    )
