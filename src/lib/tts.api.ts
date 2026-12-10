import { createServerFn } from "@tanstack/react-start";

/**
 * Server-side ElevenLabs proxy.
 *
 * The xi-api-keys live ONLY in server env vars and never leave this process.
 * The client sends text (TTS) or audio (STT) and receives audio/transcript back.
 * Key rotation + cooldown, previously in the browser, now runs here.
 */

const DEFAULT_VOICE_ID = "pNInz6obpgDQGcFmaJgB"; // Adam (ElevenLabs preset)
const MAX_TTS_CHARS = 900;
const MAX_STT_BYTES = 4 * 1024 * 1024; // 4 MB of audio per request
const COOLDOWN_MS = 15 * 60 * 1000;

// key -> timestamp of last failure (quota/auth), skipped until cooldown expires
const failedKeys = new Map<string, number>();

// Global token bucket so a scripted client can't burn the whole quota.
const BUCKET_CAPACITY = 30;
const REFILL_PER_SEC = 0.5; // 30 requests burst, ~30/min sustained
let bucketTokens = BUCKET_CAPACITY;
let bucketLastRefill = Date.now();

function takeToken(): boolean {
  const now = Date.now();
  bucketTokens = Math.min(BUCKET_CAPACITY, bucketTokens + ((now - bucketLastRefill) / 1000) * REFILL_PER_SEC);
  bucketLastRefill = now;
  if (bucketTokens < 1) return false;
  bucketTokens -= 1;
  return true;
}

function getServerKeys(): string[] {
  const env = process.env;
  return [
    env.ELEVENLABS_TTS_KEY_1, env.ELEVENLABS_TTS_KEY_2, env.ELEVENLABS_TTS_KEY_3,
    env.ELEVENLABS_TTS_KEY_4, env.ELEVENLABS_TTS_KEY_5, env.ELEVENLABS_TTS_KEY_6,
    env.ELEVENLABS_TTS_KEY_7, env.ELEVENLABS_TTS_KEY_8, env.ELEVENLABS_TTS_KEY_9,
    env.ELEVENLABS_TTS_KEY_10,
  ].filter(Boolean) as string[];
}

function availableKeys(all: string[]): string[] {
  const now = Date.now();
  return all.filter((k) => {
    const failedAt = failedKeys.get(k);
    if (!failedAt) return true;
    if (now - failedAt > COOLDOWN_MS) {
      failedKeys.delete(k);
      return true;
    }
    return false;
  });
}

/**
 * Text-to-speech. Returns base64-encoded mp3 audio.
 */
export const ttsSynthesize = createServerFn({ method: "POST" })
  .inputValidator((input: { text: string }) => {
    if (!input || typeof input.text !== "string" || !input.text.trim()) {
      throw new Error("text is required");
    }
    if (input.text.length > MAX_TTS_CHARS) {
      throw new Error(`text exceeds ${MAX_TTS_CHARS} characters`);
    }
    return { text: input.text };
  })
  .handler(async ({ data }) => {
    if (!takeToken()) throw new Error("TTS rate limit exceeded, try again shortly");

    const allKeys = getServerKeys();
    if (allKeys.length === 0) throw new Error("TTS not configured");

    const keys = availableKeys(allKeys);
    if (keys.length === 0) throw new Error("All TTS keys are cooling down");

    const voiceId = process.env.ELEVENLABS_VOICE_ID || DEFAULT_VOICE_ID;
    let lastError: unknown = null;

    for (const key of keys) {
      try {
        const response = await fetch(
          `https://api.elevenlabs.io/v1/text-to-speech/${voiceId}/stream?output_format=mp3_44100_128`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json", "xi-api-key": key },
            body: JSON.stringify({
              text: data.text,
              model_id: "eleven_flash_v2_5",
              voice_settings: { stability: 0.5, similarity_boost: 0.75 },
            }),
          },
        );
        if (!response.ok) {
          failedKeys.set(key, Date.now());
          lastError = new Error(`ElevenLabs TTS returned ${response.status}`);
          continue;
        }
        const buf = Buffer.from(await response.arrayBuffer());
        return { audioB64: buf.toString("base64") };
      } catch (err) {
        failedKeys.set(key, Date.now());
        lastError = err;
      }
    }
    throw lastError instanceof Error ? lastError : new Error("All TTS keys failed");
  });

/**
 * Speech-to-text fallback. Accepts base64 audio, returns the transcript.
 */
export const sttTranscribe = createServerFn({ method: "POST" })
  .inputValidator((input: { audioB64: string; mimeType?: string }) => {
    if (!input || typeof input.audioB64 !== "string" || !input.audioB64) {
      throw new Error("audioB64 is required");
    }
    // base64 inflates by ~4/3
    if (input.audioB64.length > (MAX_STT_BYTES * 4) / 3) {
      throw new Error("audio too large");
    }
    return { audioB64: input.audioB64, mimeType: input.mimeType || "audio/webm" };
  })
  .handler(async ({ data }) => {
    if (!takeToken()) throw new Error("STT rate limit exceeded, try again shortly");

    const sttKey = process.env.ELEVENLABS_STT_KEY;
    if (!sttKey) throw new Error("STT not configured");

    const bytes = Buffer.from(data.audioB64, "base64");
    const formData = new FormData();
    formData.append("file", new Blob([new Uint8Array(bytes)], { type: data.mimeType }), "audio.webm");
    formData.append("model_id", "scribe_v1");

    const res = await fetch("https://api.elevenlabs.io/v1/speech-to-text", {
      method: "POST",
      headers: { "xi-api-key": sttKey },
      body: formData,
    });
    if (!res.ok) throw new Error(`ElevenLabs STT returned ${res.status}`);
    const json = (await res.json()) as { text?: string };
    return { text: json.text ?? "" };
  });
