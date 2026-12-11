"""
Unit tests for cache.py's exact + semantic answer cache. Pure logic, no
network calls, no Ollama/Mongo required.

Run: pytest backend/tests/test_cache.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
import cache


@pytest.fixture(autouse=True)
def clean_cache():
    """Each test gets an empty cache and default TTL/threshold."""
    cache._exact_store.clear()
    cache._semantic_store.clear()
    for k in cache._stats:
        cache._stats[k] = 0
    cache.EXACT_CACHE_TTL = 3600
    cache.SEMANTIC_CACHE_TTL = 3600
    cache.SEMANTIC_THRESHOLD = 0.92
    yield


def test_exact_cache_normalizes_whitespace_and_case():
    cache.set_exact("What Skills does HEET have?  ", "answer-A", ["f1", "f2"])
    assert cache.get_exact("  what skills does heet have?") == ("answer-A", ["f1", "f2"])


def test_exact_cache_miss_for_different_question():
    cache.set_exact("question one", "answer", [])
    assert cache.get_exact("a completely different question") is None


def test_exact_cache_ttl_expiry():
    cache.EXACT_CACHE_TTL = 0
    cache.set_exact("ttl question", "answer-C", [])
    time.sleep(0.01)
    assert cache.get_exact("ttl question") is None


def test_semantic_cache_identical_vector_hits():
    cache.set_semantic([1.0, 0.0, 0.0], "answer-B", ["f3"])
    assert cache.get_semantic([1.0, 0.0, 0.0]) == ("answer-B", ["f3"])


def test_semantic_cache_orthogonal_vector_misses():
    cache.set_semantic([1.0, 0.0, 0.0], "answer-B", [])
    assert cache.get_semantic([0.0, 1.0, 0.0]) is None


def test_semantic_cache_near_vector_above_threshold_hits():
    cache.set_semantic([1.0, 0.0, 0.0], "answer-B", [])
    assert cache.get_semantic([0.97, 0.03, 0.0]) is not None


def test_semantic_cache_below_threshold_misses():
    cache.set_semantic([1.0, 0.0, 0.0], "answer-B", [])
    assert cache.get_semantic([0.5, 0.5, 0.0]) is None


def test_semantic_cache_none_embedding_is_safe_noop():
    assert cache.get_semantic(None) is None
    cache.set_semantic(None, "answer", [])  # must not raise
    assert cache.stats()["semantic_entries"] == 0


def test_disabled_cache_never_hits():
    cache.CACHE_ENABLED = False
    try:
        cache.set_exact("q", "a", [])
        assert cache.get_exact("q") is None
    finally:
        cache.CACHE_ENABLED = True


def test_stats_hit_rate_computation():
    cache.set_exact("q1", "a1", [])
    cache.get_exact("q1")   # hit
    cache.get_exact("q2")   # miss (no .record_miss() call needed to exist in store)
    stats = cache.stats()
    assert stats["exact_hits"] == 1
    assert stats["exact_entries"] == 1
