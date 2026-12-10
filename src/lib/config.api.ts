import { createServerFn } from "@tanstack/react-start";

/**
 * Server function that reads environment variables at REQUEST time (not build time).
 * This enables runtime injection of API keys via Docker -e flags.
 *
 * The handler body runs server-only — it is never shipped to the client bundle.
 * It checks both non-prefixed names (Docker convention) and VITE_ prefixed names
 * (dev mode fallback from .env.local).
 */
export const getClientConfig = createServerFn({ method: "GET" }).handler(
  async () => {
    // Use dynamic import to access process in the server context
    const env = typeof process !== "undefined" ? process.env : ({} as Record<string, string | undefined>);

    // SECURITY: never return API keys here — everything in this object is
    // fetched by the browser. ElevenLabs calls are proxied via tts.api.ts,
    // so the client only needs to know whether the features are available.
    return {
      API_URL: env.VITE_API_URL || env.API_URL || "http://localhost:8000",
      TTS_ENABLED: Boolean(env.ELEVENLABS_TTS_KEY_1 || env.ELEVENLABS_TTS_KEY_2) ? "1" : "",
      STT_ENABLED: env.ELEVENLABS_STT_KEY ? "1" : "",
      ELEVENLABS_VOICE_ID: env.ELEVENLABS_VOICE_ID || env.VITE_ELEVENLABS_VOICE_ID || "pNInz6obpgDQGcFmaJgB",
      PROMETHEUS_URL: env.PROMETHEUS_URL || env.VITE_PROMETHEUS_URL || "http://prometheus-svc:9090",
    };
  }
);
