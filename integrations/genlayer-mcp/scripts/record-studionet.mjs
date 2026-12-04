// Records the Studionet JSON-RPC answers the unit tests replay (test/fixtures/studionet.json).
// It runs the same tool calls as test/unit/studionet.test.mjs against https://studio.genlayer.com/api (or
// GENLAYER_STUDIONET_RPC) through the server's own paced transport, and stores every request/answer pair.
// Run after `npm run build`: node scripts/record-studionet.mjs
import { writeFileSync } from 'node:fs';
import * as T from '../dist/src/tools.js';
import { STUDIO_CASES } from '../test/helpers/cases.mjs';

const realFetch = globalThis.fetch.bind(globalThis); // captured before createContext() installs the SDK fetch shim
const entries = {}; let url = null;
// Size trimming (documented in the fixture's _about): bulky fields no tool reads are dropped from recorded answers.
const DROP = new Set(['contract_snapshot', 'contract_state', 'genvm_result', 'sim_config', 'execution_stats', 'eq_outputs', 'pending_transactions', 'calldata_raw']);
const KEEP_NODE = ['address', 'provider', 'model', 'plugin', 'stake', 'id'];
function trim(v, key = '') {
  if (Array.isArray(v)) return v.map((x) => trim(x));
  if (v && typeof v === 'object') {
    if (key === 'node_config') return Object.fromEntries(KEEP_NODE.filter((k) => k in v).map((k) => [k, v[k]]));
    return Object.fromEntries(Object.entries(v).filter(([k]) => !DROP.has(k)).map(([k, x]) => [k, trim(x, k)]));
  }
  return v;
}
const recorder = async (input, init) => {
  const res = await realFetch(input, init);
  const text = await res.text();
  try {
    const q = JSON.parse(init.body); const a = JSON.parse(text);
    const put = (x, y) => { if (!y) return; entries[`${x.method} ${JSON.stringify(x.params || [])}`] = 'error' in y ? { error: y.error } : trim(y.result); };
    if (Array.isArray(q)) q.forEach((x, i) => put(x, Array.isArray(a) ? a.find((r) => r.id === x.id) : null)); else put(q, a);
  } catch { /* not JSON */ }
  url = typeof input === 'string' ? input : input.url;
  return new Response(text, { status: res.status, headers: res.headers });
};
const ctx = T.createContext({ fetch: recorder });
const results = {};
for (const c of STUDIO_CASES) {
  try { results[c.name] = await T[c.fn](ctx, c.args); process.stdout.write(`ok   ${c.name}\n`); } catch (e) { results[c.name] = { error: String(e.message || e) }; process.stdout.write(`fail ${c.name}: ${e.message}\n`); }
}
const out = { _about: 'Recorded live from Studionet by scripts/record-studionet.mjs. Keys are "<method> <params JSON>". Trimmed: the keys ' + [...DROP].join(', ') + ' are removed and node_config keeps only ' + KEEP_NODE.join(', ') + '; nothing else is changed.', recordedAt: new Date().toISOString(), url, entries };
writeFileSync(new URL('../test/fixtures/studionet.json', import.meta.url), JSON.stringify(out));
writeFileSync(new URL('../test/fixtures/studionet-expected.json', import.meta.url), JSON.stringify({ recordedAt: out.recordedAt, results }, null, 1));
console.log(`wrote ${Object.keys(entries).length} answers`);
