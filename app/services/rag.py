"""
RAG (retrieval-augmented generation) service.

Every assistant/user message gets embedded and stored in
`conversation_embeddings`. When a new message comes in, we embed
it and pull the most semantically similar past messages via the
`match_conversations` Postgres function (pgvector cosine similarity).
"""

from openai import AsyncOpenAI
from app.config import OPENAI_API_KEY, EMBEDDING_MODEL
from app.db.supabase_client import supabase

client = AsyncOpenAI(api_key=OPENAI_API_KEY)


async def embed_text(text: str) -> list[float]:
    response = await client.embeddings.create(model=EMBEDDING_MODEL, input=text)
    return response.data[0].embedding


async def store_embedding(user_id: str, conversation_id: str, content: str):
    embedding = await embed_text(content)
    supabase.table("conversation_embeddings").insert({
        "user_id": user_id,
        "conversation_id": conversation_id,
        "content": content,
        "embedding": embedding,
    }).execute()


async def retrieve_relevant_context(user_id: str, query: str, match_count: int = 5) -> list[str]:
    """
    Returns a list of past conversation snippets relevant to the query,
    used to enrich the LLM prompt with long-term memory.
    """
    query_embedding = await embed_text(query)
    result = supabase.rpc(
        "match_conversations",
        {
            "query_embedding": query_embedding,
            "match_user_id": user_id,
            "match_count": match_count,
        },
    ).execute()

    if not result.data:
        return []
    # Only keep reasonably similar matches (cosine similarity threshold)
    return [row["content"] for row in result.data if row["similarity"] > 0.75]
