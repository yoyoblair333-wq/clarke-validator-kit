// Offline, exhaustive decoder check for one genlayer-js install (PREREG.md O1-O6).
// Calls only the SDK's own exported tables and functions; no network.
//   node scripts/offline_js.mjs <dir containing node_modules/genlayer-js> <label> <out.json>
import fs from "node:fs";
import path from "node:path";
import {pathToFileURL} from "node:url";

const [sdkRoot, label, out] = process.argv.slice(2);
const here = path.dirname(path.dirname(new URL(import.meta.url).pathname));
const pkg = JSON.parse(fs.readFileSync(path.join(sdkRoot, "node_modules/genlayer-js/package.json"), "utf8"));
const T = await import(pathToFileURL(path.join(sdkRoot, "node_modules/genlayer-js/dist/types/index.js")).href);

const cw = JSON.parse(fs.readFileSync(path.join(here, "data/crosswalk.json"), "utf8"));
const statusNames = [...new Set(cw.artifacts.filter(a => a.scope === "status").flatMap(a => a.entries.map(e => e.name)))].sort();
const resultNames = [...new Set(cw.artifacts.filter(a => a.scope === "result").flatMap(a => a.entries.map(e => e.name)))].sort();
const ordinals = Array.from({length: 21}, (_, i) => i);

const attempt = f => {
  try {
    const v = f();
    return {ok: true, value: v === undefined ? null : (typeof v === "number" && Number.isNaN(v) ? "NaN" : v)};
  } catch (e) {
    return {ok: false, error: String(e && e.message || e).slice(0, 160)};
  }
};

const res = {sdk: "genlayer-js", version: pkg.version, label, node: process.version, exported: {}, ordinals: {}, names: {}, results: {}};
for (const k of ["transactionsStatusNumberToName", "transactionsStatusNameToNumber", "isDecidedState", "DECIDED_STATES",
  "transactionLifecycleFromStoredStatus", "transactionProtocolStatusNumberToName", "transactionResultNumberToName"]) {
  res.exported[k] = k in T;
}
const n2n = T.transactionsStatusNumberToName;
const name2num = T.transactionsStatusNameToNumber;
const proto = T.transactionProtocolStatusNumberToName;
const life = T.transactionLifecycleFromStoredStatus;

for (const o of ordinals) {
  const s = String(o);
  const r = {
    numberToName: Object.prototype.hasOwnProperty.call(n2n, s) ? n2n[s] : null,
    isDecidedState: attempt(() => T.isDecidedState(s)),
  };
  if (proto) r.protocolNumberToName = Object.prototype.hasOwnProperty.call(proto, s) ? proto[s] : null;
  if (life) r.lifecycle = attempt(() => life(o));
  res.ordinals[s] = r;
}
for (const n of statusNames) {
  const r = {
    nameToNumber: Object.prototype.hasOwnProperty.call(name2num, n) ? name2num[n] : null,
    // what the SDK's Studio path does: Number(nameToNumber[name]) (ACTIVATED handled before this)
    studioPathNumber: attempt(() => Number(name2num[n === "ACTIVATED" ? "PENDING" : n])),
    isDecidedStateOnName: attempt(() => T.isDecidedState(n)),
  };
  if (life) r.lifecycle = attempt(() => life(n));
  res.names[n] = r;
}
if (life) {
  for (const x of [...Array.from({length: 8}, (_, i) => i), ...resultNames]) {
    res.results[String(x)] = attempt(() => life("FINALIZED", x));
  }
}
fs.writeFileSync(out, JSON.stringify(res, null, 1) + "\n");
console.log(`${label}: ${Object.keys(res.ordinals).length} ordinals, ${statusNames.length} names, ${Object.keys(res.results).length} results -> ${out}`);
