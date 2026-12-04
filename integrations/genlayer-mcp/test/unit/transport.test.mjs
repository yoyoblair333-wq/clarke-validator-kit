// Pacing, back-off, batching, caching and the genlayer-js fetch shim.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Limiter, pacedFetch, TtlCache, makeRpc, installSdkFetch } from '../../dist/src/transport.js';
import * as C from '../../dist/src/chain.js';
import { chainNode, fixtureFetch } from '../helpers/mock-node.mjs';
import { chainFx, fixtureCtx, T } from '../helpers/ctx.mjs';

const URL1 = 'http://chain.fixture/rpc';

test('Limiter: one request in flight, at least paceMs between requests', async () => {
  const lim = new Limiter(40, 100); let inFlight = 0; let maxIn = 0; const starts = [];
  await Promise.all(Array.from({ length: 5 }, () => lim.run(async () => { inFlight++; maxIn = Math.max(maxIn, inFlight); starts.push(Date.now()); await new Promise((r) => setTimeout(r, 5)); inFlight--; })));
  assert.equal(maxIn, 1);
  for (let i = 1; i < starts.length; i++) assert.ok(starts[i] - starts[i - 1] >= 38, `gap ${starts[i] - starts[i - 1]} ms`);
});

test('pacedFetch: an HTTP 429 starts a cool-down for every later request', async () => {
  const lim = new Limiter(0, 120); let n = 0;
  const base = async () => (++n === 1 ? new Response('{}', { status: 429 }) : new Response(JSON.stringify({ jsonrpc: '2.0', id: 1, result: '0x1' }), { status: 200 }));
  const f = pacedFetch(lim, base);
  await f('x', {}); const t0 = Date.now(); await f('x', {});
  assert.ok(Date.now() - t0 >= 110, 'second request waited for the cool-down'); assert.equal(lim.stats.rateLimited, 1);
});

test('makeRpc: retries rate-limited requests with back-off and then succeeds', async () => {
  const node = chainNode(chainFx); const fetch = fixtureFetch({ [URL1]: node }, { rateLimit: 2 });
  const rpc = makeRpc({ url: URL1, fetch: pacedFetch(new Limiter(0, 1), fetch), cache: new TtlCache(), backoffMs: 1 });
  assert.equal(await C.headBlock(rpc), 704000);
  assert.equal(rpc.stats.rpc.retries, 2); assert.equal(rpc.stats.rpc.rateLimited, 2);
});

test('makeRpc: cache answers repeated calls; many() batches 10 per request', async () => {
  const node = chainNode(chainFx); const fetch = fixtureFetch({ [URL1]: node });
  const rpc = makeRpc({ url: URL1, fetch, cache: new TtlCache() });
  await rpc.call('eth_blockNumber', [], 10_000); await rpc.call('eth_blockNumber', [], 10_000);
  assert.equal(fetch.log.length, 1);
  const res = await rpc.many(Array.from({ length: 25 }, (_, i) => ({ method: 'eth_getBlockByNumber', params: ['0x' + (700000 + i).toString(16), false] })));
  assert.equal(res.length, 25); assert.ok(res.every((r) => 'result' in r));
  assert.equal(fetch.log.length, 1 + 3);
});

test('TtlCache: entries expire and the size stays bounded', () => {
  let now = 0; const c = new TtlCache(3, () => now);
  c.set('a', 1, 10); now = 5; assert.deepEqual(c.get('a'), { value: 1 }); now = 11; assert.equal(c.get('a'), null);
  for (const k of ['a', 'b', 'c', 'd']) c.set(k, k, 100);
  assert.equal(c.size, 3); assert.equal(c.get('a'), null);
});

test('getLogs refuses ranges above the scan bound', async () => {
  const rpc = makeRpc({ url: URL1, fetch: fixtureFetch({ [URL1]: chainNode(chainFx) }), cache: new TtlCache() });
  await assert.rejects(C.getLogs(rpc, { address: '0x0' }, 0, C.MAX_SCAN_BLOCKS), /above the 50000-block limit/);
  assert.deepEqual(C.windowOf(100, 1_000_000, 10), { from: 0, to: 100, blocks: 101 });
});

test('installSdkFetch: only the configured RPC URLs are routed through the limiter', async () => {
  const seen = [];
  const original = globalThis.__genlayerMcpOriginalFetch || globalThis.fetch;
  globalThis.__genlayerMcpOriginalFetch = async (u) => { seen.push(['orig', u]); return new Response('{}'); };
  installSdkFetch(['http://rpc.one/'], async (u) => { seen.push(['paced', u]); return new Response('{}'); });
  await fetch('http://rpc.one/', {}); await fetch('http://other.two/', {});
  assert.deepEqual(seen, [['paced', 'http://rpc.one/'], ['orig', 'http://other.two/']]);
  globalThis.__genlayerMcpOriginalFetch = original;
});

test('tools issue paced requests: no two requests start less than paceMs apart', async () => {
  const { ctx, fetch } = fixtureCtx({ paceMs: 25 });
  await T.networkStatus(ctx, { network: 'bradbury' });
  const at = fetch.log.map((x) => x.at);
  assert.ok(at.length >= 3);
  for (let i = 1; i < at.length; i++) assert.ok(at[i] - at[i - 1] >= 23, `gap ${at[i] - at[i - 1]} ms`);
});
