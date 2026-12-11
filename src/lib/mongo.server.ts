import { MongoClient, type Db } from "mongodb";

/**
 * Cached across HMR reloads (dev) and warm serverless invocations (Vercel)
 * via globalThis — without this, every module reload / invocation would
 * open a fresh connection and eventually exhaust Atlas's connection limit.
 */
const globalForMongo = globalThis as unknown as {
  __mongoClientPromise?: Promise<MongoClient>;
};

// The MongoDB driver keeps background heartbeat/monitoring timers running
// for every pooled connection for as long as the process lives — nothing
// ever clears them on its own. Without an explicit close on shutdown,
// Node's event loop never goes idle, so systemd's SIGTERM-based restart
// hangs until its stop timeout forces a SIGKILL (confirmed directly: a
// production restart hung 60+ seconds and left the site down until
// force-killed by hand). The 3s fallback below guarantees this can never
// cause that again even if close() itself misbehaves.
let shutdownRegistered = false;
function registerShutdownOnce() {
  if (shutdownRegistered) return;
  shutdownRegistered = true;
  const shutdown = async () => {
    const forceExit = setTimeout(() => process.exit(0), 3000);
    try {
      if (globalForMongo.__mongoClientPromise) {
        const client = await globalForMongo.__mongoClientPromise;
        await client.close();
      }
    } catch {
      // best-effort — never let a close failure block the exit below
    } finally {
      clearTimeout(forceExit);
      process.exit(0);
    }
  };
  process.once("SIGTERM", shutdown);
  process.once("SIGINT", shutdown);
}

function getClientPromise(): Promise<MongoClient> {
  const uri = process.env.MONGODB_URI;
  if (!uri) throw new Error("MONGODB_URI is not configured");

  if (!globalForMongo.__mongoClientPromise) {
    const client = new MongoClient(uri, {
      maxPoolSize: 5,
      serverSelectionTimeoutMS: 5000,
    });
    globalForMongo.__mongoClientPromise = client.connect();
    registerShutdownOnce();
  }
  return globalForMongo.__mongoClientPromise;
}

export async function getDb(): Promise<Db> {
  const client = await getClientPromise();
  return client.db(process.env.MONGODB_DB || "jarvis_tracking");
}
