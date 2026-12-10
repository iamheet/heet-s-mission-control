import os

import httpx
from google.genai import types as genai_types

# ── Valid navigation targets (mirrors NAV_ITEMS in src/components/mc/TopBar.tsx) ──
VALID_SCREENS = {"mission", "infra", "projects", "operator", "terminal"}

# Prometheus queries — kept identical to src/lib/metrics.api.ts's QUERIES so
# what Jarvis says out loud never disagrees with the on-screen widget.
PROMETHEUS_QUERIES = {
    "cpu": '100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)',
    "memory": "(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) * 100",
    "disk": '100 - (node_filesystem_avail_bytes{mountpoint="/",fstype!="tmpfs"} / node_filesystem_size_bytes{mountpoint="/",fstype!="tmpfs"} * 100)',
    "networkRxBytesPerSec": 'sum(rate(node_network_receive_bytes_total{device!="lo"}[5m]))',
    "containerCount": "count(container_last_seen)",
    "uptimeSeconds": "node_time_seconds - node_boot_time_seconds",
    "podCount": 'count(container_last_seen{container!="POD",container!=""})',
}


def _safe(fn):
    """Wraps a tool function so it returns {"error": ...} instead of raising
    — a Tavily timeout or unreachable Prometheus must never crash the loop."""
    def wrapped(**kwargs):
        try:
            return fn(**kwargs)
        except Exception as e:
            return {"error": str(e)}
    return wrapped


@_safe
def web_search(query: str) -> dict:
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return {"error": "web search is not configured"}

    resp = httpx.post(
        "https://api.tavily.com/search",
        json={"api_key": api_key, "query": query, "max_results": 5},
        timeout=8.0,
    )
    resp.raise_for_status()
    data = resp.json()
    results = [
        {"title": r.get("title"), "url": r.get("url"), "content": r.get("content")}
        for r in data.get("results", [])
    ]
    return {"results": results}


@_safe
def get_live_cluster_metrics() -> dict:
    base_url = os.getenv("PROMETHEUS_URL", "http://prometheus-svc:9090")
    metrics: dict = {}
    with httpx.Client(timeout=5.0) as client:
        for key, promql in PROMETHEUS_QUERIES.items():
            try:
                resp = client.get(f"{base_url}/api/v1/query", params={"query": promql})
                resp.raise_for_status()
                data = resp.json()
                result = data.get("data", {}).get("result", [])
                metrics[key] = round(float(result[0]["value"][1]), 2) if result else None
            except Exception:
                metrics[key] = None

    if all(v is None for v in metrics.values()):
        return {"error": "Prometheus unreachable"}
    return metrics


@_safe
def navigate_screen(screen: str, scroll_to: str | None = None) -> dict:
    if screen not in VALID_SCREENS:
        return {"error": f"'{screen}' is not a valid screen. Valid: {sorted(VALID_SCREENS)}"}
    # Pure passthrough — the backend can't navigate anything itself. engine.py
    # turns this into a {"type":"action",...} event for the frontend to apply.
    return {"ok": True, "screen": screen, "scroll_to": scroll_to}


GITHUB_USER = "iamheet"


@_safe
def github_lookup(repo_name: str | None = None) -> dict:
    """No auth needed — all repos are public and GitHub's unauthenticated
    rate limit (~60/hr) is plenty for this traffic level."""
    if not repo_name:
        resp = httpx.get(
            f"https://api.github.com/users/{GITHUB_USER}/repos",
            params={"per_page": 100, "sort": "updated"},
            timeout=8.0,
        )
        resp.raise_for_status()
        names = [r["name"] for r in resp.json() if not r["fork"]]
        return {"repos": names}

    repo_resp = httpx.get(f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}", timeout=8.0)
    if repo_resp.status_code == 404:
        return {"error": f"No repo named '{repo_name}' found under github.com/{GITHUB_USER}"}
    repo_resp.raise_for_status()
    repo_data = repo_resp.json()

    readme_excerpt = ""
    try:
        readme_resp = httpx.get(
            f"https://api.github.com/repos/{GITHUB_USER}/{repo_name}/readme",
            headers={"Accept": "application/vnd.github.raw"},
            timeout=8.0,
        )
        if readme_resp.status_code == 200:
            readme_excerpt = readme_resp.text[:3000]
    except Exception:
        pass

    return {
        "name": repo_data.get("name"),
        "description": repo_data.get("description"),
        "language": repo_data.get("language"),
        "readme_excerpt": readme_excerpt or "(no README)",
    }


@_safe
def notify_heet(reason: str) -> dict:
    api_key = os.getenv("RESEND_API_KEY")
    to = os.getenv("ALERT_EMAIL_TO")
    if not api_key or not to:
        return {"error": "alerts are not configured"}

    from_addr = os.getenv("ALERT_EMAIL_FROM", "Jarvis Tracking <onboarding@resend.dev>")
    resp = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "from": from_addr,
            "to": [to],
            "subject": "Jarvis flagged a visitor",
            "html": f"<h2>Jarvis flagged a visitor</h2><p>{reason}</p>",
        },
        timeout=8.0,
    )
    resp.raise_for_status()
    return {"ok": True}


TOOL_FUNCTIONS = {
    "web_search": web_search,
    "get_live_cluster_metrics": get_live_cluster_metrics,
    "navigate_screen": navigate_screen,
    "notify_heet": notify_heet,
    "github_lookup": github_lookup,
}

TOOLS = genai_types.Tool(function_declarations=[
    genai_types.FunctionDeclaration(
        name="web_search",
        description="Search the web for current information. Use only for questions that need up-to-date facts (e.g. latest version of a technology, a recruiter's company) and that are within scope (Heet's background, his tech stack, closely related dev/cloud topics).",
        parameters_json_schema={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The search query"}},
            "required": ["query"],
        },
    ),
    genai_types.FunctionDeclaration(
        name="get_live_cluster_metrics",
        description="Get real-time CPU, memory, disk, network, container, and uptime metrics for the live infrastructure cluster. Use this instead of guessing when asked about current system health/load.",
        parameters_json_schema={"type": "object", "properties": {}},
    ),
    genai_types.FunctionDeclaration(
        name="navigate_screen",
        description="Move the visitor to a different screen of the portfolio. Valid screens: mission (dashboard/overview), infra (infrastructure/Kubernetes), projects (production systems/history), operator (tech stack/profile), terminal (contact/terminal). Use when the visitor asks to see or go to a section.",
        parameters_json_schema={
            "type": "object",
            "properties": {
                "screen": {"type": "string", "enum": sorted(VALID_SCREENS)},
                "scroll_to": {"type": "string", "description": "Optional element id to scroll to within the screen"},
            },
            "required": ["screen"],
        },
    ),
    genai_types.FunctionDeclaration(
        name="github_lookup",
        description="Look up one of Heet's real GitHub repositories (github.com/iamheet) for its description, primary language, and README content. Call with no repo_name to list all his public repo names first; call with a specific repo_name to get that project's actual details. Use this whenever asked about a specific project not already covered, instead of guessing.",
        parameters_json_schema={
            "type": "object",
            "properties": {
                "repo_name": {"type": "string", "description": "Exact repo name, e.g. 'Grand-Luxury-Hotels'. Omit to list all repos."},
            },
        },
    ),
    genai_types.FunctionDeclaration(
        name="notify_heet",
        description="Send Heet an email alert when a visitor's conversation signals strong genuine interest (e.g. a recruiter asking detailed, specific questions about hiring him). Use sparingly, not for casual browsing.",
        parameters_json_schema={
            "type": "object",
            "properties": {"reason": {"type": "string", "description": "Brief reason this visitor seems worth flagging"}},
            "required": ["reason"],
        },
    ),
])
