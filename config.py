import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    bot_token: str
    bot_username: str
    contact_email: str
    staff_chat_id: int | None
    database_path: str


def load_config() -> Config:
    load_dotenv()

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Set BOT_TOKEN in .env or environment variables.")

    staff_chat_id_raw = os.getenv("STAFF_CHAT_ID", "").strip()
    staff_chat_id = int(staff_chat_id_raw) if staff_chat_id_raw else None

    return Config(
        bot_token=token,
        bot_username=os.getenv("BOT_USERNAME", "").strip(),
        contact_email=os.getenv("CONTACT_EMAIL", "zoofriends@example.com").strip(),
        staff_chat_id=staff_chat_id,
        database_path=os.getenv("DATABASE_PATH", "zoo_bot.sqlite3").strip(),
    )
