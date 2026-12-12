import { createServerFn } from "@tanstack/react-start";
import { getRequestHeader, getRequestIP } from "@tanstack/react-start/server";
import { getDb } from "./mongo.server";
import { lookupIp } from "./geoip.server";
import { sendAlertEmail, formatAlertTime } from "./alerts.server";

// Click labels significant enough to page you immediately (vs. just logging).
const NOTABLE_EVENTS = new Set([
  "resume_download",
  "contact_resume",
  "contact_email",
  "contact_phone",
  "contact_linkedin",
  "contact_github",
  "jarvis_open",
  "briefing_open",
  "recruiter_brief_started",
  "jarvis_sustained_engagement",
]);

function getVisitorIp(): string {
  return getRequestIP({ xForwardedFor: true }) || "unknown";
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
}

export const trackVisit = createServerFn({ method: "POST" })
  .inputValidator((input: { sessionId: string; path: string; referrer?: string }) => {
    if (!input || typeof input.sessionId !== "string" || !input.sessionId) {
      throw new Error("sessionId is required");
    }
    return {
      sessionId: input.sessionId.slice(0, 100),
      path: typeof input.path === "string" ? input.path.slice(0, 200) : "mission",
      referrer: typeof input.referrer === "string" ? input.referrer.slice(0, 500) : "",
    };
  })
  .handler(async ({ data }) => {
    try {
      const ip = getVisitorIp();
      const userAgent = getRequestHeader("user-agent") || "unknown";
      const now = new Date();

      const db = await getDb();
      const visits = db.collection("visits");
      const events = db.collection("events");

      const existing = await visits.findOne({ sessionId: data.sessionId });
      const geo = await lookupIp(ip);

      if (existing) {
        await visits.updateOne(
          { sessionId: data.sessionId },
          {
            $set: { lastSeenAt: now },
            $inc: { pageViewCount: 1 },
            $addToSet: { pagesViewed: data.path },
          },
        );
      } else {
        await visits.insertOne({
          sessionId: data.sessionId,
          ...geo,
          userAgent,
          referrer: data.referrer,
          firstSeenAt: now,
          lastSeenAt: now,
          pageViewCount: 1,
          pagesViewed: [data.path],
        });
      }

      await events.insertOne({
        sessionId: data.sessionId,
        type: "pageview",
        label: data.path,
        createdAt: now,
      });

      if (!existing) {
        const location = [geo.city, geo.region, geo.country].filter(Boolean).join(", ") || "Unknown location";
        await sendAlertEmail(
          `New visitor on iamheet.in — ${location}`,
          `
            <h2>New visitor</h2>
            <p><b>Time:</b> ${formatAlertTime(now)}</p>
            <p><b>IP:</b> ${escapeHtml(ip)}</p>
            <p><b>ISP:</b> ${escapeHtml(geo.isp || "Unknown")}${geo.org ? ` (${escapeHtml(geo.org)})` : ""}</p>
            <p><b>Location:</b> ${escapeHtml(location)}</p>
            <p><b>Entry page:</b> ${escapeHtml(data.path)}</p>
            <p><b>Referrer:</b> ${escapeHtml(data.referrer || "direct")}</p>
            <p><b>User agent:</b> ${escapeHtml(userAgent)}</p>
          `,
        );
      }
    } catch (err) {
      // Tracking must never break the site for the visitor.
      console.error("[tracking] trackVisit failed:", err);
    }
    return { ok: true };
  });

export const trackEvent = createServerFn({ method: "POST" })
  .inputValidator((input: { sessionId: string; type: string; label: string; path?: string; detail?: string }) => {
    if (!input || typeof input.sessionId !== "string" || !input.sessionId) {
      throw new Error("sessionId is required");
    }
    if (typeof input.label !== "string" || !input.label) {
      throw new Error("label is required");
    }
    return {
      sessionId: input.sessionId.slice(0, 100),
      type: typeof input.type === "string" ? input.type.slice(0, 50) : "click",
      label: input.label.slice(0, 100),
      path: typeof input.path === "string" ? input.path.slice(0, 200) : "",
      detail: typeof input.detail === "string" ? input.detail.slice(0, 300) : "",
    };
  })
  .handler(async ({ data }) => {
    try {
      const now = new Date();
      const db = await getDb();
      await db.collection("events").insertOne({
        sessionId: data.sessionId,
        type: data.type,
        label: data.label,
        path: data.path,
        detail: data.detail,
        createdAt: now,
      });

      if (NOTABLE_EVENTS.has(data.label)) {
        const ip = getVisitorIp();
        const visit = await db.collection("visits").findOne({ sessionId: data.sessionId });
        const location = visit ? [visit.city, visit.region, visit.country].filter(Boolean).join(", ") : "Unknown";
        await sendAlertEmail(
          `Visitor interaction: ${data.label}`,
          `
            <h2>Visitor interaction</h2>
            <p><b>Action:</b> ${escapeHtml(data.label)}</p>
            <p><b>Time:</b> ${formatAlertTime(now)}</p>
            <p><b>IP:</b> ${escapeHtml(ip)}</p>
            <p><b>Location:</b> ${escapeHtml(location)}</p>
            <p><b>ISP:</b> ${escapeHtml(visit?.isp || "Unknown")}</p>
            <p><b>Page:</b> ${escapeHtml(data.path || "unknown")}</p>
            ${data.detail ? `<p><b>Detail:</b> ${escapeHtml(data.detail)}</p>` : ""}
          `,
        );
      }
    } catch (err) {
      console.error("[tracking] trackEvent failed:", err);
    }
    return { ok: true };
  });
