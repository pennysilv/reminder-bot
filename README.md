# Reminder Bot

A starter for a Telegram bot that can:

- turn free-form chat into reminders stored in SQLite
- notify the user through Telegram
- create Google Calendar events through a FastAPI app and OAuth
- accept the same text from a local CLI or another client

## Why this shape

The clean split is:

- `FastAPI`: webhook ingress, Google OAuth, and an internal `/ingest` API
- `SQLite`: users, reminders, notifications, and Google tokens
- `cron`: every minute, pick due notifications and send them through Telegram
- `CLI`: lets Codex or a terminal call the same ingestion pipeline without Telegram

`llms.txt` is included for discoverability, but it is not what makes ChatGPT or Codex call your bot. The actual integration surface is the HTTP API or CLI. If you want first-class tool use from Codex later, add an MCP server on top of the same service layer.

## Project layout

- `src/reminder_bot/main.py`: FastAPI app
- `src/reminder_bot/service.py`: reminder creation workflow
- `src/reminder_bot/parser.py`: simple natural-language parser
- `src/reminder_bot/google_calendar.py`: OAuth and event creation
- `src/reminder_bot/telegram.py`: Telegram send/reply client
- `src/reminder_bot/cron.py`: due-notification dispatcher
- `src/reminder_bot/db.py`: SQLite setup and queries
- `llms.txt`: service description for LLM-aware clients

## Setup

1. Create a virtualenv and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

2. Copy `.env.example` to `.env` and fill in:

- `TELEGRAM_BOT_TOKEN`
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REDIRECT_URI`
- `APP_BASE_URL`

3. Start the API:

```bash
uvicorn reminder_bot.main:app --reload
```

4. Point your Telegram webhook at:

```text
POST {APP_BASE_URL}/telegram/webhook/{TELEGRAM_WEBHOOK_SECRET}
```

5. Run the cron dispatcher every minute:

```cron
* * * * * cd /Users/pennysilv/Documents/reminder && /Users/pennysilv/Documents/reminder/.venv/bin/reminder-cron
```

## Railway deployment

For Railway, do not use a separate cron service that reads the same SQLite file directly. Railway volumes are attached to a service, so the safer shape is:

- one `web` service with the API, Telegram webhook, Google OAuth, and the mounted SQLite volume
- one `cron` service that only calls the web service's `/cron/dispatch` endpoint

### Web service

1. Push this repository to GitHub.
2. In Railway, create a new project and deploy from that GitHub repo.
3. Railway will detect the `Dockerfile`.
4. Set the start command for the web service to:

```bash
reminder-api
```

5. Generate a public domain for the web service.
6. Add a volume mounted at `/data`.
7. Set service variables:

```text
APP_BASE_URL=https://your-web-domain.up.railway.app
SQLITE_PATH=/data/reminder.db
DEFAULT_TIMEZONE=Europe/Belgrade
CRON_SECRET=strong-random-secret
TELEGRAM_BOT_TOKEN=...
TELEGRAM_WEBHOOK_SECRET=...
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
GOOGLE_REDIRECT_URI=https://your-web-domain.up.railway.app/google/oauth/callback
```

8. Optionally set healthcheck path to `/health`.

### Cron service

Create a second service from the same repo:

1. Add a new empty service in the same Railway project.
2. Connect it to the same GitHub repo.
3. Set the start command to:

```bash
reminder-railway-cron
```

4. Set the cron schedule to:

```text
* * * * *
```

5. Set these variables on the cron service:

```text
APP_BASE_URL=https://your-web-domain.up.railway.app
CRON_SECRET=the-same-secret-as-web
```

This cron service does not need a volume or SQLite access. It just triggers the web service to process due reminders.

### Telegram webhook on Railway

After the web service domain is ready, configure Telegram to call:

```text
https://your-web-domain.up.railway.app/telegram/webhook/<TELEGRAM_WEBHOOK_SECRET>
```

### Important production note

SQLite is acceptable for a first version on Railway only if a single web service owns the database volume. If you later need scaling, replicas, or more reliability, move to Postgres.

## Telegram behavior

- `I need to go to dentist on Friday at 16:00`
  - creates a reminder
  - schedules one Telegram notification one hour before the event
- `Remind me to wash the dishes`
  - creates a same-day reminder
  - schedules three notifications later that day
- `/connect_google`
  - sends the user a Google OAuth link
- `/timezone Europe/Belgrade`
  - updates the user timezone used for parsing and notifications

## Google Calendar authorization

Use OAuth 2.0 for an installed or web application in Google Cloud. The app exposes:

- `GET /google/oauth/start/{user_id}`: redirect the user to Google consent
- `GET /google/oauth/callback`: exchange the code for tokens and store them in SQLite

Once the user is connected, the service can create events with the `calendar` scope.

## CLI usage

This lets you use the same bot from a shell or from Codex:

```bash
reminder-cli --user local-dev "remind me to submit taxes tomorrow at 09:00"
reminder-cli --user local-dev --calendar "schedule product review on Thursday at 14:30"
```

The CLI writes into the same database and can create Calendar events if the user has already completed OAuth in the web flow.

## Notes on LLM integration

- `llms.txt` is documentation, not execution.
- For Codex CLI, the simplest path is the included CLI command or the `/ingest` endpoint.
- For ChatGPT, the practical path is exposing the API through an Action or another authenticated wrapper.
- For Codex-native tool use, build an MCP server later that calls `service.ingest_text`.

## Next production steps

- replace the heuristic parser with an LLM-backed structured extraction step
- encrypt Google refresh tokens at rest
- add tests for date parsing and notification planning
- move from SQLite to Postgres if you need multi-instance deployment
