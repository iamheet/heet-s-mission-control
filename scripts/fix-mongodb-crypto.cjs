// Nitro's server build bundles the mongodb driver into a plain ESM chunk.
// Deep in its SCRAM-SHA auth path, the driver does `require("crypto")`
// inside a try/catch (a legitimate runtime feature-detect) — but ESM
// output has no real `require`, so it throws and the driver silently
// concludes crypto is unavailable, breaking every Mongo connection.
// Confirmed via the actual deployed production error:
//   "MongoRuntimeError: Node.js crypto module is required for
//    SCRAM-SHA-1 authentication"
//
// Fix: prepend a working `require` (via node:module's createRequire) to
// whichever built chunk(s) contain that literal call, so it resolves
// Node's real crypto module instead of throwing. Runs as a postbuild
// step (see package.json) so every build — local or CI — gets this
// automatically; safe to run even if Nitro's bundling changes and no
// chunk matches (it just does nothing).
const fs = require("fs");
const path = require("path");

const SERVER_DIR = path.join(__dirname, "..", ".output", "server");
const SHIM =
  'import { createRequire as __fixMongoCryptoCreateRequire } from "node:module";\n' +
  "const require = globalThis.require || __fixMongoCryptoCreateRequire(import.meta.url);\n";

function walk(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walk(full));
    else if (entry.name.endsWith(".mjs")) out.push(full);
  }
  return out;
}

if (!fs.existsSync(SERVER_DIR)) {
  console.log("[fix-mongodb-crypto] no .output/server dir — skipping (did the build run?)");
  process.exit(0);
}

let patched = 0;
for (const file of walk(SERVER_DIR)) {
  const content = fs.readFileSync(file, "utf8");
  if (content.includes('require("crypto")') && !content.startsWith(SHIM)) {
    fs.writeFileSync(file, SHIM + content);
    patched++;
    console.log(`[fix-mongodb-crypto] patched ${path.relative(SERVER_DIR, file)}`);
  }
}

if (patched === 0) {
  console.warn(
    "[fix-mongodb-crypto] WARNING: no chunk contained the expected require(\"crypto\") call — " +
      "either already fixed upstream, or Nitro's bundling changed and this script needs updating. " +
      "Verify Mongo connectivity manually after this build."
  );
} else {
  console.log(`[fix-mongodb-crypto] done — patched ${patched} file(s).`);
}
