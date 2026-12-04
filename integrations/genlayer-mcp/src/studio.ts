// Studionet (chain 61999) readers. Studionet is a hosted GenLayer Studio: it answers the sim_* / gen_* JSON-RPC
// methods genlayer-js uses for Studio chains (isStudio = true), and eth_getTransactionByHash returns the whole
// GenLayer transaction (consensus history, votes, fees). No logs, no staking contract.
import { abi as SDK_ABI } from 'genlayer-js';
import { getAddress } from 'viem';
import { TTL, type Rpc } from './transport.js';

const lc = (s: unknown) => String(s || '').toLowerCase();
const b64 = (s: string): Uint8Array => new Uint8Array(Buffer.from(s, 'base64'));
export const FINAL_STUDIO = new Set(['FINALIZED', 'CANCELED', 'UNDETERMINED']);

/** JSON-safe copy (bigint -> number when safe, else string; Map -> object; bytes -> hex). */
export function plain(v: unknown, depth = 0): unknown {
  if (depth > 12) return '[too deep]';
  if (typeof v === 'bigint') return v >= BigInt(Number.MIN_SAFE_INTEGER) && v <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(v) : v.toString(); // as genlayer-js toJsonSafeDeep
  if (v instanceof Map) return Object.fromEntries([...v.entries()].map(([k, x]) => [String(k), plain(x, depth + 1)]));
  if (v instanceof Uint8Array) return '0x' + Buffer.from(v).toString('hex');
  if (Array.isArray(v)) return v.map((x) => plain(x, depth + 1));
  if (v && typeof v === 'object') {
    const ctor = (v as any).constructor?.name;
    if (ctor === 'Address' && typeof (v as any).toString === 'function') return String(v);
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, plain(x, depth + 1)]));
  }
  return v;
}

/** Studio calldata (base64 GenVM calldata) -> { method, args, kwargs } via genlayer-js abi.calldata.decode. */
export function decodeStudioCalldata(base64: string | null | undefined): { method: string | null; args: unknown[] | null; kwargs: Record<string, unknown> | null } {
  if (!base64) return { method: null, args: null, kwargs: null };
  try {
    const d: any = SDK_ABI.calldata.decode(b64(base64));
    const get = (k: string) => (d instanceof Map ? d.get(k) : d?.[k]);
    const kw: Record<string, unknown> = {};
    if (d instanceof Map) for (const [k, v] of d) if (k !== '' && k !== 'args') kw[k] = plain(v);
    const m = get('');
    return { method: typeof m === 'string' ? m : null, args: Array.isArray(get('args')) ? (plain(get('args')) as unknown[]) : null, kwargs: Object.keys(kw).length ? kw : null };
  } catch { return { method: null, args: null, kwargs: null }; }
}

/**
 * A receipt `result` (base64) -> decoded value. The first byte is the result code, as genlayer-js 2.2.0
 * resultToUserFriendlyJson reads it: 0 return (GenVM calldata follows), 1 rollback and 2 contract_error (UTF-8 text follows), 3 error, 4 none, 5 no_leaders.
 */
export const RESULT_CODES: Record<number, string> = { 0: 'return', 1: 'rollback', 2: 'contract_error', 3: 'error', 4: 'none', 5: 'no_leaders' };
export function decodeStudioResult(base64: string | null | undefined): { status: string | null; value: unknown } {
  if (!base64) return { status: null, value: null };
  try {
    const bytes = b64(base64);
    if (!bytes.length) return { status: null, value: null };
    const status = RESULT_CODES[bytes[0]] ?? '<unknown>';
    if (bytes[0] === 0) return { status, value: plain(SDK_ABI.calldata.decode(bytes.subarray(1))) };
    if (bytes[0] === 1 || bytes[0] === 2) return { status, value: Buffer.from(bytes.subarray(1)).toString('utf8').slice(0, 500) };
    return { status, value: null };
  } catch { return { status: '<undecodable>', value: null }; }
}

export async function studioStatus(rpc: Rpc) {
  const chainId = parseInt(await rpc.call('eth_chainId', [], TTL.stable), 16);
  const head = parseInt(await rpc.call('eth_blockNumber', [], TTL.head), 16);
  const count = await rpc.call('sim_countValidators', [], TTL.view);
  const vals: any[] = await rpc.call('sim_getAllValidators', [], TTL.view);
  let fee: any = null; try { fee = await rpc.call('sim_getFeeConfig', [], TTL.view); } catch { fee = null; }
  return { chainId, head, count: Number(count), validators: (vals || []).map(studioValidator), feesEnabled: fee ? !!fee.enabled : null };
}

export const studioValidator = (v: any) => ({ address: lc(v.address), id: v.id ?? null, stake: v.stake ?? null, provider: v.provider ?? null, model: v.model ?? null, plugin: v.plugin ?? null, createdAt: v.created_at ?? null });

export async function studioValidators(rpc: Rpc) { return ((await rpc.call('sim_getAllValidators', [], TTL.view)) as any[]).map(studioValidator); }

export async function studioTx(rpc: Rpc, hash: string): Promise<any | null> {
  try {
    const t = await rpc.call('eth_getTransactionByHash', [hash], TTL.head);
    return t || null;
  } catch (e: any) {
    if (e?.code === -32001 || /not found/i.test(String(e?.message))) return null; // Studionet answers -32001 "Transaction ... not found"
    throw e;
  }
}
/** created_timestamp (seconds) when present, else created_at (ISO, the same UTC clock in the answers checked). */
export function createdSeconds(t: any): number | null {
  if (t?.created_timestamp != null && Number.isFinite(Number(t.created_timestamp))) return Number(t.created_timestamp);
  const p = t?.created_at ? Date.parse(t.created_at) : NaN;
  return Number.isFinite(p) ? p / 1000 : null;
}
export async function studioTxsFor(rpc: Rpc, address: string): Promise<any[]> {
  const r = await rpc.call('sim_getTransactionsForAddress', [getAddress(address)], TTL.head);
  return Array.isArray(r) ? r : [];
}

export interface StudioRound { index: number; label: string | null; leader: string | null; committee: string[]; votes: Record<string, string>; executionErrors: string[]; startedAt: number | null; endedAt: number | null }
/** consensus_history.consensus_results -> rounds (leader, committee, each validator's vote). */
export function studioRounds(t: any): StudioRound[] {
  const res: any[] = t?.consensus_history?.consensus_results || [];
  return res.map((r, i) => {
    const leaderRec = (r.leader_result || []).find((x: any) => x?.mode === 'leader') || (r.leader_result || [])[0] || null;
    const leader = leaderRec?.node_config?.address ? lc(leaderRec.node_config.address) : null;
    const votes: Record<string, string> = {}; const errs: string[] = [];
    for (const x of [...(r.leader_result || []).filter((y: any) => y?.mode === 'validator'), ...(r.validator_results || [])]) {
      const a = lc(x?.node_config?.address); if (!a) continue;
      if (x.vote != null) votes[a] = String(x.vote);
      if (x.execution_result && x.execution_result !== 'SUCCESS') errs.push(a);
    }
    const mon = r.monitoring || {}; const ts = Object.values(mon).filter((x) => typeof x === 'number') as number[];
    const committee = [...new Set([leader, ...Object.keys(votes)].filter(Boolean) as string[])];
    return { index: i, label: r.consensus_round ?? null, leader, committee, votes, executionErrors: errs, startedAt: ts.length ? Math.min(...ts) : null, endedAt: ts.length ? Math.max(...ts) : null };
  });
}
