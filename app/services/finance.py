"""
Finance intelligence service.

This is the core "not a headline aggregator" logic:
  1. Fetch raw news/market data from a live source
  2. Filter for relevance to the user's profile
  3. Deduplicate against what's already been sent
  4. Use the LLM to explain WHY each item matters to this user
"""

import hashlib
import httpx
from openai import AsyncOpenAI
from app.config import OPENAI_API_KEY, OPENAI_MODEL
from app.db.supabase_client import has_news_been_sent, mark_news_sent

client = AsyncOpenAI(api_key=OPENAI_API_KEY)

# Swap this for a real provider (e.g. NewsAPI, Finnhub, Alpha Vantage)
NEWS_API_URL = "https://newsapi.org/v2/everything"


async def fetch_raw_news(query: str, api_key: str, page_size: int = 15) -> list[dict]:
    async with httpx.AsyncClient() as http_client:
        resp = await http_client.get(
            NEWS_API_URL,
            params={"q": query, "sortBy": "publishedAt", "pageSize": page_size, "apiKey": api_key},
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("articles", [])


def _hash_article(article: dict) -> str:
    key = (article.get("title", "") + article.get("url", "")).encode("utf-8")
    return hashlib.sha256(key).hexdigest()


def deduplicate_articles(user_id: str, articles: list[dict]) -> list[dict]:
    fresh = []
    for article in articles:
        h = _hash_article(article)
        if not has_news_been_sent(user_id, h):
            article["_hash"] = h
            fresh.append(article)
    return fresh


async def filter_and_explain(user_id: str, profile: dict, articles: list[dict]) -> list[dict]:
    """
    Sends candidate articles + user profile to the LLM, asking it to:
      - drop anything irrelevant
      - explain in one sentence why each kept item matters to this user
    Returns a trimmed list of {title, url, why_it_matters}.
    """
    if not articles:
        return []

    articles_text = "\n".join(
        f"- {a['title']} ({a.get('source', {}).get('name', 'unknown')}): {a.get('description', '')}"
        for a in articles
    )

    prompt = f"""
You are a financial analyst filtering news for a specific user.

User profile:
- Occupation: {profile.get('occupation')}
- Interests: {profile.get('interests')}
- Industries: {profile.get('industries')}
- Companies followed: {profile.get('companies_followed')}

Candidate articles:
{articles_text}

Instructions:
- Keep ONLY articles genuinely relevant to this user's profile.
- Drop duplicates covering the same underlying story.
- For each kept article, write ONE short sentence on why it matters to THIS user specifically.
- Return strict JSON: a list of objects with "title", "why_it_matters".
- If nothing is relevant, return an empty list.
"""

    response = await client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
    )

    import json
    try:
        parsed = json.loads(response.choices[0].message.content)
        return parsed.get("articles", parsed) if isinstance(parsed, dict) else parsed
    except (json.JSONDecodeError, AttributeError):
        return []


async def build_daily_briefing(user_id: str, profile: dict, news_api_key: str) -> str:
    """
    Full pipeline: fetch -> dedupe -> filter/explain -> format as a
    concise Telegram-ready message. Marks sent articles so they're
    not repeated tomorrow.
    """
    query = " OR ".join(profile.get("interests", []) or ["markets"])
    raw = await fetch_raw_news(query, news_api_key)
    fresh = deduplicate_articles(user_id, raw)
    relevant = await filter_and_explain(user_id, profile, fresh)

    if not relevant:
        return ""  # nothing worth sending — avoid notification for notification's sake

    lines = ["*Your Morning Briefing*\n"]
    for item in relevant[:5]:
        lines.append(f"• *{item['title']}*\n  {item['why_it_matters']}")

    # Mark originals as sent (match back by title since LLM reshapes the list)
    sent_titles = {item["title"] for item in relevant}
    for article in fresh:
        if article["title"] in sent_titles:
            mark_news_sent(user_id, article["_hash"])

    return "\n\n".join(lines)
