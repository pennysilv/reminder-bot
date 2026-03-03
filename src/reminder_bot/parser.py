from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

TIME_PATTERN = re.compile(
    r"\b(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>am|pm)?\b",
    re.IGNORECASE,
)


@dataclass
class ParsedReminder:
    title: str
    details: str
    due_at_local: datetime | None
    notification_times_local: list[datetime]
    create_calendar_event: bool


def parse_user_text(
    text: str,
    *,
    now: datetime,
    timezone_name: str,
    create_calendar_event: bool = False,
) -> ParsedReminder:
    tz = ZoneInfo(timezone_name)
    local_now = now.astimezone(tz)
    due_at = extract_due_at(text, local_now)
    notifications = plan_notification_times(due_at, local_now)
    title = extract_title(text)
    calendar_intent = bool(
        re.search(r"\b(calendar|schedule|book|add event)\b", text, re.IGNORECASE)
    )
    return ParsedReminder(
        title=title,
        details=text.strip(),
        due_at_local=due_at,
        notification_times_local=notifications,
        create_calendar_event=create_calendar_event or calendar_intent,
    )


def extract_due_at(text: str, now_local: datetime) -> datetime | None:
    lowered = text.lower()
    day: datetime | None = None
    if "tomorrow" in lowered:
        day = now_local + timedelta(days=1)
    elif "today" in lowered:
        day = now_local
    else:
        for weekday_name, weekday_value in WEEKDAYS.items():
            if weekday_name in lowered:
                offset = (weekday_value - now_local.weekday()) % 7
                if offset == 0:
                    offset = 7
                day = now_local + timedelta(days=offset)
                break

    time_match = TIME_PATTERN.search(lowered)
    parsed_time: time | None = None
    if time_match:
        hour = int(time_match.group("hour"))
        minute = int(time_match.group("minute") or 0)
        ampm = (time_match.group("ampm") or "").lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        if ampm == "am" and hour == 12:
            hour = 0
        if 0 <= hour < 24 and 0 <= minute < 60:
            parsed_time = time(hour=hour, minute=minute)

    if day and parsed_time:
        return day.replace(
            hour=parsed_time.hour,
            minute=parsed_time.minute,
            second=0,
            microsecond=0,
        )

    if parsed_time:
        candidate = now_local.replace(
            hour=parsed_time.hour,
            minute=parsed_time.minute,
            second=0,
            microsecond=0,
        )
        if candidate <= now_local:
            candidate = candidate + timedelta(days=1)
        return candidate

    return None


def plan_notification_times(
    due_at_local: datetime | None,
    now_local: datetime,
) -> list[datetime]:
    if due_at_local:
        notify_at = due_at_local - timedelta(hours=1)
        if notify_at <= now_local:
            notify_at = now_local + timedelta(minutes=1)
        return [notify_at]

    # For same-day, no-time reminders, send three spaced notifications later today.
    anchors = [
        now_local.replace(hour=10, minute=0, second=0, microsecond=0),
        now_local.replace(hour=15, minute=0, second=0, microsecond=0),
        now_local.replace(hour=20, minute=0, second=0, microsecond=0),
    ]
    future = [anchor for anchor in anchors if anchor > now_local]
    while len(future) < 3:
        last = future[-1] if future else now_local
        future.append(last + timedelta(hours=2))
    return future[:3]


def extract_title(text: str) -> str:
    cleaned = re.sub(
        r"^\s*(remind me to|i need to|please remind me to|schedule)\s+",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s+(today|tomorrow|on\s+\w+day)(?:\s+at\s+.+)?$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.strip(" .")
    return cleaned[:120] if cleaned else text.strip()[:120]
