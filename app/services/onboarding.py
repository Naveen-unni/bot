"""
Onboarding flow: a short, skippable conversation that builds the
user's initial profile instead of a long form.

State is tracked with a simple in-memory step pointer per user,
keyed by telegram_id. For production, move this to Redis or a DB
column so it survives server restarts.
"""

from app.db.supabase_client import upsert_profile, mark_onboarding_complete

# telegram_id -> current onboarding step index
_onboarding_state: dict[int, int] = {}

STEPS = [
    {
        "key": "occupation",
        "question": "Quick one to start — what do you do? (e.g. \"product manager\", \"investor\", \"student\")",
    },
    {
        "key": "interests",
        "question": "What topics or industries do you want me tracking? (e.g. \"semiconductors, startups, AI\")",
    },
    {
        "key": "briefing_time",
        "question": "When should I send your daily briefing? (e.g. \"8am\", \"7:30\")",
    },
]

SKIP_KEYWORDS = {"skip", "skip onboarding", "no thanks", "later"}


def start_onboarding(telegram_id: int) -> str:
    _onboarding_state[telegram_id] = 0
    return (
        "Hey! I'm Atlas — I'll help you keep track of what actually matters "
        "in finance and markets, without the noise.\n\n"
        "I've got a couple of quick questions to personalize things, "
        "or just say *skip* to jump straight in.\n\n"
        + STEPS[0]["question"]
    )


def is_onboarding_active(telegram_id: int) -> bool:
    return telegram_id in _onboarding_state


def handle_onboarding_message(telegram_id: int, user_id: str, message: str) -> tuple[str, bool]:
    """
    Processes one onboarding answer.
    Returns (reply_text, is_complete).
    """
    if message.strip().lower() in SKIP_KEYWORDS:
        _finish(telegram_id, user_id)
        return ("No problem — you're all set. Ask me anything, or say "
                "\"what's happening in markets today\" to see a sample briefing."), True

    step_index = _onboarding_state.get(telegram_id, 0)
    step = STEPS[step_index]

    # Store the raw answer against its profile field
    value = message.strip()
    if step["key"] == "interests":
        value = [v.strip() for v in value.replace(" and ", ",").split(",") if v.strip()]
    upsert_profile(user_id, {step["key"]: value})

    step_index += 1
    if step_index >= len(STEPS):
        _finish(telegram_id, user_id)
        return ("Perfect, you're all set! I'll start tailoring updates to what you told me. "
                "Try asking: \"what happened in markets today?\""), True

    _onboarding_state[telegram_id] = step_index
    return STEPS[step_index]["question"], False


def _finish(telegram_id: int, user_id: str):
    mark_onboarding_complete(user_id)
    _onboarding_state.pop(telegram_id, None)
