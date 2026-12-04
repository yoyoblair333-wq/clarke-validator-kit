// JSON-RPC nodes that answer from fixtures: a chain-4221 node (synthetic fixture, real eth_getLogs filter semantics)
// and a Studionet node (answers recorded from https://studio.genlayer.com/api by scripts/record-studionet.mjs).
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';

export const loadJson = (rel) => JSON.parse(readFileSync(new URL(`../fixtures/${rel}`, import.meta.url)));
const hex = (n) => '0x' + Number(n).toString(16);
const rpcError = (code, message) => ({ error: { code, message } });

export function chainNode(fx, { maxRange = Infinity } = {}) {
  const ts = (b) => fx.timestamps.t0 + (b - fx.timestamps.b0) * fx.timestamps.secPerBlock;
  const matchAddr = (want, have) => want == null || (Array.isArray(want) ? want.map((x) => x.toLowerCase()).includes(have.toLowerCase()) : want.toLowerCase() === have.toLowerCase());
  const matchTopic = (want, have) => want == null || (Array.isArray(want) ? want.map((x) => x.toLowerCase()).includes((have || '').toLowerCase()) : want.toLowerCase() === (have || '').toLowerCase());
  return {
    calls: [],
    handle(method, params) {
      this.calls.push(method);
      switch (method) {
        case 'eth_chainId': return { result: hex(fx.chainId) };
        case 'eth_blockNumber': return { result: hex(fx.head) };
        case 'eth_gasPrice': return { result: fx.gasPrice };
        case 'eth_getBlockByNumber': {
          const b = params[0] === 'latest' ? fx.head : parseInt(params[0], 16);
          if (b > fx.head) return { result: null };
          return { result: { number: hex(b), timestamp: hex(ts(b)), hash: '0x' + b.toString(16).padStart(64, '0'), transactions: [] } };
        }
        case 'eth_getLogs': {
          const f = params[0]; const from = parseInt(f.fromBlock, 16); const to = f.toBlock === 'latest' ? fx.head : parseInt(f.toBlock, 16);
          if (to - from + 1 > maxRange) return rpcError(-32005, `query exceeds max block range ${maxRange}`);
          const topics = f.topics || [];
          return { result: fx.logs.filter((l) => { const b = parseInt(l.blockNumber, 16); return b >= from && b <= to && matchAddr(f.address, l.address) && topics.every((t, i) => matchTopic(t, l.topics[i])); }) };
        }
        case 'eth_call': {
          const { to, data } = params[0]; const k = `${to.toLowerCase()}|${data}`;
          if (k in fx.calls) return { result: fx.calls[k] };
          if (fx.feeManager && to.toLowerCase() === fx.feeManager.address) {
            const v = fx.feeManager.bySelector[data.slice(0, 10)] ?? fx.feeManager.otherwise;
            return { result: '0x' + BigInt(v).toString(16).padStart(64, '0') };
          }
          return rpcError(3, 'execution reverted');
        }
        default: {
          const k = `${method} ${JSON.stringify(params)}`;
          if (fx.gen && k in fx.gen) return { result: fx.gen[k] };
          return rpcError(-32601, `method not in fixture: ${method}`);
        }
      }
    },
  };
}

export function studioNode(rec) {
  return {
    calls: [],
    handle(method, params) {
      this.calls.push(method);
      const k = `${method} ${JSON.stringify(params)}`;
      if (k in rec.entries) { const e = rec.entries[k]; return e && typeof e === 'object' && 'error' in e && Object.keys(e).length === 1 ? { error: e.error } : { result: e }; }
      return rpcError(-32601, `not in recording: ${k.slice(0, 120)}`);
    },
  };
}

/** fetch() over a set of nodes keyed by URL. opts.rateLimit = n answers the first n requests with HTTP 429. */
export function fixtureFetch(routes, opts = {}) {
  const log = []; let limited = opts.rateLimit || 0;
  const f = async (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    const node = routes[url];
    log.push({ url, at: Date.now(), body: init?.body });
    if (!node) return new Response('no route', { status: 404 });
    if (limited > 0) { limited--; return new Response(JSON.stringify({ jsonrpc: '2.0', id: 1, error: { code: 429, message: 'Too Many Requests' } }), { status: 429, headers: { 'content-type': 'application/json' } }); }
    const body = JSON.parse(init.body);
    const one = (q) => ({ jsonrpc: '2.0', id: q.id, ...node.handle(q.method, q.params || []) });
    const out = Array.isArray(body) ? body.map(one) : one(body);
    return new Response(JSON.stringify(out), { status: 200, headers: { 'content-type': 'application/json' } });
  };
  f.log = log;
  return f;
}

/** Serve nodes over HTTP at /chain and /studio (for the stdio / HTTP protocol tests). */
export async function startMockServer(nodes) {
  const srv = createServer(async (req, res) => {
    let body = ''; for await (const c of req) body += c;
    const node = nodes[req.url];
    if (!node) { res.writeHead(404).end(); return; }
    const q = JSON.parse(body);
    const one = (x) => ({ jsonrpc: '2.0', id: x.id, ...node.handle(x.method, x.params || []) });
    res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(Array.isArray(q) ? q.map(one) : one(q)));
  });
  await new Promise((r) => srv.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${srv.address().port}`;
  return { base, close: () => new Promise((r) => srv.close(r)) };
}
