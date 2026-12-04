// Read-only snapshot of the four ethpq judge contracts on GenLayer Studio (chain 61999).
// Only view methods (gen_call reads, 'latest-final'); no transaction is ever signed or sent.
// Paced to one call every 2.6 s (< 25/min). Usage: node audit/rpc_read.mjs OUT.json
// Requires genlayer-js; set GENLAYER_JS to its dist directory (default: the pnp.fun checkout).
import fs from 'node:fs';
const base = process.env.GENLAYER_JS || '/tmp/pnp-ve/pnp-tools/node_modules/genlayer-js/dist';
const {createClient} = await import(base + '/index.js');
const {studionet} = await import(base + '/chains/index.js');
const client = createClient({chain: studionet});
const TRACKS = {
  'post-quantum-signatures': '0xEC885d69e74De9509938aAa732d1675161299E58',
  'keccak-proving': '0x62Ac110535aC79309DD82E7aFA2Ca8457a7a3760',
  'verified-ethereum': '0xB0252576Fdd4af7d0b33Ee51242ab8aAe8Fc9CC1',
  'pq-evm-blueprints': '0x7529Ac80cf3e6F4E24525C6627512dEbB7bD81C4',
};
const GAP = 2600; let last = 0;
const norm = v => typeof v === 'bigint' ? v.toString() : v instanceof Map ? Object.fromEntries([...v].map(([k, x]) => [k, norm(x)])) : Array.isArray(v) ? v.map(norm) : (v && typeof v === 'object' && !(v instanceof Uint8Array)) ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, norm(x)])) : v;
async function read(address, functionName, args = []) {
  for (let i = 0; i < 5; i++) {
    const wait = last + GAP - Date.now(); if (wait > 0) await new Promise(r => setTimeout(r, wait)); last = Date.now();
    try { return {ok: true, value: norm(await client.readContract({address, functionName, args, transactionHashVariant: 'latest-final'}))}; }
    catch (e) { if (i === 4) return {ok: false, error: String(e.message || e).slice(0, 300)}; await new Promise(r => setTimeout(r, 5000 * (i + 1))); }
  }
}
const out = {chainId: 61999, rpc: 'https://studio.genlayer.com/api', started_at: new Date().toISOString(), tracks: {}};
for (const [track, address] of Object.entries(TRACKS)) {
  const t = {address, calls: []};
  const call = async (m, a = []) => { const r = await read(address, m, a); t.calls.push({method: m, args: a, ...r}); return r; };
  await call('get_config'); await call('get_problem');
  const n = (await call('count_contributions')).value;
  const ids = [];
  for (let off = 0; off < Number(n); off += 100) { const p = await call('list_contributions', [off, 100]); if (p.ok) ids.push(...p.value.items); }
  for (const id of ids) {
    const g = await call('get', [id]);
    if (g.ok && g.value.status === 'credited') await call('get_impact', [id]);
  }
  out.tracks[track] = t;
  console.error(track, 'records', ids.length);
}
out.finished_at = new Date().toISOString();
fs.writeFileSync(process.argv[2], JSON.stringify(out, null, 1) + '\n');
