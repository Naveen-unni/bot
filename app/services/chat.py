"""
Core chat orchestration: takes a user message, gathers context
(recent history + RAG-retrieved older context + live tools if needed),
and generates a personalized reply via LangChain + OpenAI.
"""

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from app.config import OPENAI_API_KEY, OPENAI_MODEL
from app.db.supabase_client import (
    get_recent_messages,
    save_message,
    get_profile,
)
from app.services.rag import retrieve_relevant_context, store_embedding

llm = ChatOpenAI(model=OPENAI_MODEL, api_key=OPENAI_API_KEY, temperature=0.4)

SYSTEM_PROMPT = """You are Atlas, a financial intelligence assistant living inside Telegram.

You are a knowledgeable colleague, not a command-driven bot. Your job is to:
- Save the user time
- Surface only what matters, filtered and explained
- Keep responses short, concrete, and actionable
- Never dump long unfiltered summaries
- Reference relevant past conversation naturally when it helps

User profile:
{profile}

Relevant past context (may be empty):
{rag_context}
"""


def _build_history_messages(history: list[dict]) -> list:
    messages = []
    for msg in history:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        else:
            messages.append(AIMessage(content=msg["content"]))
    return messages


async def generate_reply(user_id: str, user_message: str) -> str:
    profile = get_profile(user_id) or {}
    recent_history = get_recent_messages(user_id, limit=10)
    rag_snippets = await retrieve_relevant_context(user_id, user_message)

    system_prompt = SYSTEM_PROMPT.format(
        profile=profile or "No profile set yet.",
        rag_context="\n".join(f"- {s}" for s in rag_snippets) or "None.",
    )

    messages = [SystemMessage(content=system_prompt)]
    messages += _build_history_messages(recent_history)
    messages.append(HumanMessage(content=user_message))

    response = await llm.ainvoke(messages)
    reply_text = response.content

    # Persist both sides of the exchange
    save_message(user_id, "user", user_message)
    assistant_row = save_message(user_id, "assistant", reply_text)

    # Store embeddings for future RAG retrieval (fire-and-forget would be
    # better in production via background task, kept sync here for clarity)
    await store_embedding(user_id, assistant_row["id"], f"User: {user_message}\nAtlas: {reply_text}")

    return reply_text


async def stream_reply(user_id: str, user_message: str):
    """
    Generator version for streaming responses token-by-token.
    Use with FastAPI's StreamingResponse.
    """
    profile = get_profile(user_id) or {}
    recent_history = get_recent_messages(user_id, limit=10)
    rag_snippets = await retrieve_relevant_context(user_id, user_message)

    system_prompt = SYSTEM_PROMPT.format(
        profile=profile or "No profile set yet.",
        rag_context="\n".join(f"- {s}" for s in rag_snippets) or "None.",
    )

    messages = [SystemMessage(content=system_prompt)]
    messages += _build_history_messages(recent_history)
    messages.append(HumanMessage(content=user_message))

    full_reply = ""
    async for chunk in llm.astream(messages):
        token = chunk.content
        full_reply += token
        yield token

    save_message(user_id, "user", user_message)
    assistant_row = save_message(user_id, "assistant", full_reply)
    await store_embedding(user_id, assistant_row["id"], f"User: {user_message}\nAtlas: {full_reply}")
