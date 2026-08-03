"""
Google Calendar integration:
  - OAuth flow to connect a user's account (tokens stored encrypted)
  - Fetching today's agenda
  - Creating simple event reminders
"""

from datetime import datetime, timedelta
from cryptography.fernet import Fernet
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GOOGLE_REDIRECT_URI,
    GOOGLE_SCOPES,
    ENCRYPTION_KEY,
)
from app.db.supabase_client import get_integration, upsert_integration

fernet = Fernet(ENCRYPTION_KEY.encode()) if ENCRYPTION_KEY else None


def _client_config():
    return {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [GOOGLE_REDIRECT_URI],
        }
    }


def encrypt(value: str) -> str:
    return fernet.encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return fernet.decrypt(value.encode()).decode()


def build_auth_url(telegram_id: int) -> str:
    """
    Generates the Google consent URL. `state` carries the telegram_id
    so the callback knows which user to link the tokens to.
    """
    flow = Flow.from_client_config(
        _client_config(), scopes=GOOGLE_SCOPES, redirect_uri=GOOGLE_REDIRECT_URI
    )
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        prompt="consent",
        state=str(telegram_id),
    )
    return auth_url


def handle_oauth_callback(code: str, user_id: str):
    """
    Exchanges the auth code for tokens and stores them encrypted.
    Call this from the FastAPI /auth/google/callback route.
    """
    flow = Flow.from_client_config(
        _client_config(), scopes=GOOGLE_SCOPES, redirect_uri=GOOGLE_REDIRECT_URI
    )
    flow.fetch_token(code=code)
    creds = flow.credentials

    upsert_integration(
        user_id=user_id,
        provider="google_calendar",
        access_token=encrypt(creds.token),
        refresh_token=encrypt(creds.refresh_token),
        expires_at=creds.expiry.isoformat() if creds.expiry else None,
        scopes=" ".join(creds.scopes or []),
    )


def _get_credentials(user_id: str) -> Credentials | None:
    row = get_integration(user_id, "google_calendar")
    if not row:
        return None
    return Credentials(
        token=decrypt(row["access_token"]),
        refresh_token=decrypt(row["refresh_token"]),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
        scopes=GOOGLE_SCOPES,
    )


def get_todays_agenda(user_id: str) -> list[dict]:
    """Returns today's events, or [] if not connected."""
    creds = _get_credentials(user_id)
    if not creds:
        return []

    service = build("calendar", "v3", credentials=creds)
    now = datetime.utcnow()
    start = now.replace(hour=0, minute=0, second=0).isoformat() + "Z"
    end = (now.replace(hour=23, minute=59, second=59)).isoformat() + "Z"

    events_result = service.events().list(
        calendarId="primary",
        timeMin=start,
        timeMax=end,
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    return events_result.get("items", [])


def format_agenda_message(events: list[dict]) -> str:
    if not events:
        return "No events on your calendar today. Clear day \u2014 enjoy it."

    lines = ["*Today's Agenda*\n"]
    for event in events:
        start = event["start"].get("dateTime", event["start"].get("date"))
        title = event.get("summary", "Untitled event")
        lines.append(f"• {start[11:16] if 'T' in start else 'All day'} — {title}")
    return "\n".join(lines)
