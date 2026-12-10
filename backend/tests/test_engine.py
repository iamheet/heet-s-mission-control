"""
Unit tests for JarvisEngine's bounded tool-calling loop. No real network
calls: Gemini keys are blanked out before import (so the singleton's
key-validation ping never fires) and the Gemini client passed into
_agent_loop is always a hand-built mock — generate_content() is scripted to
return hand-built GenerateContentResponse-shaped objects, per the build
plan's verification approach.

Run: pytest backend/tests/test_engine.py
"""
import os
import sys
from types import SimpleNamespace

# Must happen before `import engine` — python-dotenv's load_dotenv() (called
# at engine-module import time) does NOT override already-set env vars, so
# blanking these first keeps JarvisEngine.__init__ from making a real
# Gemini key-validation call or a real Ollama connection attempt.
os.environ["GEMINI_API_KEY_1"] = ""
os.environ["GEMINI_API_KEY_2"] = ""
os.environ["OLLAMA_HOST"] = "http://127.0.0.1:1"  # nothing listens here — fails fast
os.environ["MONGODB_URI"] = ""
os.environ["TAVILY_API_KEY"] = ""

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from google.genai import types as genai_types

import engine as engine_module
import tools as tools_module


@pytest.fixture
def jarvis():
    return engine_module.JarvisEngine()


def fake_response(function_calls=None, text=""):
    """Builds a minimal stand-in for GenerateContentResponse with only the
    attributes _agent_loop actually reads: .function_calls, .text,
    .candidates[0].content."""
    calls = function_calls or []
    content = genai_types.Content(
        role="model",
        parts=[genai_types.Part.from_function_call(name=c.name, args=c.args) for c in calls]
        if calls else [genai_types.Part(text=text)],
    )
    return SimpleNamespace(function_calls=calls, text=text, candidates=[SimpleNamespace(content=content)])


class FakeClient:
    """Scripted stand-in for genai.Client — .models.generate_content()
    returns the next response in `responses`, one per call."""
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0
        self.models = SimpleNamespace(generate_content=self._generate_content)

    def _generate_content(self, **kwargs):
        resp = self._responses[min(self.calls, len(self._responses) - 1)]
        self.calls += 1
        return resp


def run_loop(jarvis, client, user_input="test question", tool_budget=None):
    events = list(jarvis._agent_loop(client, user_input, "system prompt", tool_budget))
    terminal = events[-1]
    actions = [e for e in events if e["type"] == "action"]
    return terminal, actions


def test_immediate_text_no_tool_call(jarvis):
    client = FakeClient([fake_response(text="Heet is a DevOps engineer.")])
    terminal, actions = run_loop(jarvis, client)
    assert terminal == {"type": "_final", "text": "Heet is a DevOps engineer."}
    assert actions == []
    assert client.calls == 1


def test_tool_call_then_final_text(jarvis, monkeypatch):
    called_with = {}

    def fake_navigate(screen, scroll_to=None):
        called_with["screen"] = screen
        called_with["scroll_to"] = scroll_to
        return {"ok": True, "screen": screen, "scroll_to": scroll_to}

    monkeypatch.setitem(engine_module.TOOL_FUNCTIONS, "navigate_screen", fake_navigate)

    nav_call = genai_types.FunctionCall(name="navigate_screen", args={"screen": "infra", "scroll_to": "k8s"})
    client = FakeClient([
        fake_response(function_calls=[nav_call]),
        fake_response(text="Taking you to Infrastructure now."),
    ])

    terminal, actions = run_loop(jarvis, client)

    assert called_with == {"screen": "infra", "scroll_to": "k8s"}
    assert actions == [{"type": "action", "action": "navigate", "screen": "infra", "scrollTo": "k8s"}]
    assert terminal == {"type": "_final", "text": "Taking you to Infrastructure now."}
    assert client.calls == 2


def test_tool_raises_feeds_back_error_and_recovers(jarvis, monkeypatch):
    def failing_tool(query):
        raise RuntimeError("Tavily timed out")

    # web_search as registered is already wrapped to catch exceptions
    # (tools._safe) — verify that contract holds even if a tool misbehaves
    # by swapping in a function that bypasses the wrapper.
    monkeypatch.setitem(engine_module.TOOL_FUNCTIONS, "web_search", failing_tool)

    search_call = genai_types.FunctionCall(name="web_search", args={"query": "kubernetes 1.32"})
    client = FakeClient([
        fake_response(function_calls=[search_call]),
        fake_response(text="I couldn't search just now, but here's what I know."),
    ])

    terminal, _ = run_loop(jarvis, client)

    # The loop must not crash on a tool exception that escapes the tool's
    # own wrapper — it should still reach a final answer.
    assert terminal == {"type": "_final", "text": "I couldn't search just now, but here's what I know."}
    assert client.calls == 2


def test_budgeted_tool_denied_feeds_back_quota_error(jarvis):
    search_call = genai_types.FunctionCall(name="web_search", args={"query": "x"})
    client = FakeClient([
        fake_response(function_calls=[search_call]),
        fake_response(text="Answering without a fresh search."),
    ])

    denied = []

    def tool_budget(tool_name):
        denied.append(tool_name)
        return False  # quota exhausted

    terminal, _ = run_loop(jarvis, client, tool_budget=tool_budget)

    assert denied == ["web_search"]
    assert terminal == {"type": "_final", "text": "Answering without a fresh search."}


def test_iteration_cap_exhausted_without_final_answer(jarvis):
    # Every turn (including the "forced text" final one) keeps requesting a
    # tool — simulates a model ignoring tool_config=NONE. The loop must still
    # terminate, not spin forever.
    nav_call = genai_types.FunctionCall(name="navigate_screen", args={"screen": "mission"})
    client = FakeClient([fake_response(function_calls=[nav_call])] * engine_module.MAX_TOOL_ITERATIONS)

    terminal, _ = run_loop(jarvis, client)

    assert terminal["type"] == "_error"
    assert client.calls == engine_module.MAX_TOOL_ITERATIONS
