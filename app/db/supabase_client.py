"""
Supabase client singleton + basic data access helpers.
Every service in the app imports `supabase` from here instead of
creating its own client, so we have one connection pool.
"""

from supabase import create_client, Client
from app.config import SUPABASE_URL, SUPABASE_KEY

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


# ---------- Users ----------

def get_user_by_telegram_id(telegram_id: int):
    result = supabase.table("users").select("*").eq("telegram_id", telegram_id).execute()
    return result.data[0] if result.data else None


def create_user(telegram_id: int, username: str | None, first_name: str | None):
    result = supabase.table("users").insert({
        "telegram_id": telegram_id,
        "username": username,
        "first_name": first_name,
    }).execute()
    return result.data[0]


def mark_onboarding_complete(user_id: str):
    supabase.table("users").update({"onboarding_completed": True}).eq("id", user_id).execute()


# ---------- Profiles ----------

def get_profile(user_id: str):
    result = supabase.table("user_profiles").select("*").eq("user_id", user_id).execute()
    return result.data[0] if result.data else None


def upsert_profile(user_id: str, fields: dict):
    fields = {**fields, "user_id": user_id}
    supabase.table("user_profiles").upsert(fields, on_conflict="user_id").execute()


# ---------- Conversations ----------

def save_message(user_id: str, role: str, content: str):
    result = supabase.table("conversations").insert({
        "user_id": user_id,
        "role": role,
        "content": content,
    }).execute()
    return result.data[0]


def get_recent_messages(user_id: str, limit: int = 10):
    result = (
        supabase.table("conversations")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return list(reversed(result.data))  # chronological order


# ---------- Integrations ----------

def get_integration(user_id: str, provider: str = "google_calendar"):
    result = (
        supabase.table("integrations")
        .select("*")
        .eq("user_id", user_id)
        .eq("provider", provider)
        .execute()
    )
    return result.data[0] if result.data else None


def upsert_integration(user_id: str, provider: str, access_token: str, refresh_token: str, expires_at: str, scopes: str):
    supabase.table("integrations").upsert({
        "user_id": user_id,
        "provider": provider,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_at": expires_at,
        "scopes": scopes,
    }, on_conflict="user_id,provider").execute()


# ---------- Sent news (dedupe) ----------

def has_news_been_sent(user_id: str, news_hash: str) -> bool:
    result = (
        supabase.table("sent_news")
        .select("id")
        .eq("user_id", user_id)
        .eq("news_hash", news_hash)
        .execute()
    )
    return len(result.data) > 0


def mark_news_sent(user_id: str, news_hash: str):
    supabase.table("sent_news").insert({"user_id": user_id, "news_hash": news_hash}).execute()
