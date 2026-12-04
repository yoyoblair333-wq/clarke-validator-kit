// Polite fetch wrapper for the shared, congested studionet.
// - adds a User-Agent naming this research client
// - spaces JSON-RPC requests >= RJS_MIN_GAP_MS apart (default 2100 ms, i.e. <= 28.6 per minute) and
//   also refuses to exceed 30 in any rolling 60 s window
// - counts transaction-creating methods (eth_sendRawTransaction, sim_fundAccount) and throws BEFORE sending
//   once RJS_TX_BUDGET (default 40) would be exceeded; the count persists in RJS_TX_COUNTER across runs
// - appends one JSON line per request to RJS_THROTTLE_LOG: time, method(s), HTTP status, ms, RPC error code
//   and message (truncated), and for eth_sendRawTransaction the returned hash. Request bodies are never logged.
// Installed automatically on import when RJS_THROTTLE_LOG is set (used as a vitest setup file).
import fs from "node:fs";

const UA = "glkit-replicate-genlayer-js/0.1 (validator-kit research; <=30 req/min)";
const TX_METHODS = new Set(["eth_sendRawTransaction", "sim_fundAccount"]);

export function install({
  log = process.env.RJS_THROTTLE_LOG,
  minGapMs = Number(process.env.RJS_MIN_GAP_MS || 2100),
  txBudget = Number(process.env.RJS_TX_BUDGET || 40),
  txCounter = process.env.RJS_TX_COUNTER,
  hostMatch = process.env.RJS_HOST || "studio.genlayer.com",
} = {}) {
  if (globalThis.__rjsThrottle) return globalThis.__rjsThrottle;
  const orig = globalThis.fetch;
  const window = [];
  let last = 0;
  const readCount = () => (txCounter && fs.existsSync(txCounter) ? Number(fs.readFileSync(txCounter, "utf8")) || 0 : 0);
  const state = {requests: 0, tx: readCount(), byMethod: {}};
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let chain = Promise.resolve();

  async function slot() {
    // serialise slot allocation so concurrent callers cannot share a slot
    const p = chain.then(async () => {
      let now = Date.now();
      if (now - last < minGapMs) { await sleep(minGapMs - (now - last)); now = Date.now(); }
      while (window.length && now - window[0] > 60_000) window.shift();
      if (window.length >= 30) { await sleep(60_000 - (now - window[0]) + 50); now = Date.now(); window.shift(); }
      last = now; window.push(now);
    });
    chain = p.catch(() => {});
    return p;
  }

  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input?.url ?? String(input);
    if (!url.includes(hostMatch)) return orig(input, init);
    let methods = ["?"];
    try {
      const body = JSON.parse(typeof init.body === "string" ? init.body : "null");
      methods = (Array.isArray(body) ? body : [body]).map((b) => b?.method ?? "?");
    } catch { /* non-JSON body */ }
    const nTx = methods.filter((m) => TX_METHODS.has(m)).length;
    if (nTx && state.tx + nTx > txBudget) {
      throw new Error(`rjs tx budget: refusing ${methods.join(",")} (would be ${state.tx + nTx} > ${txBudget})`);
    }
    await slot();
    const headers = new Headers(init.headers || {});
    headers.set("User-Agent", UA);
    const t0 = Date.now();
    let res, rec = {t: new Date(t0).toISOString(), method: methods.join(",")};
    try {
      res = await orig(input, {...init, headers});
    } catch (e) {
      rec = {...rec, status: 0, ms: Date.now() - t0, err: String(e?.cause?.code || e?.message || e).slice(0, 200)};
      write(rec);
      throw e;
    }
    rec.status = res.status; rec.ms = Date.now() - t0;
    state.requests += 1;
    for (const m of methods) state.byMethod[m] = (state.byMethod[m] || 0) + 1;
    if (nTx) {
      state.tx += nTx;
      if (txCounter) fs.writeFileSync(txCounter, String(state.tx));
      rec.tx_count = state.tx;
    }
    try {
      const j = await res.clone().json();
      const one = Array.isArray(j) ? j[0] : j;
      if (one?.error) { rec.err_code = one.error.code; rec.err = String(one.error.message ?? "").slice(0, 200); }
      if (methods[0] === "eth_sendRawTransaction" && typeof one?.result === "string") rec.result = one.result;
    } catch { /* not JSON */ }
    write(rec);
    return res;
  };

  function write(rec) { if (log) fs.appendFileSync(log, JSON.stringify(rec) + "\n"); }
  globalThis.__rjsThrottle = state;
  return state;
}

if (process.env.RJS_THROTTLE_LOG) install();
