from __future__ import annotations

import asyncio

import httpx

from reminder_bot.settings import get_settings


async def trigger_dispatch() -> None:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{settings.app_base_url}/cron/dispatch",
            headers={"Authorization": f"Bearer {settings.cron_secret}"},
        )
        response.raise_for_status()
        print(response.text)


def main() -> None:
    asyncio.run(trigger_dispatch())
