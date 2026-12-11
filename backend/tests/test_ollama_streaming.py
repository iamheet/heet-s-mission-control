"""
Unit tests for JarvisEngine._stream_ollama_lines' FOLLOWUPS-marker stripping.
No real network calls: a fake ollama_client stands in for the real one and
yields hand-built streamed chunks.

Run: pytest backend/tests/test_ollama_streaming.py
"""
import os
import sys

os.environ["GEMINI_API_KEY_1"] = ""
os.environ["GEMINI_API_KEY_2"] = ""
os.environ["OLLAMA_HOST"] = "http://127.0.0.1:1"  # nothing listens here — fails fast
os.environ["MONGODB_URI"] = ""
os.environ["TAVILY_API_KEY"] = ""

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
import engine as engine_module


class _FakeOllamaClient:
    """Yields the given tokens as a fake streamed chat response."""
    def __init__(self, tokens):
        self.tokens = tokens

    def chat(self, model, messages, stream=True, keep_alive=None, options=None):
        def gen():
            for i, tok in enumerate(self.tokens):
                yield {"message": {"content": tok}, "done": i == len(self.tokens) - 1}
        return gen()


@pytest.fixture
def jarvis(monkeypatch):
    je = engine_module.JarvisEngine()
    je.ollama_ready = True  # bypass the real connectivity check for this test
    return je


def _run(jarvis, monkeypatch, tokens):
    monkeypatch.setattr(engine_module, "ollama_client", _FakeOllamaClient(tokens))
    events = list(jarvis._stream_ollama_lines("fake-model", [{"role": "user", "content": "hi"}], "test"))
    text_deltas = [e["delta"] for e in events if e["type"] == "text"]
    completes = [e for e in events if e["type"] == "_complete"]
    errors = [e for e in events if e["type"] == "_error"]
    assert not errors, f"unexpected error events: {errors}"
    assert len(completes) == 1, f"expected exactly one _complete event, got {len(completes)}"
    return "".join(text_deltas), completes[0]


def test_marker_as_single_token_is_stripped(jarvis, monkeypatch):
    reassembled, final = _run(jarvis, monkeypatch, [
        "Heet knows Python and AWS well. ", "He ships things fast.",
        "\n\nFOLLOWUPS: What AWS services? | Does he know Docker? | What is his stack?",
    ])
    assert "FOLLOWUPS:" not in reassembled.upper()
    assert reassembled.strip() == final["text"].strip() == "Heet knows Python and AWS well. He ships things fast."
    assert final["followups"] == ["What AWS services?", "Does he know Docker?", "What is his stack?"]


def test_marker_split_character_by_character_is_still_stripped(jarvis, monkeypatch):
    """Worst case for the trailing-safety-margin logic: the marker arrives
    one character at a time, so it must never leak a partial prefix."""
    marker_line = "\n\nFOLLOWUPS: q1 | q2 | q3"
    reassembled, final = _run(jarvis, monkeypatch, ["Short answer here."] + list(marker_line))
    assert "FOLLOWUPS:" not in reassembled.upper()
    assert reassembled.strip() == final["text"].strip() == "Short answer here."
    assert final["followups"] == ["q1", "q2", "q3"]


def test_missing_marker_falls_back_to_plain_text(jarvis, monkeypatch):
    """The model occasionally forgets the FOLLOWUPS line — must not crash
    or drop the answer, just yield no suggestions."""
    reassembled, final = _run(jarvis, monkeypatch, ["Just a plain answer with no marker at all."])
    assert reassembled.strip() == final["text"].strip() == "Just a plain answer with no marker at all."
    assert final["followups"] == []


def test_ollama_not_ready_yields_error_immediately(monkeypatch):
    je = engine_module.JarvisEngine()
    je.ollama_ready = False
    events = list(je._stream_ollama_lines("fake-model", [{"role": "user", "content": "hi"}], "test"))
    assert events == [{"type": "_error", "message": "ollama not ready"}]
