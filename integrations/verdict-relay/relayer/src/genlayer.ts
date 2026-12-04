// Reading a verdict from GenLayer and deciding whether it may be attested.
//
// The one rule that matters: sign only FINALIZED. ACCEPTED is not final: during the appeal window
// (30 s on studionet, about 1,800 s on chain 4221 per research/consensus-timing and
// research/appeal-window) any appeal can reopen the transaction, and a successful appeal can
// change the result. research/appeal-economics counted 356 overturned results on the third chain
// 4221 deployment. A relayer that signs at ACCEPTED would sign some verdicts that later change.
import { abi, createClient } from 'genlayer-js';
import { studionet, testnetBradbury, testnetClarke } from 'genlayer-js/chains';
import { TransactionHashVariant } from 'genlayer-js/types';
import { makeVerdict } from './verdict.ts';
import type { Attestation } from './verdict.ts';

export type NetworkKind = 'studio' | 'chain';

export interface NetworkConfig {
  key: string;
  kind: NetworkKind;
  glChainId: number;
  rpcUrl?: string;
  /** chain 4221 only: appeal window used to derive finalizedAt (research/appeal-window: 1,800 s). */
  appealWindowSeconds: number;
  /** extra seconds the relayer waits after finalizedAt before it signs (its own safety margin). */
  safetyMarginSeconds: number;
}

export const NETWORKS: Record<string, NetworkConfig> = {
  studionet: { key: 'studionet', kind: 'studio', glChainId: 61999, appealWindowSeconds: 30, safetyMarginSeconds: 5 },
  bradbury: { key: 'bradbury', kind: 'chain', glChainId: 4221, appealWindowSeconds: 1800, safetyMarginSeconds: 120 },
  clarke: { key: 'clarke', kind: 'chain', glChainId: 4221, appealWindowSeconds: 1800, safetyMarginSeconds: 120 },
};

export interface Watch {
  network: NetworkConfig;
  glContract: string; // the only contract this relayer attests for
  method: string; // the write method whose result is the verdict
  /** chain 4221: the view method that serves the same verdict from finalized state, and its args */
  viewMethod?: string;
  viewArgs?: unknown[];
}

export type Assessment =
  | { state: 'final'; attestation: Attestation; status: string; observed: Record<string, unknown> }
  | { state: 'waiting'; reason: string; status: string; retryAfter: number; observed: Record<string, unknown> }
  | { state: 'refused'; reason: string; status: string; observed: Record<string, unknown> };

const STATUS_NAMES = ['UNINITIALIZED', 'PENDING', 'PROPOSING', 'COMMITTING', 'REVEALING', 'ACCEPTED', 'UNDETERMINED', 'FINALIZED', 'CANCELED', 'APPEAL_REVEALING', 'APPEAL_COMMITTING', 'VALIDATORS_TIMEOUT', 'LEADER_TIMEOUT', 'LEADER_REVEALING'];

export const statusName = (tx: any): string =>
  String(tx?.statusName || (typeof tx?.status === 'number' ? STATUS_NAMES[tx.status] : tx?.status) || 'UNKNOWN').toUpperCase();

const b64 = (s: string) => new Uint8Array(Buffer.from(s, 'base64'));

/** Decodes a studio leader receipt `result.raw`: one result-kind byte (0 = return), then GenVM calldata. */
export function decodeStudioReturn(raw: string): unknown {
  const bytes = b64(raw);
  if (!bytes.length) throw new Error('empty result');
  if (bytes[0] !== 0) throw new Error(`result kind ${bytes[0]} is not a return`);
  return abi.calldata.decode(bytes.slice(1));
}

/** Method name of a studio transaction, from its GenVM calldata. */
export function studioMethod(tx: any): string | null {
  const c = tx?.data?.calldata;
  const raw = typeof c === 'string' ? c : c?.base64;
  if (!raw) return null;
  try {
    const d: any = abi.calldata.decode(b64(raw));
    // GenVM calldata names the method under "method" or, in the current encoding, the empty key "".
    const get = (k: string) => (d instanceof Map ? d.get(k) : d?.[k]);
    const m = get('method') ?? get('');
    return typeof m === 'string' ? m : null;
  } catch {
    return null;
  }
}

const WAIT_STATES = new Set(['PENDING', 'PROPOSING', 'COMMITTING', 'REVEALING', 'ACCEPTED', 'APPEAL_REVEALING', 'APPEAL_COMMITTING', 'LEADER_REVEALING', 'VALIDATORS_TIMEOUT', 'LEADER_TIMEOUT', 'UNDETERMINED']);

/**
 * Pure decision on one transaction read. `now` is unix seconds. For chain 4221, `stateValue` is the
 * verdict read from finalized state (the receipt does not carry return values there).
 */
export function assess(tx: any, w: Watch, now: number, stateValue?: unknown): Assessment {
  const status = statusName(tx);
  const txId = String(tx?.tx_id || tx?.txId || tx?.hash || '');
  const to = String(tx?.to_address || tx?.recipient || tx?.to || '');
  const appealed = Boolean(tx?.appealed) || Number(tx?.appeal_failed || 0) > 0;
  const observed: Record<string, unknown> = { txId, status, to, appealed, result: tx?.result_name ?? tx?.resultName ?? tx?.result };

  if (!txId) return { state: 'refused', reason: 'no transaction id in response', status, observed };
  if (to.toLowerCase() !== w.glContract.toLowerCase()) return { state: 'refused', reason: `transaction targets ${to}, not the watched contract`, status, observed };

  if (status === 'CANCELED') return { state: 'refused', reason: 'transaction was canceled: no verdict', status, observed };
  if (status !== 'FINALIZED') {
    if (WAIT_STATES.has(status)) {
      const why = status === 'ACCEPTED'
        ? 'ACCEPTED is not final: the appeal window is still open'
        : status.startsWith('APPEAL') ? 'an appeal is being voted; the result may still change' : `still ${status}`;
      return { state: 'waiting', reason: why, status, retryAfter: 5, observed };
    }
    return { state: 'waiting', reason: `unknown status ${status}`, status, retryAfter: 10, observed };
  }

  // FINALIZED. It must have ended in agreement and a returned value.
  const outcome = tx?.lifecycle?.outcome;
  const resultName = String(tx?.result_name ?? tx?.resultName ?? '');
  if (outcome && outcome !== 'accepted') return { state: 'refused', reason: `finalized as ${outcome}: no agreed verdict`, status, observed };
  if (resultName && !['MAJORITY_AGREE', 'AGREE'].includes(resultName)) return { state: 'refused', reason: `finalized with ${resultName}: no agreed verdict`, status, observed };
  if (tx?.txExecutionResult !== undefined && Number(tx.txExecutionResult) !== 1) {
    return { state: 'refused', reason: `execution ended ${tx?.txExecutionResultName || tx.txExecutionResult}, not a returned value`, status, observed };
  }

  let finalizedAt: number;
  let value: unknown;
  let method = w.method;
  if (w.network.kind === 'studio') {
    const m = studioMethod(tx);
    if (m !== w.method) return { state: 'refused', reason: `method ${m} is not the watched method ${w.method}`, status, observed };
    const deadline = Number(tx?.consensus_history?.latestDecision?.appealDeadline);
    const awaiting = Number(tx?.timestamp_awaiting_finalization);
    finalizedAt = Number.isFinite(deadline) && deadline > 0 ? deadline : awaiting + w.network.appealWindowSeconds;
    const receipts: any[] = tx?.consensus_data?.leader_receipt || [];
    const lead = [...receipts].reverse().find((r) => r?.mode === 'leader') || receipts[receipts.length - 1];
    if (!lead?.result || lead.result.status !== 'return') return { state: 'refused', reason: 'final leader receipt has no returned value', status, observed };
    try {
      value = decodeStudioReturn(lead.result.raw);
    } catch (e: any) {
      return { state: 'refused', reason: `cannot decode result: ${e.message}`, status, observed };
    }
  } else {
    const lv = Number(tx?.lastVoteTimestamp ?? tx?.last_vote_timestamp);
    if (!Number.isFinite(lv) || lv <= 0) return { state: 'refused', reason: 'no last-vote timestamp to derive finality time', status, observed };
    finalizedAt = lv + w.network.appealWindowSeconds;
    if (!w.viewMethod) return { state: 'refused', reason: 'chain 4221 needs a viewMethod: receipts carry no return value', status, observed };
    if (stateValue === undefined) return { state: 'waiting', reason: 'finalized-state read pending', status, retryAfter: 1, observed };
    value = stateValue;
    method = w.viewMethod;
  }
  if (!Number.isFinite(finalizedAt)) return { state: 'refused', reason: 'cannot derive finalizedAt', status, observed };
  observed.finalizedAt = finalizedAt;

  const ready = finalizedAt + w.network.safetyMarginSeconds;
  if (now < ready) return { state: 'waiting', reason: `finalized; holding ${ready - now}s safety margin`, status, retryAfter: ready - now, observed };

  const attestation = makeVerdict({ glChainId: w.network.glChainId, glContract: w.glContract, txId, method, value, finalizedAt });
  return { state: 'final', attestation, status, observed };
}

/** Minimal client surface, so tests can inject recorded transactions. */
export interface GenLayerReader {
  getTransaction(args: { hash: `0x${string}` }): Promise<any>;
  readContract?(args: any): Promise<unknown>;
}

export function readerFor(n: NetworkConfig): GenLayerReader {
  const chain = n.key === 'studionet' ? studionet : n.key === 'clarke' ? testnetClarke : testnetBradbury;
  const opts: any = { chain };
  if (n.rpcUrl) opts.endpoint = n.rpcUrl;
  return createClient(opts) as unknown as GenLayerReader;
}

/** One read + assessment. For chain 4221 also reads the verdict from FINALIZED state only. */
export async function readOnce(r: GenLayerReader, w: Watch, hash: `0x${string}`, now = Math.floor(Date.now() / 1000)): Promise<Assessment> {
  const tx = await r.getTransaction({ hash });
  let stateValue: unknown;
  if (w.network.kind === 'chain' && statusName(tx) === 'FINALIZED' && w.viewMethod && r.readContract) {
    stateValue = await r.readContract({
      address: w.glContract,
      functionName: w.viewMethod,
      args: w.viewArgs || [],
      transactionHashVariant: TransactionHashVariant.LATEST_FINAL,
    });
  }
  return assess(tx, w, now, stateValue);
}

/** Two reads `gapMs` apart must give the same final attestation before a relayer signs. Guards
 * against a single inconsistent RPC answer (a lagging replica, a cached ACCEPTED response). */
export async function readStable(r: GenLayerReader, w: Watch, hash: `0x${string}`, gapMs = 2000, now?: () => number): Promise<Assessment> {
  const clock = now || (() => Math.floor(Date.now() / 1000));
  const a = await readOnce(r, w, hash, clock());
  if (a.state !== 'final') return a;
  await new Promise((res) => setTimeout(res, gapMs));
  const b = await readOnce(r, w, hash, clock());
  if (b.state !== 'final') return { state: 'waiting', reason: `second read disagreed (${b.state}: ${'reason' in b ? b.reason : ''})`, status: b.status, retryAfter: 5, observed: b.observed };
  const x = a.attestation.verdict; const y = b.attestation.verdict;
  if (x.resultHash !== y.resultHash || x.finalizedAt !== y.finalizedAt) {
    return { state: 'refused', reason: 'two reads of a FINALIZED transaction returned different verdicts', status: b.status, observed: { first: a.observed, second: b.observed } };
  }
  return b;
}

/** Polls until the transaction is final (returns the attestation) or refused. Logs each new state. */
export async function waitForFinal(
  r: GenLayerReader,
  w: Watch,
  hash: `0x${string}`,
  opts: { timeoutMs?: number; log?: (a: Assessment) => void; gapMs?: number } = {},
): Promise<Assessment> {
  const end = Date.now() + (opts.timeoutMs ?? 30 * 60_000);
  let last = '';
  for (;;) {
    let a: Assessment;
    try {
      a = await readStable(r, w, hash, opts.gapMs ?? 2000);
    } catch (e: any) {
      a = { state: 'waiting', reason: `read failed: ${String(e?.shortMessage || e?.message || e).slice(0, 120)}`, status: 'UNKNOWN', retryAfter: 5, observed: {} };
    }
    const key = a.state + '|' + a.status + '|' + ('reason' in a ? a.reason.replace(/\d+s safety/, 's safety') : '');
    if (key !== last) { opts.log?.(a); last = key; }
    if (a.state !== 'waiting') return a;
    if (Date.now() > end) return a;
    await new Promise((res) => setTimeout(res, Math.min(5, Math.max(1, a.retryAfter)) * 1000));
  }
}
