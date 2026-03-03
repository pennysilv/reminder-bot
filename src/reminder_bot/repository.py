from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from reminder_bot.db import get_connection


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def upsert_user(db_path, user_id: str, timezone_name: str) -> None:
    now = utc_now().isoformat()
    with get_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO users (user_id, timezone, google_state, created_at_utc, updated_at_utc)
            VALUES (?, ?, NULL, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET timezone = excluded.timezone, updated_at_utc = excluded.updated_at_utc
            """,
            (user_id, timezone_name, now, now),
        )


def get_user(db_path, user_id: str) -> dict[str, Any] | None:
    with get_connection(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def set_google_state(db_path, user_id: str, state: str) -> None:
    with get_connection(db_path) as connection:
        connection.execute(
            "UPDATE users SET google_state = ?, updated_at_utc = ? WHERE user_id = ?",
            (state, utc_now().isoformat(), user_id),
        )


def create_reminder(
    db_path,
    reminder_id: str,
    user_id: str,
    title: str,
    details: str,
    due_at_utc: str | None,
    source_text: str,
) -> None:
    with get_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO reminders (id, user_id, title, details, due_at_utc, source_text, status, calendar_event_id, created_at_utc)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', NULL, ?)
            """,
            (
                reminder_id,
                user_id,
                title,
                details,
                due_at_utc,
                source_text,
                utc_now().isoformat(),
            ),
        )


def create_notifications(
    db_path,
    reminder_id: str,
    user_id: str,
    notification_times_utc: list[str],
) -> None:
    with get_connection(db_path) as connection:
        for index, send_at_utc in enumerate(notification_times_utc, start=1):
            connection.execute(
                """
                INSERT INTO notifications (id, reminder_id, user_id, send_at_utc, channel, sent_at_utc)
                VALUES (?, ?, ?, ?, 'telegram', NULL)
                """,
                (f"{reminder_id}-n{index}", reminder_id, user_id, send_at_utc),
            )


def list_due_notifications(db_path, now_utc: str) -> list[dict[str, Any]]:
    with get_connection(db_path) as connection:
        rows = connection.execute(
            """
            SELECT n.id AS notification_id,
                   n.send_at_utc,
                   r.title,
                   r.details,
                   r.due_at_utc,
                   r.id AS reminder_id,
                   u.user_id
            FROM notifications AS n
            JOIN reminders AS r ON r.id = n.reminder_id
            JOIN users AS u ON u.user_id = n.user_id
            WHERE n.sent_at_utc IS NULL
              AND n.send_at_utc <= ?
            ORDER BY n.send_at_utc ASC
            """,
            (now_utc,),
        ).fetchall()
    return [dict(row) for row in rows]


def mark_notification_sent(db_path, notification_id: str) -> None:
    with get_connection(db_path) as connection:
        connection.execute(
            "UPDATE notifications SET sent_at_utc = ? WHERE id = ?",
            (utc_now().isoformat(), notification_id),
        )


def store_google_tokens(db_path, user_id: str, token_payload: dict[str, Any]) -> None:
    now = utc_now().isoformat()
    scopes = token_payload.get("scopes", [])
    if isinstance(scopes, str):
        scopes_value = scopes
    else:
        scopes_value = json.dumps(scopes)
    with get_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO google_tokens (
                user_id, access_token, refresh_token, token_uri, client_id, client_secret, scopes,
                expiry_utc, created_at_utc, updated_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                access_token = excluded.access_token,
                refresh_token = excluded.refresh_token,
                token_uri = excluded.token_uri,
                client_id = excluded.client_id,
                client_secret = excluded.client_secret,
                scopes = excluded.scopes,
                expiry_utc = excluded.expiry_utc,
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                user_id,
                token_payload["access_token"],
                token_payload.get("refresh_token"),
                token_payload.get("token_uri", "https://oauth2.googleapis.com/token"),
                token_payload["client_id"],
                token_payload["client_secret"],
                scopes_value,
                token_payload.get("expiry_utc"),
                now,
                now,
            ),
        )


def get_google_tokens(db_path, user_id: str) -> dict[str, Any] | None:
    with get_connection(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM google_tokens WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def update_calendar_event_id(db_path, reminder_id: str, event_id: str) -> None:
    with get_connection(db_path) as connection:
        connection.execute(
            "UPDATE reminders SET calendar_event_id = ? WHERE id = ?",
            (event_id, reminder_id),
        )
