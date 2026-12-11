import json
import os
import threading
import time
from collections import defaultdict
from datetime import date

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, field_validator
from engine import (
    jarvis_engine, MODEL_SMART, GEMINI_MODEL, NEMOTRON_MODEL,
    OLLAMA_KEEP_ALIVE, OLLAMA_NUM_CTX,
    OLLAMA_HISTORY_LIMIT, OLLAMA_MAX_CONCURRENT, BACKGROUND_PREGEN_ENABLED,
)
import cache

load_dotenv_done = True  # already handled in engine.py

# ── Config ────────────────────────────────────────────────────────────────────
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
RATE_LIMIT_RPM  = int(os.getenv("RATE_LIMIT_RPM", "30"))   # requests per minute per IP
SEARCH_DAILY_CAP = int(os.getenv("SEARCH_DAILY_CAP", "20"))  # per-IP-per-day, per budgeted tool
MAX_INPUT_LEN   = 500

# ── Rate limiter (in-memory, per IP) ─────────────────────────────────────────
# Starlette runs sync generators via iterate_in_threadpool, so concurrent
# requests genuinely execute on separate threads — this store needs a lock
# (pre-existing gap, fixed here while touching this file).
_rate_lock = threading.Lock()
_rate_store: dict[str, list[float]] = defaultdict(list)


def is_rate_limited(ip: str) -> bool:
    now = time.time()
    window = 60.0
    with _rate_lock:
        timestamps = [t for t in _rate_store[ip] if now - t < window]
        if len(timestamps) >= RATE_LIMIT_RPM:
            _rate_store[ip] = timestamps
            return True
        timestamps.append(now)
        _rate_store[ip] = timestamps
        return False


# ── Per-(ip, tool_name)-per-day budget — separate from the general rate
# limit above. Protects paid/metered tools (web search, visitor-alert email)
# from being drained by one abusive visitor, independent of normal chat
# throughput. Resets implicitly by bucketing on the UTC date.
_budget_lock = threading.Lock()
_budget_store: dict[tuple[str, str, date], int] = defaultdict(int)


def make_tool_budget(ip: str):
    def _consume(tool_name: str) -> bool:
        today = date.today()
        key = (ip, tool_name, today)
        with _budget_lock:
            if _budget_store[key] >= SEARCH_DAILY_CAP:
                return False
            _budget_store[key] += 1
            return True
    return _consume


# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Jarvis Mission Control Backend",
    description="Python backend for Jarvis AI assistant",
    docs_url=None,   # disable Swagger in production
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# ── Request model ─────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    session_id: str = "unknown"

    @field_validator("message")
    @classmethod
    def validate_message(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message cannot be empty.")
        if len(v) > MAX_INPUT_LEN:
            raise ValueError(f"Message too long. Max {MAX_INPUT_LEN} characters.")
        return v

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, v: str) -> str:
        return (v or "unknown")[:100]

# ── Routes ────────────────────────────────────────────────────────────────────
@app.post("/chat")
async def chat_endpoint(request: Request, body: ChatRequest):
    ip = request.client.host if request.client else "unknown"

    if is_rate_limited(ip):
        raise HTTPException(status_code=429, detail="Too many requests. Please slow down.")

    tool_budget = make_tool_budget(ip)

    def generate_response():
        try:
            for event in jarvis_engine.generate_stream(body.message, session_id=body.session_id, tool_budget=tool_budget):
                yield json.dumps(event) + "\n"
        except Exception as e:
            print(f"[!] Stream error: {e}")
            yield json.dumps({"type": "error", "message": "internal error"}) + "\n"
            yield json.dumps({"type": "done"}) + "\n"

    return StreamingResponse(generate_response(), media_type="application/x-ndjson")


@app.get("/status")
async def get_status():
    return {
        "status": "active",
        "engine": "nemotron-primary",
        "primary_provider": "Nemotron (NVIDIA-hosted)",
        "primary_model": NEMOTRON_MODEL,
        "escalation_provider": "Gemini (tool-calling queries, or Nemotron failure)",
        "escalation_model": GEMINI_MODEL,
        "last_resort_provider": "Ollama (local)",
        "last_resort_model": MODEL_SMART,
        "gemini_keys_loaded": len([
            k for k in [os.getenv("GEMINI_API_KEY_1"), os.getenv("GEMINI_API_KEY_2")]
            if k and k.strip() not in ("", "your_gemini_api_key_here")
        ]),
        "tools": {
            "web_search": bool(os.getenv("TAVILY_API_KEY")),
            "live_metrics": bool(os.getenv("PROMETHEUS_URL")),
            "navigate": True,
            "notify_heet": bool(os.getenv("RESEND_API_KEY") and os.getenv("ALERT_EMAIL_TO")),
        },
        "rag": bool(os.getenv("MONGODB_URI")),
        "ollama_config": {
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "num_ctx": OLLAMA_NUM_CTX,
            "history_limit": OLLAMA_HISTORY_LIMIT,
            "max_concurrent": OLLAMA_MAX_CONCURRENT,
            "background_followup_pregen_enabled": BACKGROUND_PREGEN_ENABLED,
        },
        "cache": cache.stats(),
        "ready": True,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=False,  # never True in production
        workers=1,
    )
