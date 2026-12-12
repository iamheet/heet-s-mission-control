/**
 * Formats a Date for alert emails in Heet's local time (IST) instead of raw
 * UTC ISO, with the timezone spelled out so it's unambiguous at a glance.
 */
export function formatAlertTime(date: Date): string {
  const formatted = new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
  return `${formatted} IST`;
}

/**
 * Sends visitor alert emails via the Resend REST API (plain fetch — no SDK
 * needed for this volume). Silently no-ops if RESEND_API_KEY isn't set yet,
 * so tracking keeps working (and just skips alerting) before it's configured.
 */
export async function sendAlertEmail(subject: string, html: string): Promise<void> {
  const apiKey = process.env.RESEND_API_KEY;
  const to = process.env.ALERT_EMAIL_TO;
  if (!apiKey || !to) return;

  const from = process.env.ALERT_EMAIL_FROM || "Jarvis Tracking <onboarding@resend.dev>";

  try {
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({ from, to: [to], subject, html }),
    });
    if (!res.ok) {
      console.error("[alerts] Resend send failed:", res.status, await res.text());
    }
  } catch (err) {
    console.error("[alerts] Resend send error:", err);
  }
}
