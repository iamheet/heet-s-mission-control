import { trackVisit, trackEvent } from "./tracking.server";

const SESSION_KEY = "jarvis_session_id";

/**
 * One ID per browser tab session (sessionStorage, not localStorage) — good
 * enough to group a visitor's page views and clicks without persisting
 * identity across visits.
 */
export function getSessionId(): string {
  if (typeof window === "undefined") return "server";
  try {
    let id = window.sessionStorage.getItem(SESSION_KEY);
    if (!id) {
      id = crypto.randomUUID();
      window.sessionStorage.setItem(SESSION_KEY, id);
    }
    return id;
  } catch {
    // sessionStorage unavailable (private mode, etc.) — fall back to an
    // in-memory id that's at least stable for this page's lifetime.
    return "no-storage";
  }
}

/** Fire-and-forget: tracking must never block or break the UI. */
export function trackPageView(path: string): void {
  if (typeof window === "undefined") return;
  trackVisit({ data: { sessionId: getSessionId(), path, referrer: document.referrer } }).catch(() => {});
}

export function trackClick(label: string, path?: string, detail?: string): void {
  if (typeof window === "undefined") return;
  trackEvent({ data: { sessionId: getSessionId(), type: "click", label, path, detail } }).catch(() => {});
}
