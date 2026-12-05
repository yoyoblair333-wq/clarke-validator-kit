// M1 (class A, live): genlayer-js 2.2.0 labels a finalized LEADER timeout as outcome "validators-timeout".
// Replays the exact studionet record of T3 (tx 0x63486e4c…, decided LEADER_TIMEOUT, then FINALIZED)
// through the SDK's own getTransaction. FAILS on genlayer-js 2.2.0; passes once the SDK stops reading
// result code 3 as a validators timeout.  Run: JS2_ROOT=<dir with node_modules/genlayer-js@2.2.0> node --test tests/mislabels/
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import http from "node:http";
import {pathToFileURL} from "node:url";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const ROOT = path.resolve(HERE, "../..");
const JS2 = process.env.JS2_ROOT || "/tmp/txsr/js2";

test("M1: finalized leader timeout is not reported as a validators timeout (genlayer-js 2.2.0)", async () => {
  const snap = JSON.parse(fs.readFileSync(path.join(ROOT, "data/live/raw/T3_04_FINALIZED.json"), "utf8"));
  assert.equal(snap.raw.status, "FINALIZED");
  const srv = http.createServer((req, res) => {
    let b = "";
    req.on("data", c => (b += c));
    req.on("end", () => {
      const r = JSON.parse(b);
      const result = r.method === "eth_getTransactionByHash" ? snap.raw : null;
      res.setHeader("Content-Type", "application/json");
      res.end(JSON.stringify({jsonrpc: "2.0", id: r.id, result}));
    });
  });
  await new Promise(r => srv.listen(0, "127.0.0.1", r));
  try {
    const base = path.join(JS2, "node_modules/genlayer-js/dist");
    const G = await import(pathToFileURL(path.join(base, "index.js")).href);
    const C = await import(pathToFileURL(path.join(base, "chains/index.js")).href);
    const client = G.createClient({chain: C.studionet, endpoint: `http://127.0.0.1:${srv.address().port}`});
    const tx = await client.getTransaction({hash: snap.hash});
    // The transaction was decided LEADER_TIMEOUT (data/live/raw/T3_03_LEADER_TIMEOUT.json).
    assert.notEqual(tx.lifecycle.outcome, "validators-timeout");
  } finally {
    srv.close();
  }
});
