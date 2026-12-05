// Prints, as hex, the calldata genlayer-js 2.2.0 itself builds for a call (encode(makeCalldataObject)).
// Input on stdin: JSON {"method": "...", "args": [...], "kwargs": {...}} where any string may be
// given as {"$u16": [code units]} (so lone surrogates survive JSON) and any map as {"$map": [[k, v], ...]}.
// Also: {"decode": "<hex>", "timeout_ms": N} decodes with genlayer-js and prints the result or "TIMEOUT".
import vm from "node:vm";
import {abi} from "genlayer-js";

const input = JSON.parse(await new Promise((r) => { let s = ""; process.stdin.on("data", (d) => (s += d)); process.stdin.on("end", () => r(s)); }));

function revive(x) {
  if (Array.isArray(x)) return x.map(revive);
  if (x && typeof x === "object") {
    if ("$u16" in x) return String.fromCharCode(...x.$u16);
    if ("$map" in x) return new Map(x.$map.map(([k, v]) => [revive(k), revive(v)]));
    if ("$int" in x) return BigInt(x.$int);
    return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, revive(v)]));
  }
  return x;
}

function show(v) {
  if (typeof v === "bigint") return v.toString();
  if (v instanceof Map) return {map: [...v].map(([k, x]) => [[...k].map((c) => c.codePointAt(0)), show(x)])};
  if (v instanceof Uint8Array) return {bytes: Buffer.from(v).toString("hex")};
  if (Array.isArray(v)) return v.map(show);
  if (typeof v === "string") return {str: [...v].map((c) => c.codePointAt(0))};
  return v;
}

if ("decode" in input) {
  const data = Uint8Array.from(Buffer.from(input.decode, "hex"));
  const ctx = vm.createContext({decode: abi.calldata.decode, data, show, out: null});
  try {
    new vm.Script("out = JSON.stringify(show(decode(data)))").runInContext(ctx, {timeout: input.timeout_ms || 3000});
    console.log(JSON.stringify({ok: 1, value: JSON.parse(ctx.out)}));
  } catch (e) {
    console.log(JSON.stringify(e && e.code === "ERR_SCRIPT_EXECUTION_TIMEOUT" ? {ok: 2, e: "TIMEOUT"} : {ok: 0, e: String(e.message || e)}));
  }
} else {
  const obj = abi.calldata.makeCalldataObject(input.method, revive(input.args || []), revive(input.kwargs || undefined));
  console.log(Buffer.from(abi.calldata.encode(obj)).toString("hex"));
}
