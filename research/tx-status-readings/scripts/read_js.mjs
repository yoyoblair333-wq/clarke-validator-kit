// Read transactions through one genlayer-js install's own client, against any endpoint
// (studionet live, or the local replay server). Prints one JSON object.
//   node scripts/read_js.mjs <sdkRoot> <endpoint> <mode: get|get+wait> <hash> [<hash> ...]
// "get"       = client.getTransaction({hash})
// "get+wait"  = also client.waitForTransactionReceipt({hash, retries: 0, interval: 0}) with the
//               SDK's default target (1.2.0: status ACCEPTED, i.e. "decided"; 2.2.0: waitUntil "decided")
import fs from "node:fs";
import path from "node:path";
import {pathToFileURL} from "node:url";

const [sdkRoot, endpoint, mode, ...hashes] = process.argv.slice(2);
const base = path.join(sdkRoot, "node_modules/genlayer-js");
const pkg = JSON.parse(fs.readFileSync(path.join(base, "package.json"), "utf8"));
const G = await import(pathToFileURL(path.join(base, "dist/index.js")).href);
const C = await import(pathToFileURL(path.join(base, "dist/chains/index.js")).href);
const T = await import(pathToFileURL(path.join(base, "dist/types/index.js")).href);

const client = G.createClient({chain: C.studionet, endpoint});
const clean = v => JSON.parse(JSON.stringify(v, (k, x) => typeof x === "bigint" ? x.toString() : (typeof x === "number" && Number.isNaN(x) ? "NaN" : x)));
const out = {sdk: "genlayer-js", version: pkg.version, endpoint_kind: process.env.READ_KIND || (endpoint.includes("127.0.0.1") ? "replay" : "live"), reads: {}};
const origWarn = console.warn;
console.warn = () => {};
for (const hash of hashes) {
  const r = {};
  try {
    const tx = await client.getTransaction({hash});
    r.get = {ok: true, status: clean(tx.status), statusName: tx.statusName ?? null, lifecycle: tx.lifecycle ?? null,
      result: clean(tx.result ?? null), resultName: tx.resultName ?? tx.result_name ?? null};
    // the decided rule each version applies to the stored status (exported function, same input the SDK uses)
    r.get.isDecidedState_on_status = T.isDecidedState(String(tx.status));
  } catch (e) {
    r.get = {ok: false, error: String(e && e.message || e).slice(0, 200)};
  }
  if (mode === "get+wait") {
    try {
      const w = await client.waitForTransactionReceipt({hash, retries: 0, interval: 0});
      r.wait = {ok: true, returned: true, statusName: w.statusName ?? null, status: clean(w.status ?? null)};
    } catch (e) {
      const msg = String(e && e.message || e).slice(0, 200);
      r.wait = {ok: !/not found/i.test(msg), returned: false, error: msg};
    }
  }
  out.reads[hash] = r;
}
console.warn = origWarn;
process.stdout.write(JSON.stringify(out) + "\n");
