from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

from reminder_bot.repository import (
    get_google_tokens,
    set_google_state,
    store_google_tokens,
)
from reminder_bot.settings import Settings


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDAR_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar"


def build_google_auth_url(settings: Settings, db_path, user_id: str) -> str:
    state = f"{user_id}:{secrets.token_urlsafe(16)}"
    set_google_state(db_path, user_id, state)
    query = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": CALENDAR_SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
    )
    return f"{GOOGLE_AUTH_URL}?{query}"


async def exchange_code_for_token(
    settings: Settings,
    db_path,
    *,
    user_id: str,
    code: str,
) -> None:
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        response.raise_for_status()
        payload = response.json()

    expiry_utc = None
    if payload.get("expires_in"):
        expiry_utc = (datetime.now(timezone.utc) + timedelta(seconds=payload["expires_in"])).isoformat()

    store_google_tokens(
        db_path,
        user_id,
        {
            "access_token": payload["access_token"],
            "refresh_token": payload.get("refresh_token"),
            "token_uri": GOOGLE_TOKEN_URL,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "scopes": payload.get("scope", CALENDAR_SCOPE).split(),
            "expiry_utc": expiry_utc,
        },
    )


async def ensure_google_access_token(settings: Settings, db_path, user_id: str) -> str | None:
    token_row = get_google_tokens(db_path, user_id)
    if not token_row:
        return None

    expiry_value = token_row.get("expiry_utc")
    if not expiry_value:
        return token_row["access_token"]

    expiry = datetime.fromisoformat(expiry_value)
    if expiry > datetime.now(timezone.utc) + timedelta(minutes=5):
        return token_row["access_token"]

    refresh_token = token_row.get("refresh_token")
    if not refresh_token:
        return token_row["access_token"]

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        response.raise_for_status()
        payload = response.json()

    expiry_utc = None
    if payload.get("expires_in"):
        expiry_utc = (datetime.now(timezone.utc) + timedelta(seconds=payload["expires_in"])).isoformat()

    store_google_tokens(
        db_path,
        user_id,
        {
            "access_token": payload["access_token"],
            "refresh_token": refresh_token,
            "token_uri": GOOGLE_TOKEN_URL,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "scopes": token_row["scopes"],
            "expiry_utc": expiry_utc,
        },
    )
    return payload["access_token"]


async def create_event(
    settings: Settings,
    db_path,
    *,
    user_id: str,
    title: str,
    details: str,
    due_at_local: datetime,
    timezone_name: str,
) -> str | None:
    access_token = await ensure_google_access_token(settings, db_path, user_id)
    if not access_token:
        return None

    tz = ZoneInfo(timezone_name)
    start_local = due_at_local.astimezone(tz)
    end_local = start_local + timedelta(hours=1)
    payload = {
        "summary": title,
        "description": details,
        "start": {
            "dateTime": start_local.isoformat(),
            "timeZone": timezone_name,
        },
        "end": {
            "dateTime": end_local.isoformat(),
            "timeZone": timezone_name,
        },
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            GOOGLE_CALENDAR_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        return response.json()["id"]
