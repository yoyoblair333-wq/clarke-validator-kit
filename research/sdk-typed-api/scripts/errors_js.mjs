// M6 error scenarios for genlayer-js. Usage (from a dir where `genlayer-js` resolves):
//   node <this file> <label> <out.json> <path to genlayer-js package dir>
import {spawn} from "node:child_process";
import net from "node:net";
import fs from "node:fs";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
const HERE = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const [label, outPath, pkgDir] = process.argv.slice(2);
const pkg = JSON.parse(fs.readFileSync(path.join(pkgDir, "package.json"), "utf8"));
const gl = await import(pathToFileURL(path.join(pkgDir, "dist/index.js")).href);
const {localnet} = await import(pathToFileURL(path.join(pkgDir, "dist/chains/index.js")).href);
const {TransactionStatus} = await import(pathToFileURL(path.join(pkgDir, "dist/types/index.js")).href);
const freePort = () => new Promise(r => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
const port = await freePort(), closed = await freePort();
const srv = spawn("python3", ["-I", path.join(HERE, "scripts/mockrpc.py"), String(port)]);
await new Promise(r => srv.stdout.once("data", r));
const ADDR = "0xc04a9808F35014448a3a2Ac9FECD11C57d7B1D50";
const TXH = JSON.parse(fs.readFileSync(path.join(HERE, "data/mock/tx_pending.json"), "utf8")).hash;
const url = s => `http://127.0.0.1:${port}/${s}`;
const client = (s, account = true) => gl.createClient({chain: localnet, endpoint: url(s), ...(account ? {account: gl.createAccount()} : {})});
const SCEN = {
  S01: () => client("S01", false).writeContract({address: ADDR, functionName: "set", args: [1], value: 0n}),
  S02: () => client("S02").readContract({address: "0x123", functionName: "get", args: []}),
  S03: () => gl.abi.calldata.encode(1.5),
  S04: () => gl.abi.calldata.decode(new Uint8Array([0xff])),
  S05: () => client("S05").readContract({address: ADDR, functionName: "get", args: []}),
  S06: () => client("S06").readContract({address: ADDR, functionName: "get", args: []}),
  S07: () => gl.createClient({chain: localnet, endpoint: `http://127.0.0.1:${closed}/S07`, account: gl.createAccount()}).readContract({address: ADDR, functionName: "get", args: []}),
  S08: () => client("S08").getTransaction({hash: TXH}),
  S09: () => client("S09").waitForTransactionReceipt({hash: TXH, status: TransactionStatus.ACCEPTED, retries: 2, interval: 10}),
  S10: () => client("S10").getTransaction({hash: TXH}),
  S11: () => gl.createAccount("0x1234"),
  S12: () => client("S12").getTransaction({hash: "0xzz"}),
};
const ser = v => { try { return JSON.stringify(v, (k, x) => typeof x === "bigint" ? x.toString() : x).slice(0, 300); } catch { return String(v).slice(0, 300); } };
const results = [];
const origErr = console.error, origWarn = console.warn; const logs = [];
console.error = (...a) => logs.push(a.map(String).join(" ")); console.warn = console.error;
for (const [sid, fn] of Object.entries(SCEN)) {
  logs.length = 0; let r;
  try { const v = await fn(); r = {outcome: "NO_ERROR", returned: ser(v)}; }
  catch (e) {
    const msg = e instanceof Error ? e.message : (typeof e === "object" ? ser(e) : String(e));
    r = {outcome: "ERROR", exc_type: e?.constructor?.name ?? typeof e, message: String(msg).slice(0, 600), stage: "target"};
  }
  r.console = logs.slice(0, 3).map(x => x.slice(0, 300)); r.scenario = sid; results.push(r);
}
console.error = origErr; console.warn = origWarn; srv.kill();
fs.writeFileSync(outPath, JSON.stringify({sdk: "genlayer-js", label, version: pkg.version, results}, null, 1));
for (const r of results) console.log(r.scenario, r.outcome, r.exc_type ?? "", (r.message ?? r.returned ?? "").slice(0, 140).replace(/\n/g, " "));
process.exit(0);
