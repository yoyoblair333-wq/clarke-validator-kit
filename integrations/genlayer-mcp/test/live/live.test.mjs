// Live smoke test: the built server over stdio against the real endpoints (default RPC URLs, default 250 ms pacing).
// Studionet parts are skipped if https://studio.genlayer.com/api does not answer; chain-4221 parts are skipped if
// https://rpc.testnet-chain.genlayer.com does not answer. A summary is written to docs/live/smoke.json.
import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync, readFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { studionet, testnetBradbury } from 'genlayer-js/chains';
import { STUDIO } from '../helpers/cases.mjs';

const SERVER = new URL('../../dist/src/index.js', import.meta.url).pathname;
const GLFX = new URL('../../../glfx/docs/live/run.json', import.meta.url);
const glfx = existsSync(GLFX) ? JSON.parse(readFileSync(GLFX)) : null;
async function reachable(url) {
  try { const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'eth_chainId', params: [] }), signal: AbortSignal.timeout(10000) }); const j = await r.json(); return typeof j.result === 'string'; } catch { return false; }
}
const summary = { ranAt: new Date().toISOString(), studionet: null, chain4221: null, calls: [] };
let client;
test.before(async () => {
  client = new Client({ name: 'genlayer-mcp-live', version: '0.0.0' });
  // pass the full environment: the SDK's default child environment drops proxy and CA settings
  await client.connect(new StdioClientTransport({ command: process.execPath, args: [SERVER], env: { ...process.env }, stderr: 'pipe' }));
});
test.after(async () => { await client?.close(); writeFileSync(new URL('../../docs/live/smoke.json', import.meta.url), JSON.stringify(summary, null, 1)); });
async function call(name, args) {
  const t0 = Date.now(); const r = await client.callTool({ name, arguments: args });
  const text = r.content?.[0]?.text || ''; const body = r.isError ? null : JSON.parse(text);
  summary.calls.push({ name, args, ms: Date.now() - t0, isError: !!r.isError, error: r.isError ? text : undefined, explain: body?.explain });
  assert.ok(!r.isError, `${name}: ${text}`);
  return body;
}

test('live studionet', { timeout: 300_000 }, async (t) => {
  summary.studionet = await reachable(studionet.rpcUrls.default.http[0]);
  if (!summary.studionet) { t.skip('studionet RPC not reachable'); return; }
  const s = await call('network_status', { network: 'studionet' }); assert.equal(s.chainId, 61999); assert.ok(s.validators.count > 0);
  const l = await call('list_validators', { network: 'studionet', limit: 100 }); assert.equal(l.total, s.validators.count);
  const tx = await call('get_transaction', { network: 'studionet', tx_id: STUDIO.callTx });
  assert.equal(tx.method, 'record_rate'); assert.equal(tx.status, 'FINALIZED');
  if (glfx) { const step = glfx.steps.find((x) => x.tx === STUDIO.callTx); assert.equal(tx.result, step.result); }
  const c = await call('get_contract', { network: 'studionet', address: STUDIO.contract, max_source_chars: 0 });
  if (glfx) assert.equal(c.sourceSha256, glfx.steps[0].source_sha256);
  assert.equal(c.deploy.txId, STUDIO.deployTx);
  const v = await call('get_validator', { network: 'studionet', address: tx.rounds[0].leader, sample_address: STUDIO.contract }); assert.equal(v.found, true);
  const a = await call('recent_consensus_activity', { network: 'studionet', address: STUDIO.contract }); assert.ok(a.transactionsRead >= 8);
  const f = await call('estimate_fees', { network: 'studionet' }); assert.ok(BigInt(f.feeValueWei) > 0n);
  const w = await call('estimate_fees', { network: 'studionet', write_call: { address: STUDIO.contract, function_name: 'record_rate', args: ['USD', 'JPY', '2026-11-27', 0] } }); assert.ok(w.observed);
});

test('live chain 4221 (bradbury, clarke)', { timeout: 600_000 }, async (t) => {
  summary.chain4221 = await reachable(testnetBradbury.rpcUrls.default.http[0]);
  if (!summary.chain4221) { t.skip('chain-4221 RPC not reachable from this machine'); return; }
  for (const network of ['bradbury', 'clarke']) {
    const s = await call('network_status', { network }); assert.ok(s.headBlock > 0);
    const l = await call('list_validators', { network, limit: 5 }); assert.ok(l.total >= l.validators.length);
    if (l.validators[0]) await call('get_validator', { network, address: l.validators[0].address, blocks: 2000 });
    await call('recent_consensus_activity', { network, blocks: 500 });
    await call('staking_events', { network, blocks: 2000, limit: 5 });
    await call('estimate_fees', { network });
  }
});
