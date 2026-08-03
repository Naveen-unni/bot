"""
Atlas AI — FastAPI entry point.

Handles:
  - Telegram webhook (incoming messages)
  - Routing between onboarding / normal chat
  - Google OAuth callback for Calendar
  - Scheduler lifecycle
"""

from fastapi import FastAPI, Request, Header, HTTPException
from contextlib import asynccontextmanager

from app.config import validate_config, TELEGRAM_WEBHOOK_SECRET
from app.db.supabase_client import get_user_by_telegram_id, create_user
from app.services.onboarding import start_onboarding, is_onboarding_active, handle_onboarding_message
from app.services.chat import generate_reply
from app.services.calendar_service import build_auth_url, handle_oauth_callback, get_todays_agenda, format_agenda_message
from app.telegram.bot import send_message, send_typing_action, answer_callback_query
from app.jobs.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_config()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="Atlas AI", lifespan=lifespan)


@app.get("/")
async def health_check():
    return {"status": "ok", "service": "Atlas AI"}


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default=None)):
    # Verify the request genuinely came from Telegram
    if x_telegram_bot_api_secret_token != TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    payload = await request.json()
print("Received:", repr(x_telegram_bot_api_secret_token))
    print("Expected:", repr(TELEGRAM_WEBHOOK_SECRET))

    # Handle button taps
    if "callback_query" in payload:
        callback = payload["callback_query"]
        await answer_callback_query(callback["id"])
        # route callback["data"] to whatever action it represents
        return {"ok": True}

    message = payload.get("message")
    if not message or "text" not in message:
        return {"ok": True}  # ignore non-text updates (stickers, photos, etc. for now)

    telegram_id = message["from"]["id"]
    username = message["from"].get("username")
    first_name = message["from"].get("first_name")
    text = message["text"].strip()

    user = get_user_by_telegram_id(telegram_id)
    if not user:
        user = create_user(telegram_id, username, first_name)

    await send_typing_action(telegram_id)

    try:
        if text == "/start":
            reply = start_onboarding(telegram_id)
        elif is_onboarding_active(telegram_id):
            reply, _completed = handle_onboarding_message(telegram_id, user["id"], text)
        elif text == "/agenda":
            events = get_todays_agenda(user["id"])
            reply = format_agenda_message(events)
        elif text == "/connect_calendar":
            auth_url = build_auth_url(telegram_id)
            reply = f"Connect your Google Calendar here:\n{auth_url}"
        else:
            reply = await generate_reply(user["id"], text)
    except Exception as e:
        # Never let the bot go silent on an error — always give the user something
        reply = "Something went wrong on my end — mind trying that again in a moment?"
        print(f"[ERROR] telegram_webhook: {e}")

    await send_message(telegram_id, reply)
    return {"ok": True}


@app.get("/auth/google/callback")
async def google_oauth_callback(code: str, state: str):
    """
    `state` is the telegram_id we passed when building the auth URL.
    We look up the internal user_id before storing tokens.
    """
    telegram_id = int(state)
    user = get_user_by_telegram_id(telegram_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        handle_oauth_callback(code, user["id"])
    except Exception as e:
        print(f"[ERROR] google_oauth_callback: {e}")
        raise HTTPException(status_code=500, detail="Failed to complete Google authorization")

    await send_message(telegram_id, "✅ Google Calendar connected! Try /agenda to see today's schedule.")
    return {"status": "success", "message": "You can close this tab and return to Telegram."}
