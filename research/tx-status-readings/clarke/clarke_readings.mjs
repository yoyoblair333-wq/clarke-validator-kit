// UNTESTED HERE. Clarke arm of research/tx-status-readings (PREREG.md section 7).
// The Clarke RPC is not reachable from the machine this study was built on, so this script has never
// been run. It is meant for the validator host or any machine that can reach the Clarke RPC.
//
// For the N most recent Clarke transactions it records the stored status ORDINAL the chain holds
// (ConsensusData.getTransactionLifecycle via genlayer-js 2.2.0), what genlayer-js 2.2.0's
// getTransaction calls it, what every client's table would call that ordinal, and what the node's
// own gen_* status methods return (numbers or names). Output: one JSON file. Reads only; no keys.
//
//   npm i genlayer-js@2.2.0 genlayer-js-v1@npm:genlayer-js@1.2.0
//   node clarke_readings.mjs [--rpc URL] [--n 20] [--blocks 20000] [--hashes file.txt] [--out clarke_readings.json]
import fs from "node:fs";
import {createClient} from "genlayer-js";
import {testnetClarke} from "genlayer-js/chains";
import * as T2 from "genlayer-js/types";

const arg = (k, d) => (process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d);
const RPC = arg("--rpc", testnetClarke.rpcUrls.default.http[0]);
const N = Number(arg("--n", "20"));
const BLOCKS = BigInt(arg("--blocks", "20000"));
const OUT = arg("--out", "clarke_readings.json");
const HASHES = arg("--hashes", null);

let T1 = null;
try {
  T1 = await import("genlayer-js-v1/types");   // genlayer-js 1.2.0 installed under an alias
} catch {
  T1 = null;
}
// Fallback: the 1.2.0 table exactly as published (dist/chunk-EY35NPSE.js:47-60).
const JS1_TABLE = T1?.transactionsStatusNumberToName ?? {
  "0": "UNINITIALIZED", "1": "PENDING", "2": "PROPOSING", "3": "COMMITTING", "4": "REVEALING", "5": "ACCEPTED",
  "6": "UNDETERMINED", "7": "FINALIZED", "8": "CANCELED", "9": "APPEAL_REVEALING", "10": "APPEAL_COMMITTING",
  "11": "READY_TO_FINALIZE", "12": "VALIDATORS_TIMEOUT", "13": "LEADER_TIMEOUT"};

const client = createClient({chain: testnetClarke, endpoint: RPC});
const raw = async (method, params) => {
  const r = await fetch(RPC, {method: "POST", headers: {"Content-Type": "application/json", "User-Agent": "tx-status-readings-clarke/1"},
    body: JSON.stringify({jsonrpc: "2.0", id: 1, method, params})});
  return r.json();
};

async function recentHashes() {
  if (HASHES) return fs.readFileSync(HASHES, "utf8").split(/\s+/).filter(Boolean).slice(0, N);
  const head = await client.getBlockNumber();
  const ev = testnetClarke.consensusMainContract.abi.find(x => x.type === "event" && x.name === "NewTransaction");
  const logs = await client.getLogs({address: testnetClarke.consensusMainContract.address, event: ev,
    fromBlock: head > BLOCKS ? head - BLOCKS : 0n, toBlock: head});
  const ids = [...new Set(logs.map(l => l.args.txId))].reverse();
  return ids.slice(0, N);
}

const out = {rpc: RPC, chainId: testnetClarke.id, at: new Date().toISOString(), sdk2: "2.2.0",
  js1_table_source: T1 ? "genlayer-js 1.2.0 installed" : "embedded copy of genlayer-js 1.2.0's table", rows: []};
for (const hash of await recentHashes()) {
  const row = {hash};
  try {
    const lc = await client.advanced.getTransactionLifecycle({hash});
    row.storedStatusCode = lc.storedStatusCode;
    row.storedStatus_js2_protocol = lc.storedStatus;
    row.js2_table = T2.transactionsStatusNumberToName[String(lc.storedStatusCode)] ?? null;
    row.js1_table = JS1_TABLE[String(lc.storedStatusCode)] ?? null;
    row.js1_isDecided = T1 ? T1.isDecidedState(String(lc.storedStatusCode)) : null;
    row.js2_isDecided = T2.isDecidedState(String(lc.storedStatusCode));
    row.mislabel_js1 = row.js1_table !== null && row.js1_table.replace(/_/g, "") !== String(row.js2_table).replace(/_/g, "");
  } catch (e) {
    row.lifecycle_error = String(e?.message ?? e).slice(0, 200);
  }
  try {
    const tx = await client.getTransaction({hash});
    row.js2_getTransaction = {status: tx.status, statusName: tx.statusName, lifecycle: tx.lifecycle, result: tx.result};
  } catch (e) {
    row.js2_getTransaction_error = String(e?.message ?? e).slice(0, 200);
  }
  for (const [m, p] of [["gen_getTransactionStatus", [{txId: hash}]], ["gen_getTransactionStatus", [hash]],
    ["gen_getTransactionLifecycle", [{txId: hash}]]]) {
    try {
      row[`${m}(${typeof p[0] === "string" ? "positional" : "object"})`] = await raw(m, p);
    } catch (e) {
      row[`${m}_error`] = String(e?.message ?? e).slice(0, 200);
    }
  }
  out.rows.push(row);
  console.log(hash.slice(0, 12), row.storedStatusCode, row.js2_table, row.js1_table, row.mislabel_js1 ? "MISLABEL(js1)" : "");
}
out.summary = {
  n: out.rows.length,
  codes: out.rows.reduce((a, r) => ((a[r.storedStatusCode] = (a[r.storedStatusCode] || 0) + 1), a), {}),
  js1_mislabels: out.rows.filter(r => r.mislabel_js1).length,
};
fs.writeFileSync(OUT, JSON.stringify(out, (k, v) => (typeof v === "bigint" ? v.toString() : v), 1) + "\n");
console.log("wrote", OUT, JSON.stringify(out.summary));
