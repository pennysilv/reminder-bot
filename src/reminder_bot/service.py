from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from reminder_bot.google_calendar import build_google_auth_url, create_event
from reminder_bot.parser import parse_user_text
from reminder_bot.repository import (
    create_notifications,
    create_reminder,
    get_user,
    update_calendar_event_id,
    upsert_user,
)
from reminder_bot.schemas import IngestResponse
from reminder_bot.settings import Settings


async def ingest_text(
    settings: Settings,
    *,
    db_path,
    user_id: str,
    text: str,
    timezone_name: str | None,
    create_calendar_event: bool,
) -> IngestResponse:
    user = get_user(db_path, user_id)
    effective_timezone = timezone_name or (user["timezone"] if user else settings.default_timezone)
    upsert_user(db_path, user_id, effective_timezone)

    now = datetime.now(timezone.utc)
    parsed = parse_user_text(
        text,
        now=now,
        timezone_name=effective_timezone,
        create_calendar_event=create_calendar_event,
    )

    reminder_id = str(uuid4())
    due_at_utc = parsed.due_at_local.astimezone(timezone.utc) if parsed.due_at_local else None
    notification_times_utc = [
        reminder_time.astimezone(timezone.utc) for reminder_time in parsed.notification_times_local
    ]

    create_reminder(
        db_path,
        reminder_id,
        user_id,
        parsed.title,
        parsed.details,
        due_at_utc.isoformat() if due_at_utc else None,
        text,
    )
    create_notifications(
        db_path,
        reminder_id,
        user_id,
        [scheduled.isoformat() for scheduled in notification_times_utc],
    )

    google_auth_url = None
    if parsed.create_calendar_event and parsed.due_at_local:
        event_id = await create_event(
            settings,
            db_path,
            user_id=user_id,
            title=parsed.title,
            details=parsed.details,
            due_at_local=parsed.due_at_local,
            timezone_name=effective_timezone,
        )
        if event_id:
            update_calendar_event_id(db_path, reminder_id, event_id)
        else:
            google_auth_url = build_google_auth_url(settings, db_path, user_id)

    reply_text = build_reply_text(
        title=parsed.title,
        due_at_utc=due_at_utc,
        notification_times_utc=notification_times_utc,
        google_auth_url=google_auth_url,
    )
    return IngestResponse(
        reminder_id=reminder_id,
        reply_text=reply_text,
        due_at_utc=due_at_utc,
        notification_times_utc=notification_times_utc,
        google_auth_url=google_auth_url,
    )


def build_reply_text(
    *,
    title: str,
    due_at_utc: datetime | None,
    notification_times_utc: list[datetime],
    google_auth_url: str | None,
) -> str:
    lines = [f"Saved reminder: {title}"]
    if due_at_utc:
        lines.append(f"Due at (UTC): {due_at_utc.strftime('%Y-%m-%d %H:%M')}")
    else:
        lines.append("No exact time detected, so I scheduled three reminders for today.")
    lines.append(
        "Notifications: " + ", ".join(moment.strftime("%Y-%m-%d %H:%M UTC") for moment in notification_times_utc)
    )
    if google_auth_url:
        lines.append(f"Connect Google Calendar first: {google_auth_url}")
    return "\n".join(lines)
