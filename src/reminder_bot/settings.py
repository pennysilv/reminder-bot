from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    app_base_url: str
    sqlite_path: Path
    default_timezone: str
    cron_secret: str
    telegram_bot_token: str
    telegram_webhook_secret: str
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str


def get_settings() -> Settings:
    sqlite_path = Path(os.getenv("SQLITE_PATH", "data/reminder.db"))
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    return Settings(
        app_base_url=os.getenv("APP_BASE_URL", "http://localhost:8000"),
        sqlite_path=sqlite_path,
        default_timezone=os.getenv("DEFAULT_TIMEZONE", "Europe/Belgrade"),
        cron_secret=os.getenv("CRON_SECRET", "dev-cron-secret"),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_webhook_secret=os.getenv("TELEGRAM_WEBHOOK_SECRET", "dev-secret"),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
        google_redirect_uri=os.getenv(
            "GOOGLE_REDIRECT_URI",
            "http://localhost:8000/google/oauth/callback",
        ),
    )
