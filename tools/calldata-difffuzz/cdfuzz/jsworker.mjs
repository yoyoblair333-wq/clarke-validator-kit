// JS adapter for genlayer-js (the npm package, as users install it). Same JSONL protocol as
// pyworker.py. Run from work/node so that `genlayer-js` resolves to the pinned install:
//     node <path>/jsworker.mjs [--flavor F]
// Each request runs inside vm.runInContext with a 1000 ms time limit (same protocol code "ok": 2 as
// the Python adapter's 5 s alarm), so one slow request cannot stall a batch.
// Flavors (exploratory E1): "number" (safe integers as Number), "object" (maps as plain objects),
// "buffer" (bytes as Node Buffer).
import {createInterface} from "node:readline";
import vm from "node:vm";
import {abi} from "genlayer-js";

const {encode, decode} = abi.calldata;
const CalldataAddress = (await import("genlayer-js/types")).CalldataAddress;
const flavor = process.argv[2] === "--flavor" ? process.argv[3] : null;
const TIMEOUT_MS = 1000;

const hex2u8 = (h) => Uint8Array.from(Buffer.from(h, "hex"));
const u82hex = (u) => Buffer.from(u.buffer, u.byteOffset, u.byteLength).toString("hex");

// WTF-8 bytes -> JS string (lone surrogates allowed)
function fromWtf8(b) {
  let s = "";
  for (let i = 0; i < b.length; ) {
    const c = b[i];
    let cp, n;
    if (c < 0x80) { cp = c; n = 1; }
    else if (c < 0xe0) { cp = ((c & 0x1f) << 6) | (b[i + 1] & 0x3f); n = 2; }
    else if (c < 0xf0) { cp = ((c & 0x0f) << 12) | ((b[i + 1] & 0x3f) << 6) | (b[i + 2] & 0x3f); n = 3; }
    else { cp = ((c & 0x07) << 18) | ((b[i + 1] & 0x3f) << 12) | ((b[i + 2] & 0x3f) << 6) | (b[i + 3] & 0x3f); n = 4; }
    s += cp >= 0xd800 && cp <= 0xdfff ? String.fromCharCode(cp) : String.fromCodePoint(cp);
    i += n;
  }
  return s;
}

// JS string -> WTF-8 hex (valid pairs combined, lone surrogates as 3 bytes)
function toWtf8Hex(s) {
  const out = [];
  for (let i = 0; i < s.length; i++) {
    let cp = s.charCodeAt(i);
    if (cp >= 0xd800 && cp <= 0xdbff && i + 1 < s.length) {
      const lo = s.charCodeAt(i + 1);
      if (lo >= 0xdc00 && lo <= 0xdfff) { cp = 0x10000 + ((cp - 0xd800) << 10) + (lo - 0xdc00); i++; }
    }
    if (cp < 0x80) out.push(cp);
    else if (cp < 0x800) out.push(0xc0 | (cp >> 6), 0x80 | (cp & 0x3f));
    else if (cp < 0x10000) out.push(0xe0 | (cp >> 12), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
    else out.push(0xf0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3f), 0x80 | ((cp >> 6) & 0x3f), 0x80 | (cp & 0x3f));
  }
  return Buffer.from(out).toString("hex");
}

function ctLoads(s) {
  let pos = 0;
  const root = [];
  const stack = [{c: root, rem: 1, key: null, map: false}];
  const until = (ch) => { const j = s.indexOf(ch, pos); const r = s.slice(pos, j); pos = j + 1; return r; };
  const finish = (f) => {
    if (!f.map) return f.c;
    if (flavor === "object") return Object.fromEntries(f.c);
    return new Map(f.c);
  };
  for (;;) {
    const top = stack[stack.length - 1];
    if (top.rem === 0) {
      stack.pop();
      if (!stack.length) break;
      const done = finish(top);
      const p = stack[stack.length - 1];
      p.c.push(p.map ? [p.key, done] : done);
      p.rem--;
      continue;
    }
    if (top.map) top.key = fromWtf8(hex2u8(until(";")));
    const c = s[pos++];
    if (c === "l" || c === "m") { stack.push({c: [], rem: Number(until(":")), key: null, map: c === "m"}); continue; }
    let v;
    if (c === "n") v = null;
    else if (c === "t") v = true;
    else if (c === "f") v = false;
    else if (c === "i") {
      const b = BigInt(until(";"));
      v = flavor === "number" && b >= -(2n ** 53n) + 1n && b <= 2n ** 53n - 1n ? Number(b) : b;
    } else if (c === "y") { const u = hex2u8(until(";")); v = flavor === "buffer" ? Buffer.from(u) : u; }
    else if (c === "s") v = fromWtf8(hex2u8(until(";")));
    else if (c === "a") { v = new CalldataAddress(hex2u8(s.slice(pos, pos + 40))); pos += 40; }
    else throw new Error("bad CT tag " + c);
    top.c.push(top.map ? [top.key, v] : v);
    top.rem--;
  }
  return root[0];
}

function ctDumps(v) {
  const out = [];
  const stack = [["v", v]];
  while (stack.length) {
    const [k, x] = stack.pop();
    if (k === "raw") { out.push(x); continue; }
    if (x === null || x === undefined) out.push("n");
    else if (x === true) out.push("t");
    else if (x === false) out.push("f");
    else if (typeof x === "bigint" || typeof x === "number") out.push("i" + BigInt(x).toString() + ";");
    else if (typeof x === "string") out.push("s" + toWtf8Hex(x) + ";");
    else if (x instanceof CalldataAddress) out.push("a" + u82hex(x.bytes));
    else if (x instanceof Uint8Array) out.push("y" + u82hex(x) + ";");
    else if (Array.isArray(x)) {
      out.push("l" + x.length + ":");
      for (let i = x.length - 1; i >= 0; i--) stack.push(["v", x[i]]);
    } else if (x instanceof Map) {
      const e = [...x.entries()];
      out.push("m" + e.length + ":");
      for (let i = e.length - 1; i >= 0; i--) { stack.push(["v", e[i][1]]); stack.push(["raw", toWtf8Hex(e[i][0]) + ";"]); }
    } else throw new Error("not CT-representable");
  }
  return out.join("");
}

const ctx = vm.createContext({encode, decode, ctLoads, ctDumps, hex2u8, u82hex, req: null, res: null});
const runEnc = new vm.Script("res = u82hex(encode(ctLoads(req)))");
const runDec = new vm.Script("res = ctDumps(decode(hex2u8(req)))");

const rl = createInterface({input: process.stdin, crlfDelay: Infinity});
const lines = [];
for await (const line of rl) {
  const r = JSON.parse(line);
  const rep = {id: r.id};
  try {
    ctx.req = r.op === "e" ? r.ct : r.h;
    (r.op === "e" ? runEnc : runDec).runInContext(ctx, {timeout: TIMEOUT_MS});
    if (r.op === "e") { rep.ok = 1; rep.h = ctx.res; } else { rep.ok = 1; rep.ct = ctx.res; }
  } catch (e) {
    if (e && e.code === "ERR_SCRIPT_EXECUTION_TIMEOUT") { rep.ok = 2; rep.e = "timeout"; }
    else { rep.ok = 0; rep.e = `${(e && e.name) || "Error"}: ${String((e && e.message) || e).slice(0, 80)}`; }
  }
  ctx.res = null;
  lines.push(JSON.stringify(rep));
  if (lines.length >= 2000) { process.stdout.write(lines.join("\n") + "\n"); lines.length = 0; }
}
if (lines.length) process.stdout.write(lines.join("\n") + "\n");
