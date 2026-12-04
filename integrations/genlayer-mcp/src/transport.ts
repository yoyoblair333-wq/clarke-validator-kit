// RPC transport: every request to a GenLayer endpoint goes through ONE serial limiter (one request in flight,
// at least PACE_MS between requests, a cool-down after a rate-limit answer), a JSON-RPC client with retries and
// growing back-off (createRpc from the vendored consensus core), a JSON-RPC batcher (createBatcher from the vendored
// chooser core) and a small TTL cache. genlayer-js reads the global fetch, so the SDK's requests to the same
// endpoints are routed through the same limiter by installSdkFetch().
import { createRpc as createRpcJs, isRateLimit, PACE_MS, BACKOFF_MS } from './vendor/dash/consensus/core.mjs';
import { createBatcher as createBatcherJs } from './vendor/dash/chooser/core.mjs';
// The vendored JS takes optional fetchImpl / sleep / single options that its inferred types do not list.
const createRpc = createRpcJs as (o: Record<string, unknown>) => { call: (m: string, p?: unknown[]) => Promise<any>; stats: Record<string, unknown> };
const createBatcher = createBatcherJs as (o: Record<string, unknown>) => { run: (c: { method: string; params: unknown[] }[]) => Promise<any[]>; stats: Record<string, unknown> };

export type FetchLike = (input: any, init?: any) => Promise<any>;

export class Limiter {
  private chain: Promise<unknown> = Promise.resolve();
  private last = 0;
  private coolUntil = 0;
  readonly stats = { requests: 0, rateLimited: 0 };
  constructor(readonly paceMs = PACE_MS, readonly cooldownMs = BACKOFF_MS, private readonly sleep = (ms: number) => new Promise((r) => setTimeout(r, ms)), private readonly now = () => Date.now()) {}
  run<T>(fn: () => Promise<T>): Promise<T> {
    const p = this.chain.then(async () => {
      const wait = Math.max(this.last + this.paceMs, this.coolUntil) - this.now();
      if (wait > 0 && this.stats.requests > 0) await this.sleep(wait);
      this.stats.requests++;
      try { return await fn(); } finally { this.last = this.now(); }
    });
    this.chain = p.catch(() => undefined);
    return p;
  }
  /** Called after a rate-limit answer: nothing is sent to any endpoint before the cool-down ends. */
  coolDown(ms = this.cooldownMs): void { this.stats.rateLimited++; this.coolUntil = Math.max(this.coolUntil, this.now() + ms); }
}

/** A fetch that queues every request on the limiter and starts a cool-down on HTTP 429 or a rate-limit body. */
export function pacedFetch(limiter: Limiter, base: FetchLike): FetchLike {
  return (input, init) => limiter.run(async () => {
    const res = await base(input, init);
    if (res && res.status === 429) limiter.coolDown();
    else if (res && typeof res.clone === 'function') {
      try { const body = await res.clone().json(); if (body && !Array.isArray(body) && isRateLimit(res.status, body)) limiter.coolDown(); } catch { /* not JSON */ }
    }
    return res;
  });
}

let sdkFetchInstalled: { urls: Set<string>; fetch: FetchLike } | null = null;
/**
 * genlayer-js 2.2.0 calls the global fetch for every JSON-RPC request (createClient -> getCustomTransportConfig).
 * Route requests to our endpoints through the paced fetch; every other URL is untouched.
 */
export function installSdkFetch(urls: string[], paced: FetchLike): void {
  const original: FetchLike = (globalThis as any).__genlayerMcpOriginalFetch || globalThis.fetch.bind(globalThis);
  (globalThis as any).__genlayerMcpOriginalFetch = original;
  sdkFetchInstalled = { urls: new Set(urls), fetch: paced };
  (globalThis as any).fetch = (input: any, init?: any) => {
    const url = typeof input === 'string' ? input : input?.url || String(input);
    if (sdkFetchInstalled && sdkFetchInstalled.urls.has(url)) return sdkFetchInstalled.fetch(input, init);
    return original(input, init);
  };
}

// ------------------------------------------------------------------------------------------------
// TTL cache
// ------------------------------------------------------------------------------------------------
export class TtlCache {
  private map = new Map<string, { exp: number; value: unknown }>();
  hits = 0; misses = 0;
  constructor(private readonly max = 2000, private readonly now = () => Date.now()) {}
  get(key: string): { value: unknown } | null {
    const e = this.map.get(key);
    if (!e) { this.misses++; return null; }
    if (e.exp < this.now()) { this.map.delete(key); this.misses++; return null; }
    this.map.delete(key); this.map.set(key, e); // refresh recency
    this.hits++;
    return { value: e.value };
  }
  set(key: string, value: unknown, ttlMs: number): void {
    if (ttlMs <= 0) return;
    this.map.set(key, { exp: this.now() + ttlMs, value });
    while (this.map.size > this.max) { const k = this.map.keys().next().value; if (k === undefined) break; this.map.delete(k); }
  }
  get size(): number { return this.map.size; }
}

export const TTL = { head: 4_000, view: 15_000, stable: 10 * 60_000, immutable: 60 * 60_000 };

export interface Rpc {
  url: string;
  call(method: string, params?: unknown[], ttlMs?: number): Promise<any>;
  /** Many eth_call-style requests as JSON-RPC batches; returns [{ result } | { error }] in order. */
  many(calls: { method: string; params: unknown[] }[], ttlMs?: number): Promise<({ result: any } | { error: string })[]>;
  stats: Record<string, unknown>;
}

export interface RpcOptions { url: string; fetch: FetchLike; cache: TtlCache; sleep?: (ms: number) => Promise<void>; backoffMs?: number; maxAttempts?: number; batchSize?: number }

export function makeRpc(o: RpcOptions): Rpc {
  const sleep = o.sleep || ((ms: number) => new Promise<void>((r) => setTimeout(r, ms)));
  // pace 0 here: the limiter behind o.fetch already spaces requests; createRpc still retries with growing back-off.
  const inner = createRpc({ url: o.url, fetchImpl: o.fetch, sleep, pace: 0, backoff: o.backoffMs ?? BACKOFF_MS, maxAttempts: o.maxAttempts ?? 5 });
  const batcher = createBatcher({ url: o.url, fetchImpl: o.fetch, sleep, single: inner.call, size: o.batchSize ?? 10, pace: 0, backoff: o.backoffMs ?? BACKOFF_MS, maxAttempts: o.maxAttempts ?? 5 });
  const key = (method: string, params: unknown) => `${o.url}|${method}|${JSON.stringify(params)}`;
  return {
    url: o.url,
    async call(method, params = [], ttlMs = 0) {
      const k = key(method, params);
      const hit = ttlMs > 0 ? o.cache.get(k) : null;
      if (hit) return hit.value;
      const v = await inner.call(method, params);
      o.cache.set(k, v, ttlMs);
      return v;
    },
    async many(calls, ttlMs = 0) {
      const out: ({ result: any } | { error: string })[] = new Array(calls.length);
      const todo: number[] = [];
      calls.forEach((c, i) => { const hit = ttlMs > 0 ? o.cache.get(key(c.method, c.params)) : null; if (hit) out[i] = { result: hit.value }; else todo.push(i); });
      if (todo.length) {
        const res = await batcher.run(todo.map((i) => calls[i]));
        todo.forEach((i, k) => { out[i] = res[k]; if ('result' in res[k]) o.cache.set(key(calls[i].method, calls[i].params), (res[k] as any).result, ttlMs); });
      }
      return out;
    },
    stats: { rpc: inner.stats, batch: batcher.stats },
  };
}
