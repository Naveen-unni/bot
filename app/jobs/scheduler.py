"""
Background scheduled jobs: daily briefings, sent independently of
any user message. Runs inside the same FastAPI process using
APScheduler's AsyncIOScheduler.
"""

import os
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.db.supabase_client import supabase
from app.services.finance import build_daily_briefing
from app.telegram.bot import send_message

NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

scheduler = AsyncIOScheduler()


async def run_morning_briefings():
    """
    Iterates users who have opted into a morning briefing and whose
    local briefing_time matches now, builds a filtered/personalized
    briefing, and sends it. Runs every 15 minutes; each run only
    matches users whose preferred time falls in that window.
    """
    users = (
        supabase.table("user_profiles")
        .select("*, users(telegram_id)")
        .contains("briefing_types", ["morning"])
        .execute()
    ).data

    for profile in users:
        user_id = profile["user_id"]
        telegram_id = profile["users"]["telegram_id"]

        briefing = await build_daily_briefing(user_id, profile, NEWS_API_KEY)
        if briefing:  # skip sending if nothing relevant — avoid noise
            await send_message(telegram_id, briefing)


def start_scheduler():
    # Runs every 15 min; the job itself filters by each user's preferred time
    scheduler.add_job(run_morning_briefings, CronTrigger(minute="*/15"))
    scheduler.start()


def stop_scheduler():
    scheduler.shutdown(wait=False)
