from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    user_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    timezone: str | None = None
    create_calendar_event: bool = False


class IngestResponse(BaseModel):
    reminder_id: str
    reply_text: str
    due_at_utc: datetime | None = None
    notification_times_utc: list[datetime]
    google_auth_url: str | None = None
