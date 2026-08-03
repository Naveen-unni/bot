"""
Pydantic models used across the app for validation and type safety.
"""

from pydantic import BaseModel
from typing import Optional


class UserProfile(BaseModel):
    occupation: Optional[str] = None
    interests: Optional[list[str]] = None
    industries: Optional[list[str]] = None
    companies_followed: Optional[list[str]] = None
    vertical: str = "finance"
    briefing_time: Optional[str] = None       # "08:00"
    briefing_types: Optional[list[str]] = None
    timezone: str = "UTC"


class ChatRequest(BaseModel):
    telegram_id: int
    message: str


class ChatResponse(BaseModel):
    reply: str


class TelegramUpdate(BaseModel):
    """Minimal shape we actually read from Telegram's webhook payload."""
    update_id: int
    message: Optional[dict] = None
