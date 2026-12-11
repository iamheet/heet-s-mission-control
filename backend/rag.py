import os
import time
from datetime import datetime, timezone

from pymongo import MongoClient
from google import genai
from google.genai import types as genai_types

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "768"))
VECTOR_INDEX_NAME = "knowledge_vector_index"
TOP_K = 5

# ── Mongo client (singleton — one connection pool per process) ──────────────
_mongo_client: MongoClient | None = None


def _get_db():
    global _mongo_client
    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise RuntimeError("MONGODB_URI is not configured")
    if _mongo_client is None:
        _mongo_client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    return _mongo_client[os.getenv("MONGODB_DB", "jarvis_tracking")]


def _knowledge_collection():
    return _get_db()["knowledge"]


# ── Embeddings ───────────────────────────────────────────────────────────────
def embed_text(text: str, embed_client: "genai.Client") -> list[float] | None:
    """Embeds text via Gemini. Returns None on failure — never raises, so a
    flaky embedding call can't break the chat response around it."""
    try:
        resp = embed_client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=text,
            config=genai_types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIM),
        )
        return resp.embeddings[0].values
    except Exception as e:
        print(f"[rag] embed_text failed: {e}")
        return None


# ── Retrieval (runs once per request, before the agent loop) ────────────────
def retrieve_context(query: str, embed_client: "genai.Client", top_k: int = TOP_K) -> str:
    """Returns a formatted block of the top_k most relevant knowledge entries
    (chat history + static facts combined), or "" if unavailable for any
    reason. Never raises — RAG is an enhancement, not a dependency."""
    try:
        vector = embed_text(query, embed_client)
        if vector is None:
            return ""

        results = _knowledge_collection().aggregate([
            {
                "$vectorSearch": {
                    "index": VECTOR_INDEX_NAME,
                    "path": "embedding",
                    "queryVector": vector,
                    "numCandidates": top_k * 20,
                    "limit": top_k,
                }
            },
            {"$project": {"content": 1, "source": 1, "_id": 0}},
        ])
        chunks = [r["content"] for r in results if r.get("content")]
        if not chunks:
            return ""

        return "\n\n".join(f"- {c}" for c in chunks)
    except Exception as e:
        print(f"[rag] retrieve_context failed: {e}")
        return ""


# ── Short-term session history (last N messages, for the Ollama path) ───────
def get_session_history(session_id: str, limit: int = 8) -> list[dict]:
    """Returns up to `limit` most recent chat messages (role/content pairs,
    oldest first) for this session, parsed back out of the stored
    "Q: ...\\nA: ..." chat-history documents. Never raises — returns []
    on any failure, same fail-safe pattern as retrieve_context."""
    if limit <= 0 or not session_id or session_id == "unknown":
        return []
    try:
        n_exchanges = max(1, limit // 2)
        docs = list(
            _knowledge_collection()
            .find({"source": "chat", "sessionId": session_id})
            .sort("createdAt", -1)
            .limit(n_exchanges)
        )
        docs.reverse()  # oldest first
        messages = []
        for d in docs:
            content = d.get("content", "")
            if not content.startswith("Q: ") or "\nA: " not in content:
                continue
            question, answer = content[3:].split("\nA: ", 1)
            messages.append({"role": "user", "content": question})
            messages.append({"role": "assistant", "content": answer})
        return messages[-limit:]
    except Exception as e:
        print(f"[rag] get_session_history failed: {e}")
        return []


# ── Storage (runs once per request, after the final answer) ─────────────────
def store_chat_exchange(session_id: str, question: str, answer: str, embed_client: "genai.Client") -> None:
    """Fire-and-forget: embeds and stores one Q&A exchange for future
    retrieval. Swallows all errors — must never affect the chat response."""
    try:
        content = f"Q: {question}\nA: {answer}"
        vector = embed_text(content, embed_client)
        if vector is None:
            return
        _knowledge_collection().insert_one({
            "content": content,
            "embedding": vector,
            "source": "chat",
            "sessionId": session_id,
            "createdAt": datetime.now(timezone.utc),
        })
    except Exception as e:
        print(f"[rag] store_chat_exchange failed: {e}")
