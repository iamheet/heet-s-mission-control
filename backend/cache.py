"""In-memory exact + semantic answer cache for the Ollama-primary chat path.

Scope deliberately narrow: only ever populated for queries classified as
`cacheable` in engine.py (no tool call involved) — navigation, live metrics,
GitHub lookups, and web search answers are time-sensitive/dynamic and must
never be served stale, so engine.py never calls set_* for them.

In-memory only (no SQLite/Redis) — simplest option explicitly allowed by
the spec. Limitation: cache is empty again after a backend restart.
"""
import os
import time
import hashlib
import threading

CACHE_ENABLED          = os.getenv("CACHE_ENABLED", "true").lower() == "true"
SEMANTIC_CACHE_ENABLED = os.getenv("SEMANTIC_CACHE_ENABLED", "true").lower() == "true"
EXACT_CACHE_TTL        = int(os.getenv("EXACT_CACHE_TTL_SECONDS", "3600"))
SEMANTIC_CACHE_TTL     = int(os.getenv("SEMANTIC_CACHE_TTL_SECONDS", "3600"))
SEMANTIC_THRESHOLD     = float(os.getenv("SEMANTIC_CACHE_THRESHOLD", "0.92"))
SEMANTIC_CACHE_MAX     = int(os.getenv("SEMANTIC_CACHE_MAX_ENTRIES", "500"))  # simple cap, oldest evicted first

_lock = threading.Lock()
_exact_store: dict[str, tuple[str, list, float]] = {}       # hash -> (answer, followups, expiry)
_semantic_store: list[dict] = []                             # [{embedding, answer, followups, expiry}]
_stats = {"exact_hits": 0, "semantic_hits": 0, "misses": 0, "sets": 0}


def _normalize(q: str) -> str:
    return " ".join(q.lower().strip().split())


def _hash(q: str) -> str:
    return hashlib.sha256(_normalize(q).encode("utf-8")).hexdigest()


def _cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def get_exact(question: str):
    """Returns (answer, followups) or None. Expired entries are evicted lazily."""
    if not CACHE_ENABLED:
        return None
    key = _hash(question)
    now = time.time()
    with _lock:
        entry = _exact_store.get(key)
        if entry is None:
            return None
        if entry[2] <= now:
            del _exact_store[key]
            return None
        _stats["exact_hits"] += 1
        return entry[0], entry[1]


def get_semantic(embedding) -> tuple[str, list] | None:
    """Returns (answer, followups) for the closest cached question above
    SEMANTIC_THRESHOLD, or None. embedding=None (embed call failed) → None."""
    if not SEMANTIC_CACHE_ENABLED or embedding is None:
        return None
    now = time.time()
    with _lock:
        alive = [e for e in _semantic_store if e["expiry"] > now]
        if len(alive) != len(_semantic_store):
            _semantic_store[:] = alive
        best, best_score = None, 0.0
        for e in _semantic_store:
            score = _cosine(embedding, e["embedding"])
            if score > best_score:
                best, best_score = e, score
    if best is not None and best_score >= SEMANTIC_THRESHOLD:
        with _lock:
            _stats["semantic_hits"] += 1
        return best["answer"], best["followups"]
    return None


def record_miss():
    with _lock:
        _stats["misses"] += 1


def set_exact(question: str, answer: str, followups: list) -> None:
    if not CACHE_ENABLED or not answer:
        return
    key = _hash(question)
    with _lock:
        _exact_store[key] = (answer, followups, time.time() + EXACT_CACHE_TTL)
        _stats["sets"] += 1


def set_semantic(embedding, answer: str, followups: list) -> None:
    if not SEMANTIC_CACHE_ENABLED or embedding is None or not answer:
        return
    with _lock:
        if len(_semantic_store) >= SEMANTIC_CACHE_MAX:
            _semantic_store.pop(0)
        _semantic_store.append({
            "embedding": embedding,
            "answer": answer,
            "followups": followups,
            "expiry": time.time() + SEMANTIC_CACHE_TTL,
        })


def stats() -> dict:
    with _lock:
        total = _stats["exact_hits"] + _stats["semantic_hits"] + _stats["misses"]
        hit_rate = (_stats["exact_hits"] + _stats["semantic_hits"]) / total if total else 0.0
        return {
            **_stats,
            "total_lookups": total,
            "hit_rate": round(hit_rate, 3),
            "exact_entries": len(_exact_store),
            "semantic_entries": len(_semantic_store),
            "enabled": CACHE_ENABLED,
            "semantic_enabled": SEMANTIC_CACHE_ENABLED,
        }
