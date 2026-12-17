"""Settings from environment variables (and a .env file, if there is one)."""
import os
from dataclasses import dataclass
from functools import cache

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    bot_token: str = ""
    # The owner manages staff; staff and the owner add orders
    owner_id: int = 0
    # Group where order cards are posted
    group_id: int = 0
    # Google service account key (JSON file)
    google_credentials: str = "data/service-account.json"
    # Staff list and the chosen spreadsheet are kept here
    settings_path: str = "data/settings.json"
    # For the "today" button
    timezone: str = "Europe/Moscow"


@cache
def get_config() -> Config:
    load_dotenv()
    env = os.environ.get
    return Config(
        bot_token=env("BOT_TOKEN", ""),
        owner_id=int(env("OWNER_ID", "0") or 0),
        group_id=int(env("GROUP_ID", "0") or 0),
        google_credentials=env("GOOGLE_CREDENTIALS", Config.google_credentials),
        settings_path=env("SETTINGS_PATH", Config.settings_path),
        timezone=env("TIMEZONE", Config.timezone),
    )
