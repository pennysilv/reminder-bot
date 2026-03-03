from __future__ import annotations

import argparse
import asyncio
import json

from reminder_bot.db import init_db
from reminder_bot.service import ingest_text
from reminder_bot.settings import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Local CLI for the reminder bot")
    parser.add_argument("text", nargs="?", help="Natural language reminder request")
    parser.add_argument("--user", help="Logical user id")
    parser.add_argument("--timezone", help="IANA timezone, for example Europe/Belgrade")
    parser.add_argument(
        "--calendar",
        action="store_true",
        help="Try to create a Google Calendar event as well",
    )
    parser.add_argument(
        "--dispatch-due",
        action="store_true",
        help="Send due notifications immediately and exit",
    )
    args = parser.parse_args()

    settings = get_settings()
    init_db(settings.sqlite_path)
    if args.dispatch_due:
        from reminder_bot.cron import dispatch_due_notifications

        sent = asyncio.run(dispatch_due_notifications())
        print(json.dumps({"sent_notifications": sent}, indent=2))
        return

    if not args.user or not args.text:
        parser.error("--user and text are required unless --dispatch-due is used")

    response = asyncio.run(
        ingest_text(
            settings,
            db_path=settings.sqlite_path,
            user_id=args.user,
            text=args.text,
            timezone_name=args.timezone,
            create_calendar_event=args.calendar,
        )
    )
    print(json.dumps(response.model_dump(mode="json"), indent=2))
