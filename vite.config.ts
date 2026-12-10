import { defineConfig } from "@lovable.dev/vite-tanstack-config";

export default defineConfig({
  tanstackStart: {
    server: { entry: "server" },
  },
  // Override Nitro preset from the default "cloudflare-module" to "node-server".
  // This makes Nitro emit dist/server/index.mjs — a self-contained Node.js HTTP
  // server that calls listen() and stays alive, instead of exporting a fetch()
  // handler for Edge/Cloudflare Workers (which exits immediately when run with node).
  // Security headers on every response. Mirrored in vercel.json for
  // Vercel-hosted deployments (Nitro routeRules only apply when this
  // Node server serves the traffic). The wrapper's type only declares
  // `preset`/`output`, but it forwards all keys to nitro — hence the cast.
  nitro: {
    preset: "node-server",
    routeRules: {
      "/**": {
        headers: {
          "X-Frame-Options": "DENY",
          "X-Content-Type-Options": "nosniff",
          "Referrer-Policy": "strict-origin-when-cross-origin",
          "Permissions-Policy": "camera=(), geolocation=(), payment=(), usb=()",
          "X-DNS-Prefetch-Control": "on",
          "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
        },
      },
    },
  } as NonNullable<Parameters<typeof defineConfig>[0]>["nitro"],
});
