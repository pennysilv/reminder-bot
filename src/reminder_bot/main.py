from __future__ import annotations

import os

import uvicorn
from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from reminder_bot.cron import dispatch_due_notifications
from reminder_bot.db import init_db
from reminder_bot.google_calendar import build_google_auth_url, exchange_code_for_token
from reminder_bot.repository import get_user, upsert_user
from reminder_bot.schemas import IngestRequest, IngestResponse
from reminder_bot.service import ingest_text
from reminder_bot.settings import get_settings
from reminder_bot.telegram import send_message


settings = get_settings()
app = FastAPI(title="Reminder Bot")


@app.on_event("startup")
def startup() -> None:
    init_db(settings.sqlite_path)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/cron/dispatch")
async def cron_dispatch(request: Request) -> dict[str, int]:
    auth_header = request.headers.get("authorization", "")
    expected = f"Bearer {settings.cron_secret}"
    if auth_header != expected:
        raise HTTPException(status_code=403, detail="Invalid cron secret")

    sent = await dispatch_due_notifications()
    return {"sent_notifications": sent}


@app.post("/ingest", response_model=IngestResponse)
async def ingest(payload: IngestRequest) -> IngestResponse:
    return await ingest_text(
        settings,
        db_path=settings.sqlite_path,
        user_id=payload.user_id,
        text=payload.text,
        timezone_name=payload.timezone,
        create_calendar_event=payload.create_calendar_event,
    )


@app.post("/telegram/webhook/{secret}")
async def telegram_webhook(
    request: Request,
    secret: str = Path(),
) -> dict[str, bool]:
    if secret != settings.telegram_webhook_secret:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    update = await request.json()
    message = update.get("message") or {}
    text = message.get("text", "").strip()
    chat = message.get("chat") or {}
    user_id = str(chat.get("id", ""))
    if not user_id or not text:
        return {"ok": True}

    if text.startswith("/start"):
        await send_message(
            settings,
            user_id,
            "Send me a reminder like 'dentist on Friday at 16:00' or use /connect_google.",
        )
        return {"ok": True}

    if text.startswith("/timezone "):
        timezone_name = text.split(maxsplit=1)[1].strip()
        upsert_user(settings.sqlite_path, user_id, timezone_name)
        await send_message(settings, user_id, f"Timezone updated to {timezone_name}")
        return {"ok": True}

    if text.startswith("/connect_google"):
        user = get_user(settings.sqlite_path, user_id)
        timezone_name = user["timezone"] if user else settings.default_timezone
        upsert_user(settings.sqlite_path, user_id, timezone_name)
        auth_url = build_google_auth_url(settings, settings.sqlite_path, user_id)
        await send_message(settings, user_id, f"Authorize Google Calendar: {auth_url}")
        return {"ok": True}

    response = await ingest_text(
        settings,
        db_path=settings.sqlite_path,
        user_id=user_id,
        text=text,
        timezone_name=None,
        create_calendar_event=False,
    )
    await send_message(settings, user_id, response.reply_text)
    return {"ok": True}


@app.get("/google/oauth/start/{user_id}")
async def google_oauth_start(user_id: str) -> RedirectResponse:
    user = get_user(settings.sqlite_path, user_id)
    timezone_name = user["timezone"] if user else settings.default_timezone
    upsert_user(settings.sqlite_path, user_id, timezone_name)
    auth_url = build_google_auth_url(settings, settings.sqlite_path, user_id)
    return RedirectResponse(auth_url)


@app.get("/google/oauth/callback")
async def google_oauth_callback(code: str, state: str) -> HTMLResponse:
    user_id = state.split(":", 1)[0]
    user = get_user(settings.sqlite_path, user_id)
    if not user or user.get("google_state") != state:
        raise HTTPException(status_code=400, detail="Invalid OAuth state")
    await exchange_code_for_token(
        settings,
        settings.sqlite_path,
        user_id=user_id,
        code=code,
    )
    return HTMLResponse(
        "<h1>Google Calendar connected</h1><p>You can return to Telegram now.</p>"
    )


def run() -> None:
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("reminder_bot.main:app", host="0.0.0.0", port=port, reload=False)
