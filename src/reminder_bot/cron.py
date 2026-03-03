from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from reminder_bot.db import init_db
from reminder_bot.repository import list_due_notifications, mark_notification_sent
from reminder_bot.settings import get_settings
from reminder_bot.telegram import send_message


async def dispatch_due_notifications() -> int:
    settings = get_settings()
    init_db(settings.sqlite_path)
    due = list_due_notifications(
        settings.sqlite_path,
        datetime.now(timezone.utc).isoformat(),
    )
    sent = 0
    for item in due:
        message = build_notification_message(item)
        await send_message(settings, item["user_id"], message)
        mark_notification_sent(settings.sqlite_path, item["notification_id"])
        sent += 1
    return sent


def build_notification_message(item: dict[str, str]) -> str:
    if item.get("due_at_utc"):
        return f"Reminder: {item['title']}\nDue at {item['due_at_utc']}"
    return f"Reminder: {item['title']}"


def main() -> None:
    asyncio.run(dispatch_due_notifications())
