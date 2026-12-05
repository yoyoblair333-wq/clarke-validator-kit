// genlayer-js 2.2.0 scenarios (J01-J08) against one arm, through the recording proxy.
// node harness/run_js.mjs --arm G|S --proxy http://127.0.0.1:PORT --out data/results/ARM_js.json
// Needs genlayer-js 2.2.0 resolvable (NODE_PATH or a node_modules next to the working directory).
// The test key comes from GLKIT_KEYS (default ~/.config/glkit/keys.json), role "glsim-conformance"; never printed.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {createRequire} from "node:module";

const require = createRequire(path.join(process.cwd(), "noop.js"));
const {createClient, createAccount} = require("genlayer-js");
const {localnet, studionet} = require("genlayer-js/chains");

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const arg = (k) => process.argv[process.argv.indexOf(k) + 1];
const arm = arg("--arm"), proxy = arg("--proxy"), outPath = arg("--out");
const keys = JSON.parse(fs.readFileSync(process.env.GLKIT_KEYS || path.join(os.homedir(), ".config/glkit/keys.json"), "utf8"));
const pk = keys["glsim-conformance"].startsWith("0x") ? keys["glsim-conformance"] : "0x" + keys["glsim-conformance"];
const chain = arm === "S" ? studionet : localnet;
const flavour = arm === "S" ? "v02" : "v03";
const poll = arm === "S" ? 30000 : 1000;
const box = fs.readFileSync(path.join(ROOT, `contracts/box_${flavour}.py`), "utf8");
const out = {arm, chain: chain.name, sdk: {}, started: new Date().toISOString()};
const save = () => fs.writeFileSync(outPath, JSON.stringify(out, null, 1) + "\n");

const jsonable = (x) => JSON.parse(JSON.stringify(x, (k, v) => (typeof v === "bigint" ? v.toString() : v instanceof Uint8Array ? "0x" + Buffer.from(v).toString("hex") : v)));

async function label(l) {
  await fetch(proxy + "/_label", {method: "POST", body: JSON.stringify({label: l})});
}

async function sdk(l, fn) {
  await label(l);
  const t0 = Date.now();
  let rec, v = null;
  try {
    v = await fn();
    rec = {outcome: "ok", value: jsonable(v === undefined ? null : v)};
  } catch (e) {
    rec = {outcome: "throw", exc: e?.constructor?.name || typeof e, message: String(e?.shortMessage || e?.message || e).slice(0, 600)};
  }
  rec.s = (Date.now() - t0) / 1000;
  out.sdk[l] = rec;
  save();
  console.log(`  ${l}: ${rec.outcome} ${rec.exc || ""} ${JSON.stringify(rec.value ?? rec.message).slice(0, 140)}`);
  return v;
}

const account = createAccount(pk);
const client = createClient({chain, endpoint: proxy + "/", account});
out.sender = account.address;

const fees = await sdk("J:fee_estimate", () => client.estimateTransactionFees());
const h1 = await sdk("J01:sdk", () => client.deployContract({code: box, args: ["hi"], fees}));
let addr = null;
if (h1) {
  const r = await sdk("J01:wait", () => client.waitForTransactionReceipt({hash: h1, waitUntil: "decided", interval: poll, retries: 60}));
  const t = await sdk("J01:get", () => client.getTransaction({hash: h1}));
  addr = t?.txDataDecoded?.contractAddress || t?.data?.contract_address || t?.recipient || t?.to_address || null;
  if (addr && /^0x0+$/.test(addr)) addr = null;
}
out.box = addr;
save();
if (addr) {
  await sdk("J02:sdk", () => client.readContract({address: addr, functionName: "get"}));
  const h3 = await sdk("J03:sdk", () => client.writeContract({address: addr, functionName: "set", args: ["z"], value: 0n, fees}));
  if (h3) {
    await sdk("J03:wait", () => client.waitForTransactionReceipt({hash: h3, waitUntil: "decided", interval: poll, retries: 60}));
    await sdk("J03:read", () => client.readContract({address: addr, functionName: "get"}));
    await sdk("J04:sdk", () => client.getTransaction({hash: h3}));
    await sdk("J06:sdk", () => client.advanced.getTransactionLifecycle({hash: h3}));
  }
  const h5 = await sdk("J05:sdk", () => client.writeContract({address: addr, functionName: "fail_user", args: [], value: 0n, fees}));
  if (h5) {
    await sdk("J05:wait", () => client.waitForTransactionReceipt({hash: h5, waitUntil: "decided", interval: poll, retries: 60}));
    await sdk("J05:get", () => client.getTransaction({hash: h5}));
  }
  await sdk("J07:sdk", () => client.getContractCode(addr));
  await sdk("J08:sdk", () => client.estimateTransactionFeesForWrite({address: addr, functionName: "set", args: ["w"]}));
}
out.finished = new Date().toISOString();
save();
