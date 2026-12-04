// Records the studionet test fixtures: full eth_getTransactionByHash answers (not trimmed, so source.rawSha256 can be
// recomputed) and the contract source of every contract they call. Reads only; one request at a time, >= 1 s apart.
// Run: node scripts/capture-fixtures.mjs   -> test/fixtures/studionet.json.gz
import fs from 'node:fs';
import zlib from 'node:zlib';
import { createRpc, STUDIO_RPC } from '../vendor/dash/src/autopsy/core.mjs';

// Transaction Autopsy's 13 curated studionet cases (clarke-network-dashboard test/fixtures/autopsy-studionet.json) and the
// six ReleaseAttest transactions of contracts/release-attest/docs/LIVE_EVIDENCE.md (web + LLM, one with 2 dissenting votes).
export const CASES = {
  '0x2318af5be292cb88d6f9f29011a427fec6512f476a2fffef051980948061ed36': 'Stalled on free AI text (strict_eq)',
  '0x6f3f7153ac8cece18840429357b47081c7d34f172f8126d446ee19ca01c86f64': 'Accepted in round 1 (non-comparative)',
  '0x34c4586cd46a96482b3a3a4dd19c90bdc2d8fe782423990fb86dc30dce3303c2': 'Rotated, then accepted (comparative)',
  '0xe748d7d39bfe2b74e508ea7efffae6c1f69661ad35cda677c7d92e1abf0219f9': 'Appeal overturned it',
  '0xc30c2a95e14230bf5b48d96c744eb929cb7e9a23a2084bee837c05156a40395d': 'Appeal upheld it',
  '0x327471189473e4bf4d562b488914a115da953ca22568f876c188830135d8071c': 'Undetermined, then rescued on appeal',
  '0x5967ee9d933c3f4ee5b9e0cbfd9a81b4bb62e893a23191a342e4ba45b2d823cd': 'Leader timed out',
  '0x22565a583d58ad94e9dfebe77ad9bddde9e5df80101dbec8a8a7c978f20bf202': 'Agreed on a rollback',
  '0x8e4947d3404ea5974d3116d5f21b351ac4925ad1440061bc65ac785b5e8bd0c2': 'Autopsy extra case',
  '0x4e9ad36ffc51dbe1d7bd8f82f7575db2127ec3856190be498e4327ac69ebf73e': 'Autopsy extra case',
  '0x4229dfd78872f8f78b77c1ed1135dc005a0d316ecaf4fe38f32aa24fcc2c541b': 'Autopsy extra case (captured by the dashboard at 2026-12-04T05:44Z)',
  '0xcff06f6f9ee8913b8f43d2321814d354b4e2cfae6b0e9c15939bc602ea8c42a4': 'Autopsy extra case',
  '0xe08ff506baf0268e74289cb45359d09148aa76545da7e180ce3d1b503dcfb234': 'Autopsy extra case',
  '0x9c0b3c8fd4ee5a78f9051ecff7459e7141a9d234bb8ce9e9b6c419ddcbef8f80': 'ReleaseAttest deploy',
  '0x62ce271037aace34e6a1fccf1638a5307df5e28ff3a15f359c40cdf5d86a6f6b': 'ReleaseAttest attest(node, v0.6.1): 3 agree, 2 disagree',
  '0x3c3a4081b020ff062657d4e4a2ee05102580eeca29d71dfa168d27ff0dd18c1e': 'ReleaseAttest attest(node, v0.6.0)',
  '0x7003fac50ac1d857a7b193c598dfeb692f0e7baaf716082fb028cc12cbcec9e7': 'ReleaseAttest attest(node, v0.5.14)',
  '0x974ed7d8e7337064c312f1a4385786a3967744de264738b61ef0d41d50ca98b8': 'ReleaseAttest attest(genvm, v0.3.0-rc7)',
  '0x87b6017d71580a26dbb3eb97825afa07b04e4d95f9491e9332da2763d97f4086': 'ReleaseAttest attest(node, v9.9.9): control, release does not exist',
};

if (import.meta.url === `file://${process.argv[1]}`) {
  const rpc = createRpc({ url: STUDIO_RPC, pace: 1000, timeoutMs: 90000 });
  const txs = {}; const codes = {}; const missing = [];
  for (const [h, why] of Object.entries(CASES)) {
    const t = await rpc.call('eth_getTransactionByHash', [h]).catch((e) => { console.error(h, e.message); return null; });
    if (t && (t.hash || t.tx_id)) { txs[h] = t; console.log('ok     ', h.slice(0, 12), t.status, why); } else { missing.push({ hash: h, why, readAt: new Date().toISOString() }); console.log('missing', h.slice(0, 12), why); }
  }
  for (const a of [...new Set(Object.values(txs).map((t) => t.to_address).filter(Boolean))]) {
    codes[a] = await rpc.call('gen_getContractCode', [a]).catch(() => null); console.log('code   ', a, codes[a] ? codes[a].length : 'none');
  }
  const out = { _about: 'Full eth_getTransactionByHash and gen_getContractCode answers recorded live from studionet by scripts/capture-fixtures.mjs. Not trimmed, so source.rawSha256 can be recomputed. `missing` lists cases studionet no longer returned at capture time.', recordedAt: new Date().toISOString(), rpc: STUDIO_RPC, cases: CASES, missing, txs, codes };
  fs.writeFileSync(new URL('../test/fixtures/studionet.json.gz', import.meta.url), zlib.gzipSync(JSON.stringify(out), { level: 9 }));
}
