"""
Thin wrapper around the Telegram Bot API for sending messages,
typing indicators, and inline keyboards.
"""

import httpx
from app.config import TELEGRAM_BOT_TOKEN

TELEGRAM_API_BASE = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"


async def send_message(chat_id: int, text: str, buttons: list[list[dict]] | None = None):
    """
    Send a text message. `buttons` (optional) is a list of rows,
    each row a list of {"text": ..., "callback_data": ...} dicts,
    rendered as inline keyboard buttons.
    """
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
    }
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}

    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{TELEGRAM_API_BASE}/sendMessage", json=payload)
        resp.raise_for_status()
        return resp.json()


async def send_typing_action(chat_id: int):
    """Shows the 'bot is typing...' indicator in Telegram."""
    async with httpx.AsyncClient() as client:
        await client.post(
            f"{TELEGRAM_API_BASE}/sendChatAction",
            json={"chat_id": chat_id, "action": "typing"},
        )


async def answer_callback_query(callback_query_id: str, text: str = ""):
    """Acknowledges a button tap so Telegram stops showing the loading spinner."""
    async with httpx.AsyncClient() as client:
        await client.post(
            f"{TELEGRAM_API_BASE}/answerCallbackQuery",
            json={"callback_query_id": callback_query_id, "text": text},
        )


async def set_webhook(webhook_url: str, secret_token: str):
    """Registers our FastAPI endpoint as the Telegram webhook. Run once on startup/deploy."""
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{TELEGRAM_API_BASE}/setWebhook",
            json={"url": webhook_url, "secret_token": secret_token},
        )
        resp.raise_for_status()
        return resp.json()
