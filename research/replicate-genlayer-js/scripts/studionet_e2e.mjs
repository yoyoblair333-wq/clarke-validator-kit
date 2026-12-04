// Studionet end-to-end harness for genlayer-js, built from the flows the SDK README documents.
// genlayer-js has no studionet e2e suite of its own (its live tests run in the private genlayer-e2e repo),
// so these steps are MINE, written to exercise README-documented calls. They are not Labs' tests.
//
// usage: node scripts/studionet_e2e.mjs <genlayer-js checkout (built)> <out dir> [--only S06,S07]
// Needs the role "rjs" in ~/.config/glkit/keys.json (run scripts/keys_rjs.py first). The key is never printed.
// Resumable: every sent transaction hash is stored in <out>/state.json and looked up before any re-send.
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import {pathToFileURL} from "node:url";
import {install} from "./throttle_fetch.mjs";

const [SDK, OUT, ...rest] = process.argv.slice(2);
if (!SDK || !OUT) { console.error("usage: studionet_e2e.mjs <sdk dir> <out dir> [--only S06,S07]"); process.exit(2); }
const ONLY = rest[0] === "--only" ? new Set(rest[1].split(",")) : null;
const HERE = path.dirname(new URL(import.meta.url).pathname);
const CONTRACTS = path.join(HERE, "..", "contracts");
fs.mkdirSync(path.join(OUT, "tx"), {recursive: true});
const STATE_F = path.join(OUT, "state.json");
const STEPS_F = path.join(OUT, "04-studionet-steps.jsonl");
const state = fs.existsSync(STATE_F) ? JSON.parse(fs.readFileSync(STATE_F, "utf8")) : {};
const saveState = () => fs.writeFileSync(STATE_F, JSON.stringify(state, null, 2) + "\n");

install({
  log: path.join(OUT, "04-studionet-requests.jsonl"),
  txBudget: Number(process.env.RJS_TX_BUDGET || 40),
  txCounter: path.join(OUT, "tx-counter.txt"),
});
const throttle = globalThis.__rjsThrottle;

const gl = await import(pathToFileURL(path.join(SDK, "dist/index.js")).href);
const {studionet} = await import(pathToFileURL(path.join(SDK, "dist/chains/index.js")).href);
const {TransactionStatus} = await import(pathToFileURL(path.join(SDK, "dist/types/index.js")).href);

const KEYS = process.env.GLKIT_KEYS || path.join(os.homedir(), ".config/glkit/keys.json");
const key = JSON.parse(fs.readFileSync(KEYS, "utf8")).rjs;
if (!key) { console.error("role rjs missing: run scripts/keys_rjs.py"); process.exit(2); }
const account = gl.createAccount(key.startsWith("0x") ? key : `0x${key}`);
const client = gl.createClient({chain: studionet, account});

const code = (f) => fs.readFileSync(path.join(CONTRACTS, f), "utf8");
const big = (_k, v) => (typeof v === "bigint" ? v.toString() : v);
const short = (e) => String(e?.shortMessage || e?.message || e).replace(/\s+/g, " ").slice(0, 400);
const now = () => Date.now() / 1000;
const LONG = {interval: 10_000, retries: 60}; // 10 min ceiling, 6 polls/min

function record(step) {
  step.t = new Date().toISOString();
  step.requests_so_far = throttle.requests;
  step.tx_so_far = throttle.tx;
  fs.appendFileSync(STEPS_F, JSON.stringify(step, big) + "\n");
  console.log(`${step.id} ${step.outcome.padEnd(5)} ${step.title} :: ${step.observed ?? ""}`);
}

function dumpTx(hash, rx, tag) {
  fs.writeFileSync(path.join(OUT, "tx", `${hash}.json`), JSON.stringify({tag, receipt: rx}, big, 1) + "\n");
}

function leaderOf(rx) {
  const lr = rx?.consensus_data?.leader_receipt;
  const l = Array.isArray(lr) ? lr[0] : lr;
  if (!l) return {};
  const res = l.result && typeof l.result === "object" ? l.result : {};
  return {execution_result: l.execution_result, result_status: res.status ?? null,
    result_payload: typeof res.payload === "string" ? res.payload.slice(0, 200) : res.payload ?? null};
}

function summary(rx) {
  return {status: rx?.statusName ?? rx?.status, txExecutionResultName: rx?.txExecutionResultName ?? null,
    result: rx?.resultName ?? rx?.result ?? null, ...leaderOf(rx),
    contract_address: rx?.data?.contract_address ?? rx?.txDataDecoded?.contractAddress ?? null};
}

// Send once; on resume, look the stored hash up instead of re-sending.
async function sendOnce(stepId, send) {
  if (state[stepId]?.hash) {
    const rx = await client.getTransaction({hash: state[stepId].hash}).catch(() => null);
    if (rx) return {hash: state[stepId].hash, resumed: true};
  }
  const t0 = now();
  const hash = await send();
  state[stepId] = {...(state[stepId] || {}), hash, sent_at: new Date(t0 * 1000).toISOString(), sent_unix: t0};
  saveState();
  return {hash, resumed: false};
}

async function waitFinal(hash) {
  const t0 = now();
  const rx = await client.waitForTransactionReceipt({hash, waitUntil: "finalized", ...LONG});
  return {rx, waited_s: +(now() - t0).toFixed(1)};
}

async function expectNoSend(fn) {
  const before = throttle.tx;
  try { await fn(); return {threw: false, sent: throttle.tx - before}; }
  catch (e) { return {threw: true, msg: short(e), sent: throttle.tx - before}; }
}

const run = (id) => !ONLY || ONLY.has(id);
const steps = [];
const S = (id, title, expect, fn) => steps.push({id, title, expect, fn});

S("S01", "chain id and fee policy", "chain 61999, fee policy enabled", async () => {
  const id = await client.getChainId();
  const cfg = await client.request({method: "sim_getFeeConfig", params: []});
  const pol = await client.getCurrentFeePolicy();
  const ok = id === 61999 && pol.enabled === true;
  return {ok, observed: `chainId=${id} sim_getFeeConfig.enabled=${cfg?.enabled} policy.enabled=${pol.enabled}`,
    data: {chainId: id, fee_enabled: cfg?.enabled, policy: pol}};
});

S("S02", "fund the throw-away account (sim_fundAccount)", "balance > 0 after funding", async () => {
  // The SDK's fundAccount() only allows localnet's chain id; record that, then try the raw Studio RPC.
  const sdk = await expectNoSend(() => client.fundAccount({address: account.address, amount: 1e20}));
  let bal = await client.getBalance({address: account.address});
  let raw = "not needed";
  if (bal < 10n ** 19n && !state.S02?.funded) {
    try {
      const h = await client.request({method: "sim_fundAccount", params: [account.address, 1e20]});
      raw = `accepted ${String(h).slice(0, 18)}`;
      state.S02 = {funded: true}; saveState();
      await new Promise((r) => setTimeout(r, 8000));
      bal = await client.getBalance({address: account.address});
    } catch (e) { raw = `rejected: ${short(e)}`; }
  }
  return {ok: bal > 0n, observed: `sdk fundAccount: threw=${sdk.threw} (${sdk.msg ?? "ok"}) | raw sim_fundAccount: ${raw} | balance_wei=${bal}`,
    data: {sdk_fundAccount_threw: sdk.threw, sdk_fundAccount_msg: sdk.msg ?? null, raw_sim_fundAccount: raw, balance_wei: bal}};
});

S("S03", "deploy WITHOUT fees (README: SDK rejects before sending)", "throws 'fees are required', 0 tx sent", async () => {
  const r = await expectNoSend(() => client.deployContract({code: code("storage_current_pin.py"), args: ["hello"]}));
  return {ok: r.threw && r.sent === 0 && /fees are required/.test(r.msg), observed: `threw=${r.threw} sent=${r.sent} msg=${r.msg ?? ""}`, data: r};
});

async function deployAndInspect(stepId, file, args) {
  const fees = await client.estimateTransactionFees();
  const {hash, resumed} = await sendOnce(stepId, () => client.deployContract({code: code(file), args, fees}));
  const {rx, waited_s} = await waitFinal(hash);
  dumpTx(hash, rx, `${stepId} deploy ${file}`);
  const s = summary(rx);
  if (s.contract_address) { state[stepId].address = s.contract_address; saveState(); }
  const since = state[stepId].sent_unix ? +(now() - state[stepId].sent_unix).toFixed(1) : null;
  return {hash, resumed, waited_s, sent_to_observed_final_s: resumed ? null : since, feeValue: fees.feeValue, ...s};
}

S("S04", "deploy the genlayer-py fixture as-is (py-genlayer:test, old API) with fees",
  "replicates genlayer-py F2: leader rejects the runner", async () => {
    const d = await deployAndInspect("S04", "storage_fixture_py_test.py", ["hello"]);
    return {ok: true, observed: `status=${d.status} exec=${d.txExecutionResultName} leader=${d.result_status}:${d.result_payload}`, data: d};
  });

S("S05", "deploy current API with py-genlayer:latest, with fees", "replicates genlayer-py F2 (:latest also rejected)", async () => {
  const d = await deployAndInspect("S05", "storage_current_latest.py", ["hello"]);
  return {ok: true, observed: `status=${d.status} exec=${d.txExecutionResultName} leader=${d.result_status}:${d.result_payload}`, data: d};
});

S("S06", "deploy current API with the pinned runner, with fees; read get_storage", "FINISHED_WITH_RETURN; get_storage == 'hello'", async () => {
  const d = await deployAndInspect("S06", "storage_current_pin.py", ["hello"]);
  let read = null, readErr = null;
  if (d.contract_address) {
    try { read = await client.readContract({address: d.contract_address, functionName: "get_storage", args: []}); }
    catch (e) { readErr = short(e); }
  }
  return {ok: d.txExecutionResultName === "FINISHED_WITH_RETURN" && read === "hello",
    observed: `status=${d.status} exec=${d.txExecutionResultName} addr=${d.contract_address} get_storage=${JSON.stringify(read)}${readErr ? " err=" + readErr : ""}`,
    data: {...d, read, readErr}};
});

S("S07", "write with estimateTransactionFeesForWrite, then the README wait call with its defaults",
  "write finalizes; README default wait (3 s x 10 retries) observed", async () => {
    const addr = state.S06?.address; if (!addr) throw new Error("no S06 contract");
    const fees = await client.estimateTransactionFeesForWrite({account, address: addr, functionName: "update_storage", args: ["world"]});
    const {hash, resumed} = await sendOnce("S07", () => client.writeContract({address: addr, functionName: "update_storage", args: ["world"],
      fees: {distribution: fees.distribution, messageAllocations: fees.messageAllocations, feeValue: fees.feeValue}}));
    // README "Waiting for Transaction Receipt": status FINALIZED, no interval/retries given
    let readmeWait = "not run (resumed)";
    if (!resumed) {
      const t0 = now();
      try { const r = await client.waitForTransactionReceipt({hash, status: TransactionStatus.FINALIZED, fullTransaction: false});
        readmeWait = `returned ${r.statusName ?? r.status} after ${(now() - t0).toFixed(1)} s`; }
      catch (e) { readmeWait = `threw after ${(now() - t0).toFixed(1)} s: ${short(e)}`; }
    }
    const {rx, waited_s} = await waitFinal(hash);
    dumpTx(hash, rx, "S07 write update_storage(world)");
    const s = summary(rx);
    const since = +(now() - state.S07.sent_unix).toFixed(1);
    return {ok: s.txExecutionResultName === "FINISHED_WITH_RETURN",
      observed: `README default wait: ${readmeWait} | final status=${s.status} exec=${s.txExecutionResultName} sent->observed final ${since}s`,
      data: {hash, readme_default_wait: readmeWait, sent_to_observed_final_s: resumed ? null : since, waited_s, feeValue: fees.feeValue,
        messageAllocations: (fees.messageAllocations || []).length, ...s}};
  });

S("S08", "read after write (accepted and finalized state)", "get_storage == 'world'", async () => {
  const addr = state.S06?.address;
  const fin = await client.readContract({address: addr, functionName: "get_storage", args: []});
  const acc = await client.readContract({address: addr, functionName: "get_storage", args: [], stateStatus: "accepted"});
  return {ok: fin === "world" && acc === "world", observed: `default=${JSON.stringify(fin)} accepted=${JSON.stringify(acc)}`, data: {fin, acc}};
});

S("S09", "write WITHOUT fees (README: SDK rejects before sending)", "throws 'fees are required', 0 tx sent", async () => {
  const addr = state.S06?.address;
  const r = await expectNoSend(() => client.writeContract({address: addr, functionName: "update_storage", args: ["nofees"]}));
  return {ok: r.threw && r.sent === 0 && /fees are required/.test(r.msg), observed: `threw=${r.threw} sent=${r.sent} msg=${r.msg ?? ""}`, data: r};
});

S("S10", "simulateWriteContract(includeReceipt) -> estimateTransactionFeesFromSimulation", "simulation returns feeAccounting; estimate builds", async () => {
  const addr = state.S06?.address;
  const est = await client.estimateTransactionFees();
  const sim = await client.simulateWriteContract({account, address: addr, functionName: "update_storage", args: ["sim"],
    fees: {distribution: est.distribution, feeValue: est.feeValue}, includeReceipt: true});
  const rec = await client.estimateTransactionFeesFromSimulation({simulation: sim});
  const forWrite = await client.estimateTransactionFeesForWrite({account, address: addr, functionName: "update_storage", args: ["sim"]});
  return {ok: !!sim.feeAccounting && rec.feeValue > 0n,
    observed: `feeAccounting=${!!sim.feeAccounting} fromSimulation.feeValue=${rec.feeValue} forWrite.feeValue=${forWrite.feeValue} generic.feeValue=${est.feeValue}`,
    data: {has_feeAccounting: !!sim.feeAccounting, fromSimulation_feeValue: rec.feeValue, forWrite_feeValue: forWrite.feeValue, generic_feeValue: est.feeValue}};
});

S("S11", "inspect the write: getTransaction lifecycle, triggered ids, debugTraceTransaction", "calls succeed on Studio", async () => {
  const hash = state.S07?.hash;
  const out = {};
  try { const tx = await client.getTransaction({hash}); out.lifecycle = tx.lifecycle ?? null; out.txExecutionResultName = tx.txExecutionResultName ?? null; out.messages = Array.isArray(tx.messages) ? tx.messages.length : null; }
  catch (e) { out.getTransaction_err = short(e); }
  try { out.triggered = (await client.getTriggeredTransactionIds({hash})).length; } catch (e) { out.triggered_err = short(e); }
  try { const tr = await client.debugTraceTransaction({hash}); out.trace_result_code = tr.result_code ?? null; out.trace_has_return = !!tr.return_data; }
  catch (e) { out.trace_err = short(e); }
  const errs = Object.keys(out).filter((k) => k.endsWith("_err"));
  return {ok: errs.length === 0, observed: JSON.stringify(out, big).slice(0, 380), data: out};
});

S("S12", "deploy a message-emitting Caller contract (pinned runner)", "FINISHED_WITH_RETURN", async () => {
  const d = await deployAndInspect("S12", "caller_current_pin.py", []);
  return {ok: d.txExecutionResultName === "FINISHED_WITH_RETURN", observed: `status=${d.status} exec=${d.txExecutionResultName} addr=${d.contract_address}`, data: d};
});

async function poke(stepId, value, feesFn) {
  const caller = state.S12?.address, target = state.S06?.address;
  if (!caller || !target) throw new Error("need S06 and S12 contracts");
  const fees = await feesFn(caller, target, value);
  const {hash, resumed} = await sendOnce(stepId, () => client.writeContract({address: caller, functionName: "poke", args: [target, value], fees}));
  let rx, waitErr = null, waited_s = null;
  try { ({rx, waited_s} = await waitFinal(hash)); } catch (e) { waitErr = short(e); rx = await client.getTransaction({hash}).catch(() => null); }
  if (rx) dumpTx(hash, rx, `${stepId} poke(${value})`);
  const s = summary(rx);
  let triggered = null; try { triggered = await client.getTriggeredTransactionIds({hash}); } catch { /* ignore */ }
  let child = null;
  if (triggered?.length) {
    try { const c = await client.waitForTransactionReceipt({hash: triggered[0], waitUntil: "finalized", ...LONG}); child = summary(c); dumpTx(triggered[0], c, `${stepId} child`); }
    catch (e) { child = {err: short(e)}; }
  }
  const target_now = await client.readContract({address: target, functionName: "get_storage", args: []}).catch((e) => "ERR " + short(e));
  return {hash, resumed, waited_s, waitErr, messageAllocations: (fees.messageAllocations || []).length, feeValue: fees.feeValue,
    ...s, triggered: triggered?.length ?? null, child, target_now};
}

S("S13", "message-emitting write with generic estimateTransactionFees() (no messageAllocations)",
  "observe: does the emitted message get funded and executed?", async () => {
    const d = await poke("S13", "via-generic", async () => {
      const e = await client.estimateTransactionFees(); return {distribution: e.distribution, feeValue: e.feeValue}; });
    return {ok: true, observed: `status=${d.status} exec=${d.txExecutionResultName} msgAlloc=${d.messageAllocations} triggered=${d.triggered} child=${JSON.stringify(d.child)} target=${JSON.stringify(d.target_now)} ${d.waitErr ?? ""}`, data: d};
  });

S("S14", "message-emitting write with estimateTransactionFeesForWrite() (sizes messageAllocations)",
  "write finalizes, child runs, target storage == 'via-forwrite'", async () => {
    const d = await poke("S14", "via-forwrite", async (caller, target, value) => {
      const e = await client.estimateTransactionFeesForWrite({account, address: caller, functionName: "poke", args: [target, value]});
      return {distribution: e.distribution, messageAllocations: e.messageAllocations, feeValue: e.feeValue}; });
    return {ok: d.txExecutionResultName === "FINISHED_WITH_RETURN" && d.target_now === "via-forwrite",
      observed: `status=${d.status} exec=${d.txExecutionResultName} msgAlloc=${d.messageAllocations} triggered=${d.triggered} child=${JSON.stringify(d.child)} target=${JSON.stringify(d.target_now)} ${d.waitErr ?? ""}`, data: d};
  });

console.log(`account ${account.address} | sdk ${SDK} | out ${OUT}`);
for (const st of steps) {
  if (!run(st.id)) continue;
  const t0 = now();
  let rec;
  try {
    const r = await st.fn();
    rec = {id: st.id, title: st.title, expect: st.expect, outcome: r.ok ? "pass" : "fail", observed: r.observed, data: r.data};
  } catch (e) {
    rec = {id: st.id, title: st.title, expect: st.expect, outcome: "error", observed: short(e)};
  }
  rec.elapsed_s = +(now() - t0).toFixed(1);
  record(rec);
}
console.log(`requests=${throttle.requests} tx=${throttle.tx} byMethod=${JSON.stringify(throttle.byMethod)}`);
