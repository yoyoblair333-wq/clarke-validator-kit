// Transaction Autopsy: pure lookup, timeline reconstruction and plain-English verdicts for one GenLayer transaction.
// No DOM access in this file, so it runs unchanged in the browser bundle and in the node tests.
//
// Two very different sources, one shape of answer:
//   * Studionet (chain 61999, https://studio.genlayer.com/api): eth_getTransactionByHash returns the whole GenLayer
//     transaction, including every consensus attempt (consensus_history.consensus_results), each one with the leader's
//     receipt and output, each validator's vote and node labels, Studio's monitoring timestamps, and the fee record
//     (data.fee_accounting). Field meanings follow clarke-validator-kit integrations/genlayer-mcp src/studio.ts (its
//     explain logic), research/studio-validators (an "idle" vote is a validator cancelled once the majority was fixed,
//     CONSENSUS_VALIDATOR_QUORUM_REACHED), research/gas-simulator-scenarios (appeal rounds, bonds, settlements) and
//     research/equivalence-benchmark (one leader execution is one round's fee; free text under strict_eq stalls).
//     Round labels are genlayer-studio backend/consensus/types.py ConsensusRound.
//   * Bradbury and Clarke (chain 4221, https://rpc.testnet-chain.genlayer.com): the stored record is
//     getStoredTransactionDataLight (src/contracts/core.mjs, the read genlayer-js getTransaction makes), and the life of
//     the transaction is the ConsensusMain event log filtered on topic1 = txId, decoded by src/appeals/core.mjs (which
//     itself reuses the consensus and validator decoders). Rounds and appeal outcomes come from replayTx/analyseAppeal
//     there; RPC pacing is createRpc from src/consensus/core.mjs (one request at a time, 250 ms apart) and the bounded
//     log scanner is scanRange from src/chooser/core.mjs.
// What this file adds: hash/URL parsing, network auto-detection, block-at-time search, the per-step timeline for both
// sources, fee ratios relative to one round (base units only, never money), equivalence principles visible in the
// contract source, and the verdict rules (documented next to verdict()).
import { decodeFunctionResult } from 'viem';
import { abi as GLABI } from 'genlayer-js';
import { transactionsStatusNumberToName, voteTypeNumberToName } from 'genlayer-js/types';
import { createRpc, hex, DEFAULT_RPC, RESULT_NAME, VOTE_CLASS, TimeIndex } from '../consensus/core.mjs';
import { decodeLog as decodeChainLog, replayTx, CONTEXT_FETCH_TOPICS, mergeEvents } from '../appeals/core.mjs';
import { scanRange } from '../chooser/core.mjs';
import * as K from '../contracts/core.mjs';

export { createRpc, DEFAULT_RPC, RESULT_NAME, TimeIndex };
export const VERSION = '1.0.0';
export const STUDIO_RPC = 'https://studio.genlayer.com/api';
export const STUDIO_CHAIN_ID = 61999;
export const CHAIN_ID = 4221;

export const NETS = {
  studionet: { key: 'studionet', name: 'Studionet', kind: 'studio', chainId: STUDIO_CHAIN_ID, rpc: STUDIO_RPC },
  bradbury: { key: 'bradbury', name: 'Bradbury', kind: 'chain', chainId: CHAIN_ID, rpc: DEFAULT_RPC, ...K.DEPLOYMENTS.bradbury },
  clarke: { key: 'clarke', name: 'Clarke', kind: 'chain', chainId: CHAIN_ID, rpc: DEFAULT_RPC, ...K.DEPLOYMENTS.clarke },
};
export const CHAIN_DEPS = ['bradbury', 'clarke'];

const KIT = 'https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main';
export const LINKS = {
  preflight: { href: `${KIT}/tools/preflight`, label: 'preflight: will validators agree on a contract?' },
  benchmark: { href: `${KIT}/research/equivalence-benchmark`, label: 'Equivalence benchmark (408 studionet transactions)' },
  appeals: { href: 'appeals.html', label: 'Appeals Explorer' },
  idle: { href: `${KIT}/research/studio-validators`, label: 'Why Studio validators show "idle"' },
  feeLab: { href: `${KIT}/research/gas-simulator-scenarios`, label: 'Fee and appeal scenarios forced on studionet' },
};

// Curated one-click demos. Every hash comes from data saved in clarke-validator-kit; the studionet ones are replayed
// from captured receipts in test/fixtures/autopsy-studionet.json, the chain ones are real chain-4221 EVM hashes.
export const EXAMPLES = [
  { net: 'studionet', hash: '0x2318af5be292cb88d6f9f29011a427fec6512f476a2fffef051980948061ed36', label: 'Stalled on free AI text', tone: 'bad', source: 'research/equivalence-benchmark (summarize, strict_eq)' },
  { net: 'studionet', hash: '0x6f3f7153ac8cece18840429357b47081c7d34f172f8126d446ee19ca01c86f64', label: 'Accepted in round 1', tone: 'ok', source: 'research/equivalence-benchmark (price, non-comparative)' },
  { net: 'studionet', hash: '0x34c4586cd46a96482b3a3a4dd19c90bdc2d8fe782423990fb86dc30dce3303c2', label: 'Rotated, then accepted', tone: 'warn', source: 'research/equivalence-benchmark (classify, comparative)' },
  { net: 'studionet', hash: '0xe748d7d39bfe2b74e508ea7efffae6c1f69661ad35cda677c7d92e1abf0219f9', label: 'Appeal overturned it', tone: 'warn', source: 'research/gas-simulator-scenarios S07' },
  { net: 'studionet', hash: '0xc30c2a95e14230bf5b48d96c744eb929cb7e9a23a2084bee837c05156a40395d', label: 'Appeal upheld it', tone: 'ok', source: 'research/gas-simulator-scenarios S06' },
  { net: 'studionet', hash: '0x327471189473e4bf4d562b488914a115da953ca22568f876c188830135d8071c', label: 'Undetermined, then rescued', tone: 'ok', source: 'research/gas-simulator-scenarios S08' },
  { net: 'studionet', hash: '0x5967ee9d933c3f4ee5b9e0cbfd9a81b4bb62e893a23191a342e4ba45b2d823cd', label: 'Leader timed out', tone: 'bad', source: 'research/gas-simulator-scenarios S10' },
  { net: 'studionet', hash: '0x22565a583d58ad94e9dfebe77ad9bddde9e5df80101dbec8a8a7c978f20bf202', label: 'Agreed on a rollback', tone: 'warn', source: 'integrations/glevm live evidence #13' },
  { net: 'bradbury', hash: '0xedc223ca57d8f5127fadd8d3147df3ddde6533094d067ff37db21e0f7e89ccc0', label: 'Bradbury: appeal upheld', tone: 'info', source: 'Appeals Explorer, live Bradbury data, Dec 3 2026' },
];

// ------------------------------------------------------------------------------------------------
// Input
// ------------------------------------------------------------------------------------------------
/**
 * Free text -> { hash, net, error }. Accepts a bare hash, this page's own link (?tx=&net=), the dashboard explorer's
 * #/gltx/<id>/<dep> and #/tx/<hash>, explorer-studio.genlayer.com/tx/<hash> and scan.testnet-chain.genlayer.com/tx/<hash>.
 * `net` is a key of NETS, 'chain' (either chain-4221 deployment) or null (auto).
 */
export function parseInput(s) {
  const str = String(s ?? '').trim();
  if (!str) return { hash: null, net: null, error: 'Paste a transaction hash (0x followed by 64 hex characters).' };
  let net = null;
  if (/^https?:\/\//i.test(str)) {
    try {
      const u = new URL(str);
      const q = u.searchParams.get('tx');
      if (q) { const inner = parseInput(q); const n = u.searchParams.get('net'); return { ...inner, net: NETS[n] ? n : inner.net }; }
      if (/explorer-studio|studio\.genlayer/i.test(u.hostname)) net = 'studionet';
      else if (/testnet-chain/i.test(u.hostname)) net = 'chain';
    } catch { /* not a URL after all */ }
  }
  const g = str.match(/gltx\/(0x[0-9a-fA-F]{64})(?:\/(bradbury|clarke))?/i);
  if (g) return { hash: g[1].toLowerCase(), net: g[2] ? g[2].toLowerCase() : 'chain', error: null };
  const m = str.match(/0x[0-9a-fA-F]+/);
  if (!m) return { hash: null, net, error: 'No hex hash found. A transaction hash is 0x followed by 64 hex characters.' };
  const h = m[0];
  if (h.length === 66) return { hash: h.toLowerCase(), net, error: null };
  if (h.length === 42) return { hash: null, net, error: 'That is an address (40 hex characters), not a transaction hash. Open it in the Explorer or Validator profiles instead.' };
  return { hash: null, net, error: `That hash has ${h.length - 2} hex characters after 0x; a transaction hash has 64.` };
}

/** Lookup order for a network choice: 'auto' tries studionet and both chain-4221 deployments. */
export function lookupOrder(choice) {
  if (NETS[choice]) return [choice];
  if (choice === 'chain') return [...CHAIN_DEPS];
  return ['studionet', ...CHAIN_DEPS];
}

// ------------------------------------------------------------------------------------------------
// Small helpers
// ------------------------------------------------------------------------------------------------
const lc = (s) => (s ? String(s).toLowerCase() : null);
const num = (x) => { if (x == null || x === '') return null; const n = Number(x); return Number.isFinite(n) ? n : null; };
const big = (x) => { try { return x == null || x === '' ? null : BigInt(typeof x === 'number' ? Math.round(x) : String(x)); } catch { return null; } };
export const short = (a, x = 6, y = 4) => (a && a.length > x + y + 1 ? `${a.slice(0, x)}…${a.slice(-y)}` : a || '');
const b64bytes = (s) => { const bin = atob(String(s)); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; };
const utf8 = (u) => new TextDecoder().decode(u);
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const nth = (n) => (['zeroth', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth'][n] || `${n}th`);
export const words = (n) => (n >= 0 && n <= 10 ? ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'][n] : String(n));

/** JSON-safe copy of an SDK-decoded value (bigint, Map, Uint8Array, Address). Same rules as genlayer-mcp studio.ts plain(). */
export function plain(v, depth = 0) {
  if (depth > 12) return '[too deep]';
  if (typeof v === 'bigint') return v >= BigInt(Number.MIN_SAFE_INTEGER) && v <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(v) : v.toString();
  if (v instanceof Map) return Object.fromEntries([...v.entries()].map(([k, x]) => [String(k), plain(x, depth + 1)]));
  if (v instanceof Uint8Array) return '0x' + [...v].map((b) => b.toString(16).padStart(2, '0')).join('');
  if (Array.isArray(v)) return v.map((x) => plain(x, depth + 1));
  if (v && typeof v === 'object') {
    if (v.constructor?.name === 'Address' && typeof v.toString === 'function') return String(v);
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, plain(x, depth + 1)]));
  }
  return v;
}
const show = (v) => (v == null ? '' : typeof v === 'string' ? v : JSON.stringify(v));

/** Studio calldata (base64 GenVM calldata) -> { method, args, kwargs }, as genlayer-mcp decodeStudioCalldata. */
export function decodeCalldata(base64) {
  if (!base64) return { method: null, args: null, kwargs: null };
  try {
    const d = GLABI.calldata.decode(b64bytes(base64));
    const get = (k) => (d instanceof Map ? d.get(k) : d?.[k]);
    const kw = {};
    if (d instanceof Map) for (const [k, v] of d) if (k !== '' && k !== 'args') kw[k] = plain(v);
    const m = get('');
    return { method: typeof m === 'string' ? m : null, args: Array.isArray(get('args')) ? plain(get('args')) : null, kwargs: Object.keys(kw).length ? kw : null };
  } catch { return { method: null, args: null, kwargs: null }; }
}

/** Result codes of the first byte of a receipt result, as genlayer-js 2.2.0 resultToUserFriendlyJson reads them. */
export const RESULT_CODES = { 0: 'return', 1: 'rollback', 2: 'contract_error', 3: 'error', 4: 'none', 5: 'no_leaders' };
/** A base64 receipt result -> { status, value, text }. `text` is what the page shows (a string as is, anything else as JSON). */
export function decodeResult(base64) {
  if (!base64) return { status: null, value: null, text: '' };
  try {
    const bytes = b64bytes(base64);
    if (!bytes.length) return { status: null, value: null, text: '' };
    const status = RESULT_CODES[bytes[0]] ?? 'unknown';
    if (bytes[0] === 0) { const value = plain(GLABI.calldata.decode(bytes.subarray(1))); return { status, value, text: show(value) }; }
    if (bytes[0] === 1 || bytes[0] === 2) { const text = utf8(bytes.subarray(1)); return { status, value: text, text }; }
    return { status, value: null, text: '' };
  } catch { return { status: 'undecodable', value: null, text: '' }; }
}

/** "summarize(\"Northwind…\", \"strict\")" with long strings cut. */
export function callSignature(method, args, max = 48) {
  if (!method) return null;
  const a = (args || []).slice(0, 6).map((v) => { const s = typeof v === 'string' ? JSON.stringify(v.length > max ? `${v.slice(0, max - 1)}…` : v) : show(v); return s.length > max + 2 ? `${s.slice(0, max)}…` : s; });
  return `${method}(${a.join(', ')}${(args || []).length > 6 ? ', …' : ''})`;
}

/** Base units -> "3.19 × 10¹⁴" (or plain digits below 10⁶). Never a money value. */
export function baseUnits(x) {
  const b = big(x); if (b == null) return '–';
  const neg = b < 0n; const s = (neg ? -b : b).toString();
  if (s.length <= 6) return (neg ? '−' : '') + Number(s).toLocaleString('en-US');
  const sup = { 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹' };
  const e = s.length - 1; const m = `${s[0]}.${s.slice(1, 3)}`.replace(/\.?0+$/, '');
  return `${neg ? '−' : ''}${m} × 10${String(e).split('').map((d) => sup[d]).join('')}`;
}
/** total / one as a ratio with one decimal ("4.0×"), from bigints. */
export function ratio(total, one) { const t = big(total); const o = big(one); if (t == null || o == null || o === 0n) return null; return Number((t * 1000n) / o) / 1000; }

/** Seconds -> "4.1 s" / "3 min 12 s" / "2 h 5 min". */
export function duration(sec) {
  if (sec == null || !Number.isFinite(sec)) return null;
  const neg = sec < 0; const x = Math.abs(sec);
  let out;
  if (x < 10) out = `${(Math.round(x * 10) / 10).toFixed(1)} s`;
  else if (x < 90) out = `${Math.round(x)} s`;
  else if (x < 5400) { const m = Math.floor(x / 60); const s = Math.round(x % 60); out = s ? `${m} min ${s} s` : `${m} min`; } else if (x < 172800) { const h = Math.floor(x / 3600); const m = Math.round((x % 3600) / 60); out = m ? `${h} h ${m} min` : `${h} h`; } else out = `${(x / 86400).toFixed(1)} days`;
  return neg ? `−${out}` : out;
}

// ------------------------------------------------------------------------------------------------
// Equivalence principles visible in contract source
// ------------------------------------------------------------------------------------------------
export const PRINCIPLE_TAGS = ['strict_eq', 'comparative', 'non-comparative', 'custom validator'];
/** The source of `method` plus every function it calls by name (self.x( or x(), up to three levels deep. */
export function reachableSource(src, method) {
  const s = String(src || ''); if (!s || !method) return '';
  const lines = s.split('\n'); const defs = K.methods(s);
  const body = (d) => { const k = defs.indexOf(d); let end = lines.length; for (let j = k + 1; j < defs.length; j++) if (defs[j].indent <= d.indent) { end = defs[j].line - 1; break; } return lines.slice(d.line - 1, end).join('\n'); };
  const byName = new Map(); for (const d of defs) if (!byName.has(d.name)) byName.set(d.name, d);
  const start = byName.get(method); if (!start) return '';
  const seen = new Set([start.name]); let frontier = [start]; const parts = [body(start)];
  for (let depth = 0; depth < 3 && frontier.length; depth++) {
    const next = [];
    for (const d of frontier) for (const m of body(d).matchAll(/(?:self\.|\b)([A-Za-z_]\w*)\s*\(/g)) { const f = byName.get(m[1]); if (f && !seen.has(f.name)) { seen.add(f.name); next.push(f); parts.push(body(f)); } }
    frontier = next;
  }
  return parts.join('\n');
}
/** { contract: tags, method: tags|null, llm, web } from contracts/core features(). Null without source. */
export function principlesFrom(src, method) {
  if (!src) return null;
  const pick = (f) => f.tags.filter((t) => PRINCIPLE_TAGS.includes(t));
  const all = K.features(src);
  const reach = method ? reachableSource(src, method) : '';
  const fm = reach ? K.features(reach) : null;
  return { contract: pick(all), method: fm ? pick(fm) : null, methodName: method || null, llm: fm ? fm.llm : all.llm, web: fm ? fm.web : all.web };
}

// ------------------------------------------------------------------------------------------------
// Studionet
// ------------------------------------------------------------------------------------------------
const DECISIONS = ['ACCEPTED', 'UNDETERMINED', 'LEADER_TIMEOUT', 'VALIDATORS_TIMEOUT', 'CANCELED'];
/** genlayer-studio ConsensusRound labels -> what the round's ending means. */
export const ROUND_OUTCOME = {
  Accepted: { text: 'Accepted', tone: 'ok' },
  'Leader Rotation': { text: 'Rejected, so the leader was rotated', tone: 'warn' },
  Undetermined: { text: 'Undetermined: rejected with no rotation left', tone: 'bad' },
  'Leader Timeout': { text: 'Leader timed out', tone: 'bad' },
  'Validators Timeout': { text: 'Validators timed out', tone: 'bad' },
  'Leader Rotation Appeal': { text: 'Appeal round: leader rotated', tone: 'warn' },
  'Validator Appeal Successful': { text: 'Appeal succeeded: the panel rejected the decision', tone: 'warn' },
  'Validator Appeal Failed': { text: 'Appeal failed: the panel upheld the decision', tone: 'ok' },
  'Leader Appeal Successful': { text: "Appeal succeeded: a new leader's result was accepted", tone: 'ok' },
  'Leader Appeal Failed': { text: 'Appeal failed: still no agreement', tone: 'bad' },
  'Leader Timeout Appeal Successful': { text: 'Appeal succeeded after the leader timeout', tone: 'ok' },
  'Leader Timeout Appeal Failed': { text: 'Appeal after the leader timeout failed', tone: 'bad' },
  'Validator Timeout Appeal Successful': { text: 'Appeal succeeded after the validators timeout', tone: 'ok' },
  'Validators Timeout Appeal Failed': { text: 'Appeal after the validators timeout failed', tone: 'bad' },
};
const VOTE_TONE = { agree: 'ok', disagree: 'bad', timeout: 'warn', idle: 'muted', deterministic_violation: 'bad' };

function nodeInfo(nc) {
  const p = nc?.primary_model || null;
  return { addr: lc(nc?.address), model: p?.model ?? nc?.model ?? null, provider: p?.provider ?? nc?.provider ?? null, fallback: nc?.secondary_model?.model ?? null };
}
function errorOf(r) {
  const g = r?.genvm_result; if (!g || typeof g !== 'object') return null;
  return g.error_code || (g.stderr ? String(g.stderr).slice(0, 300) : null);
}
function studioVote(x, self = false) {
  const n = nodeInfo(x.node_config);
  const vote = x.vote == null ? null : String(x.vote).toLowerCase();
  const err = errorOf(x);
  let note = null;
  if (vote === 'idle' && err === 'CONSENSUS_VALIDATOR_QUORUM_REACHED') note = 'stopped early: the majority was already decided';
  else if (vote === 'idle') note = 'idle';
  else if (vote === 'timeout') note = 'ran out of time';
  else if (x.execution_result && x.execution_result !== 'SUCCESS' && err) note = err;
  return { ...n, vote, self, ms: num(x.processing_time), execution: x.execution_result || null, note, cancelled: err === 'CONSENSUS_VALIDATOR_QUORUM_REACHED', nondetDisagree: x.nondet_disagree ?? null };
}
const tallyOf = (vs) => { const t = { agree: 0, disagree: 0, timeout: 0, idle: 0, other: 0 }; for (const v of vs) { if (v.vote == null) continue; if (v.vote in t) t[v.vote]++; else t.other++; } return t; };
export function tallyText(t, { idle = true } = {}) {
  const parts = [];
  for (const k of ['agree', 'disagree', 'timeout', 'idle', 'other']) if (t[k] && (idle || k !== 'idle')) parts.push(`${t[k]} ${k === 'idle' ? 'stopped early' : k === 'other' ? 'other' : k}`);
  return parts.join(', ') || 'no votes';
}
function decodeEq(eq) {
  if (!eq || typeof eq !== 'object') return [];
  return Object.entries(eq).map(([k, v]) => ({ block: Number(k), ...decodeResult(v) })).sort((a, b) => a.block - b.block);
}
function studioCreated(t) {
  const c = num(t?.created_timestamp); if (c != null) return c;
  const p = t?.created_at ? Date.parse(t.created_at) : NaN; return Number.isFinite(p) ? p / 1000 : null;
}

/** One raw studionet transaction (eth_getTransactionByHash result) + optional contract source -> the autopsy. */
export function analyzeStudio(t, { code = null } = {}) {
  const deploy = !!(t?.data?.contract_code) || t?.type === 1;
  const call = deploy ? { method: null, args: null } : decodeCalldata(t?.data?.calldata);
  const ctor = deploy ? decodeCalldata(t?.data?.calldata) : null;
  const ch = t?.consensus_history || {};
  const fa = t?.data?.fee_accounting || {};
  const created = studioCreated(t);
  const rounds = (ch.consensus_results || []).map((r, i) => {
    const Lr = (r.leader_result || []).find((x) => x?.mode === 'leader') || null;
    const LV = (r.leader_result || []).find((x) => x?.mode === 'validator') || null;
    const label = r.consensus_round || null;
    const mon = r.monitoring || {};
    const sc = r.status_changes || [];
    const decision = [...sc].reverse().find((s) => DECISIONS.includes(s)) || null;
    const votes = [...(LV ? [studioVote(LV, true)] : []), ...(r.validator_results || []).map((x) => studioVote(x))];
    const leader = Lr ? { ...nodeInfo(Lr.node_config), ms: num(Lr.processing_time), execution: Lr.execution_result || null, output: decodeResult(Lr.result), eq: decodeEq(Lr.eq_outputs), error: errorOf(Lr) } : null;
    const tms = Object.entries(mon).filter(([k, v]) => !k.includes('.') && typeof v === 'number').map(([, v]) => v);
    return {
      index: i, label, appeal: /Appeal/.test(label || ''), leader, votes, tally: tallyOf(votes), seats: votes.length,
      outcome: ROUND_OUTCOME[label] || { text: label || 'not recorded', tone: 'muted' }, decision,
      times: {
        start: tms.length ? Math.min(...tms) : null, pending: num(mon.PENDING), proposing: num(mon.PROPOSING), leaderEnd: num(mon['PROPOSING.LEADER.RUN_END']) ?? num(mon['PROPOSING.LEADER.EXECUTION_FINISHED']),
        committing: num(mon.COMMITTING), revealing: num(mon.REVEALING), decided: decision ? num(mon[decision]) : null, end: tms.length ? Math.max(...tms) : null,
      },
    };
  });
  // Why each round started: the previous round's label (round labels describe how a round ended).
  rounds.forEach((r, i) => {
    const prev = rounds[i - 1];
    r.kind = r.appeal ? (r.leader ? 'leader-appeal' : 'validator-appeal') : i === 0 ? 'first' : prev && /Rotation/.test(prev.label || '') ? 'rotation' : prev && /Appeal Successful/.test(prev.label || '') ? 'reproposal' : prev && /Timeout/.test(prev.label || '') ? 'retry' : 'next';
  });

  // Appeals: the k-th appeal round <-> the k-th bond and its settlement (fee_accounting, research/gas-simulator-scenarios).
  const bonds = (fa.appeal_bonds || []).map((b, k) => ({ k, amount: b.amount ?? null, appealer: lc(b.appealer), jury: num(b.juryCount), status: b.status || null }));
  const settles = fa.appeal_bond_settlements || [];
  const appealRounds = rounds.filter((r) => r.appeal);
  const appeals = appealRounds.map((r, k) => {
    const b = bonds[k] || null; const s = settles.find((x) => Number(x.bondIndex) === k) || settles[k] || null;
    const before = rounds.slice(0, r.index).reverse().find((x) => !x.appeal && x.label)?.label ?? null;
    const success = /Appeal Successful/.test(r.label || ''); const failed = /Appeal Failed/.test(r.label || '');
    return { round: r.index, kind: r.leader ? 'leader' : 'validator', label: r.label, before, outcome: success ? 'overturned' : failed ? 'kept' : 'open',
      appellant: b?.appealer ?? s?.appealer?.toLowerCase?.() ?? null, bond: b?.amount ?? s?.amount ?? null, payout: s?.payout ?? null, settlement: s?.status ?? null, panel: r.seats, tally: r.tally, at: r.times.start };
  });
  const refundedAppeals = (fa.refunds || []).filter((x) => x.reason === 'appeal_committee_unavailable').map((x) => ({ amount: x.amount }));

  const status = t?.status || null;
  const latest = ch.latestDecision || null;
  const finalAt = num(ch.current_monitoring?.FINALIZED) ?? (status === 'FINALIZED' ? num(latest?.appealDeadline) : null);
  const lastRound = rounds[rounds.length - 1] || null;
  const finalLeader = [...rounds].reverse().find((r) => r.leader)?.leader || null;
  const outcomeOf = (lab) => (lab == null ? null : /Accepted|Appeal Successful/.test(lab) && !/Failed/.test(lab) ? 'accepted' : lab);
  const decidedLabel = latest?.status || lastRound?.decision || null;
  const outcome = status === 'CANCELED' ? 'cancelled' : decidedLabel === 'ACCEPTED' ? 'accepted' : decidedLabel === 'UNDETERMINED' ? 'undetermined' : decidedLabel === 'LEADER_TIMEOUT' ? 'leader_timeout' : decidedLabel === 'VALIDATORS_TIMEOUT' ? 'validators_timeout' : outcomeOf(lastRound?.label) === 'accepted' ? 'accepted' : 'pending';

  // Fees: one round = the receipt fee of the first leader execution (research/equivalence-benchmark: flat per round).
  const attempts = (fa.historical_execution_attempts || fa.execution_fee_report?.historicalReceiptFees?.attempts || []).map((a) => ({ round: num(a.round), attempt: num(a.attempt), fee: big(a.receiptFee), leaderTimeout: !!a.leaderTimeout }));
  const total = big(t?.fees?.consumed?.executionConsumed ?? fa.execution_fee_consumed);
  const one = attempts.find((a) => a.fee != null && a.fee > 0n)?.fee ?? null;
  const fees = {
    total: total != null ? total.toString() : null, oneRound: one != null ? one.toString() : null, ratio: one ? ratio(total, one) : null, executions: attempts.length,
    timeUnits: (fa.settlement_rounds || []).map((x) => ({ round: num(x.round), rule: x.rule || null, outcome: x.outcome || null, units: num(x.timeUnitAmount), rotations: num(x.rotations) })),
    fundedRotations: Array.isArray(fa.fees_distribution?.rotations) ? num(fa.fees_distribution.rotations[0]) : Array.isArray(t?.fees?.distribution?.rotations) ? num(t.fees.distribution.rotations[0]) : null,
    bonds: appeals.filter((a) => a.bond != null).map((a) => ({ round: a.round, bond: a.bond, payout: a.payout, settlement: a.settlement })), refundedAppeals,
    unit: 'base units', timeUnitNote: 'time units: the leader and validator allocations the fee record settles per round',
  };

  const principles = principlesFrom(code, deploy ? null : call.method);
  const model = {
    net: 'studionet', netName: NETS.studionet.name, id: lc(t?.hash || t?.tx_id), evmHash: null,
    kind: deploy ? 'deploy' : 'call', contract: lc(t?.to_address || t?.recipient), sender: lc(t?.from_address || t?.sender),
    method: call.method, args: call.args, signature: deploy ? null : callSignature(call.method, call.args), ctorArgs: ctor?.args ?? null,
    status, resultName: t?.result_name || null, execution: t?.txExecutionResultName || null, leaderOnly: !!t?.leader_only, mode: t?.execution_mode || null,
    outcome, final: status === 'FINALIZED' || status === 'CANCELED',
    finalOutput: finalLeader?.output || null,
    rounds, appeals, refundedAppeals, fees, principles,
    times: { created, firstDecision: rounds.find((r) => r.times.decided != null)?.times.decided ?? null, decided: num(latest?.materializedAt) ?? lastRound?.times.decided ?? null, appealDeadline: num(latest?.appealDeadline), finalized: finalAt },
    initialValidators: num(t?.num_of_initial_validators),
    gaps: [],
  };
  if (!rounds.length) model.gaps.push('This transaction has no consensus attempt recorded yet.');
  if (principles == null && !deploy) model.gaps.push('The contract source could not be read, so its equivalence principle is not shown.');
  model.steps = studioSteps(model);
  model.verdict = verdict(model);
  return model;
}

/** The timeline: one step per lifecycle event, grouped by round. Times are Studio's own clock (seconds). */
export function studioSteps(m) {
  const S = [];
  const what = m.kind === 'deploy' ? `deployed a contract${m.contract ? ` at ${short(m.contract)}` : ''}` : m.signature ? `called ${m.signature}${m.contract ? ` on ${short(m.contract)}` : ''}` : 'sent a transaction';
  S.push({ kind: 'submitted', round: null, t: m.times.created, block: null, who: m.sender, title: 'Submitted', text: `${short(m.sender) || 'The sender'} ${what}.${m.leaderOnly ? ' Sent in leader-only mode: no validator re-runs it.' : ''}`, tone: 'info' });
  let appealNo = 0;
  for (const r of m.rounds) {
    const n = r.index + 1;
    if (r.kind === 'first') S.push({ kind: 'activated', round: r.index, t: r.times.pending ?? r.times.proposing, block: null, who: r.leader?.addr || null, title: 'Activated', text: r.seats ? `Picked up for consensus: a committee of ${r.seats} was seated${r.leader ? `, led by ${short(r.leader.addr)}` : ''}.` : `Picked up for consensus${r.leader ? `; ${short(r.leader.addr)} leads` : ''}.`, tone: 'info' });
    else if (r.appeal) {
      const a = m.appeals.find((x) => x.round === r.index); appealNo++;
      S.push({ kind: 'appeal', round: r.index, t: r.times.start, block: null, who: a?.appellant || null, title: `Appeal ${appealNo} filed`, text: `${a?.appellant ? short(a.appellant) : 'Someone'} appealed the ${(a?.before || 'previous').toLowerCase()} decision${a?.bond != null ? ` with a bond of ${Number(a.bond).toLocaleString('en-US')} units` : ''}. ${r.leader ? `A new leader (${short(r.leader.addr)}) re-runs it with a panel of ${r.seats}.` : `A fresh panel of ${r.seats} validators votes on the existing result.`}`, tone: 'warn' });
    } else S.push({ kind: 'rotation', round: r.index, t: r.times.start, block: null, who: r.leader?.addr || null, title: r.kind === 'reproposal' ? 'New proposal after the appeal' : 'Leader rotated', text: r.kind === 'reproposal' ? `The appeal overturned the decision, so a new leader (${short(r.leader?.addr)}) runs the transaction again.` : `A new leader (${short(r.leader?.addr)}) takes over and runs it again (attempt ${n}).`, tone: 'warn' });

    if (r.leader) {
      const timedOut = r.decision === 'LEADER_TIMEOUT';
      const ran = r.times.proposing != null && (timedOut ? r.times.decided : r.times.leaderEnd) != null ? (timedOut ? r.times.decided : r.times.leaderEnd) - r.times.proposing : r.leader.ms != null ? r.leader.ms / 1000 : null;
      S.push({ kind: 'proposal', round: r.index, t: timedOut ? r.times.decided : r.times.leaderEnd ?? r.times.committing, block: null, who: r.leader.addr, title: timedOut ? 'Leader timed out' : 'Leader proposed a result',
        text: timedOut ? `The leader ran for ${duration(ran) || 'its whole time limit'} without producing a result.` : `Ran in ${duration(r.leader.ms != null ? r.leader.ms / 1000 : ran) || 'an unrecorded time'}${r.leader.output?.status ? `; execution ended with "${r.leader.output.status}"` : ''}.`,
        model: r.leader.model, provider: r.leader.provider, output: timedOut ? null : r.leader.output, eq: r.leader.eq, tone: timedOut ? 'bad' : r.leader.output?.status && r.leader.output.status !== 'return' ? 'warn' : 'info' });
    }
    if (r.votes.length) {
      const ran = r.votes.filter((v) => !v.cancelled && v.vote !== 'idle').length;
      S.push({ kind: 'commits', round: r.index, t: r.times.committing, block: null, who: null, title: r.appeal && !r.leader ? 'Panel re-checked the result' : 'Validators re-ran it', text: `${plural(r.seats, 'seat')}: ${ran} finished${r.tally.idle ? `, ${r.tally.idle} stopped early once the majority was certain` : ''}${r.tally.timeout ? `, ${r.tally.timeout} ran out of time` : ''}.`, tone: 'info' });
      S.push({ kind: 'reveals', round: r.index, t: r.times.revealing, block: null, who: null, title: 'Votes revealed', text: tallyText(r.tally), votes: r.votes, tally: r.tally, tone: r.tally.agree > r.seats / 2 ? 'ok' : 'bad' });
    }
    if (r.label && r.decision !== 'LEADER_TIMEOUT') S.push({ kind: 'decision', round: r.index, t: r.times.decided ?? r.times.revealing ?? r.times.end, block: null, who: null, title: r.outcome.text, text: decisionText(r), tone: r.outcome.tone, label: r.label });
  }
  for (const x of m.refundedAppeals) S.push({ kind: 'appeal', round: null, t: null, block: null, who: null, title: 'Appeal admitted, then refunded', text: `An appeal was filed but no committee could be formed for it, so its bond (${Number(x.amount).toLocaleString('en-US')} units) was refunded.`, tone: 'warn' });
  if (m.final) S.push({ kind: m.status === 'CANCELED' ? 'cancelled' : 'finalized', round: null, t: m.times.finalized, block: null, who: null, title: m.status === 'CANCELED' ? 'Cancelled' : 'Finalized', text: m.status === 'CANCELED' ? 'The transaction was cancelled.' : `The appeal window closed${m.times.decided != null && m.times.finalized != null ? ` ${duration(m.times.finalized - m.times.decided)} after the last decision` : ''}; the outcome is final.`, tone: m.status === 'CANCELED' ? 'bad' : 'ok' });
  else S.push({ kind: 'now', round: null, t: null, block: null, who: null, title: `Now: ${m.status || 'unknown'}`, text: 'Not final yet. Reload to follow it.', tone: 'info' });
  return S;
}
function decisionText(r) {
  const t = r.tally; const voted = t.agree + t.disagree + t.timeout + t.other;
  switch (r.label) {
    case 'Accepted': return `${t.agree} of ${voted} finished votes agreed with the leader's result.`;
    case 'Leader Rotation': return `${t.disagree} of ${voted} finished votes disagreed, so the result was rejected and a new leader takes over.`;
    case 'Undetermined': return `${t.disagree} of ${voted} finished votes disagreed and no rotation was left, so no result was accepted.`;
    case 'Validators Timeout': return `${t.timeout} of ${r.seats} seats timed out, so there was no majority to decide.`;
    case 'Validator Appeal Successful': return `${t.disagree} of ${voted} finished panel votes disagreed with the decision, so it is set aside and the transaction is proposed again.`;
    case 'Validator Appeal Failed': return `${t.agree} of ${voted} finished panel votes agreed with the decision, so it stands.`;
    case 'Leader Appeal Successful': return `${t.agree} of ${voted} finished votes agreed with the new leader's result.`;
    case 'Leader Appeal Failed': return `${t.disagree} of ${voted} finished votes disagreed with the new leader's result.`;
    default: return r.seats ? tallyText(t) : '';
  }
}

// ------------------------------------------------------------------------------------------------
// Chain 4221 (Bradbury, Clarke)
// ------------------------------------------------------------------------------------------------
/** getStoredTransactionDataLight answer -> contracts/core decodeLight() plus the fields this page also needs. */
export function decodeRecord(data) {
  const rec = K.decodeLight(data);
  const t = decodeLightRaw(data);
  return { ...rec, activator: lc(t.activator), lastLeader: lc(t.lastLeader), activationBlock: Number(t.readStateBlockRange.activationBlock), proposalBlock: Number(t.readStateBlockRange.proposalBlock),
    lastRound: { round: Number(t.lastRound.round), votesCommitted: Number(t.lastRound.votesCommitted), votesRevealed: Number(t.lastRound.votesRevealed), rotationsLeft: Number(t.lastRound.rotationsLeft), result: Number(t.lastRound.result), validators: Number(t.lastRound.validatorsCount) },
    initialRotations: Number(t.initialRotations), queuePosition: Number(t.queuePosition) };
}
function decodeLightRaw(data) { return decodeFunctionResult({ abi: K.ABI.rounds, functionName: 'getStoredTransactionDataLight', data }); }

const VOTE_NAME = (vt) => (vt == null ? null : ({ 1: 'agree', 2: 'agree (on an error)', 3: 'timeout', 4: 'disagree', 5: 'deterministic violation' })[vt] || voteTypeNumberToName[String(vt)]?.toLowerCase() || `vote ${vt}`);
const voteKey = (vt) => (vt === 5 ? 'other' : VOTE_CLASS[vt] || 'other');

/**
 * Decoded ConsensusMain events of one transaction (appeals/core decodeLog shape) + its stored record -> the autopsy.
 * time(b) returns the block's unix seconds or null. Rounds follow replayTx (a round opens at TransactionReceiptProposed
 * or AppealStarted, closes at the VoteRevealed with isLastVote); the leader of a round is the most recent
 * TransactionActivated / leader-change event, as on the consensus page.
 */
export function analyzeChain({ dep, txId, rec = null, events = [], time = () => null, evmHash = null, code = null, head = null, scanned = null }) {
  const evs = [...events].filter((e) => e.e !== 'Undecoded').sort((x, y) => x.b - y.b || x.i - y.i);
  const replay = evs.length ? replayTx(evs, time) : null;
  const T = (b) => (b == null ? null : time(b));
  const S = []; const rounds = [];
  let leader = null; let round = null; let since = []; let appealNo = 0; let submitted = false;
  const sender = rec?.sender && !/^0x0{40}$/.test(rec.sender) ? rec.sender : null;
  const method = rec?.kind === 'call' ? rec.method : null;
  let curI = 0;
  const push = (s) => S.push({ block: null, who: null, round: round ? round.index : null, tone: 'info', i: curI, ...s, t: s.block != null ? T(s.block) : null });
  const openRound = (kind, ev, extra = {}) => {
    round = { index: rounds.length, kind, b: ev.b, leader: kind === 'appeal' ? null : leader, seated: [...(ev.d || [])], commits: [], votes: [], result: null, closeB: null, replaced: [], label: null, ...extra };
    rounds.push(round); return round;
  };
  for (const ev of evs) {
    curI = ev.i ?? 0;
    switch (ev.e) {
      case 'New': if (!submitted) { submitted = true; push({ kind: 'submitted', block: ev.b, who: sender, title: 'Submitted', text: `${sender ? short(sender) : 'The sender'} ${rec?.kind === 'deploy' ? 'deployed a contract' : method ? `called ${method}()` : 'sent a transaction'}${ev.a && !/^0x0{40}$/.test(ev.a) ? ` on ${short(ev.a)}` : ''} (NewTransaction).${rec?.leaderOnly ? ' Leader-only mode: no validator re-runs it.' : ''}` }); } break;
      case 'Activated': {
        const first = !leader; leader = ev.a;
        push({ kind: first ? 'activated' : 'rotation', block: ev.b, who: ev.a, title: first ? 'Activated' : 'New leader activated', text: `${short(ev.a)} was chosen as leader${first ? '' : ` after ${since.length ? since.join(', ') : 'a rotation'}`}.`, tone: first ? 'info' : 'warn' });
        break;
      }
      case 'LeaderRot': case 'LeaderRepl': case 'LeaderIdle': {
        const nl = ev.e === 'LeaderRot' ? ev.a : ev.c; const old = leader; leader = nl || leader;
        const why = ev.e === 'LeaderRot' ? 'rotated' : ev.e === 'LeaderRepl' ? 'replaced' : 'replaced after idleness';
        since.push(`leader ${why}`);
        push({ kind: 'rotation', block: ev.b, who: nl, title: ev.e === 'LeaderRot' ? 'Leader rotated' : ev.e === 'LeaderRepl' ? 'Leader replaced' : 'Idle leader replaced', text: `${old ? `${short(old)} → ` : ''}${short(nl)}.`, tone: 'warn' });
        break;
      }
      case 'LeaderTimeout': since.push('leader timeout'); push({ kind: 'timeout', block: ev.b, who: leader, title: 'Leader timed out', text: `${leader ? short(leader) : 'The leader'} did not propose in time.`, tone: 'bad' }); if (round && round.closeB == null) round.label = 'Leader timeout'; break;
      case 'Proposed': {
        const rot = since.length > 0; since = [];
        openRound(rounds.length === 0 ? 'first' : rot ? 'rotation' : rounds[rounds.length - 1]?.kind === 'appeal' ? 'reproposal' : 'next', ev);
        push({ kind: 'proposal', block: ev.b, who: leader, title: 'Leader proposed a result', text: `${leader ? short(leader) : 'The leader'} proposed a receipt; a committee of ${ev.d?.length || 0} was seated. The output itself is not in on-chain events.`, committee: ev.d || [] });
        break;
      }
      case 'Appeal': {
        appealNo++; since = [];
        openRound('appeal', ev, { appellant: ev.a, bond: ev.bond ?? null });
        push({ kind: 'appeal', block: ev.b, who: ev.a, title: `Appeal ${appealNo} filed`, text: `${short(ev.a)} appealed with a bond of ${baseUnits(ev.bond)} base units; a panel of ${ev.d?.length || 0} validators votes.`, committee: ev.d || [], tone: 'warn' });
        break;
      }
      case 'ValRepl': if (round) { round.seated = round.seated.map((v) => (v === ev.a ? ev.c : v)); if (!round.seated.includes(ev.c)) round.seated.push(ev.c); round.replaced.push({ old: ev.a, now: ev.c, b: ev.b }); } push({ kind: 'replace', block: ev.b, who: ev.c, title: 'Validator replaced', text: `${short(ev.a)} → ${short(ev.c)} (seat refilled).`, tone: 'warn' }); break;
      case 'ActRepl': push({ kind: 'replace', block: ev.b, who: ev.c, title: 'Activator replaced', text: `${short(ev.a)} → ${short(ev.c)}.`, tone: 'warn' }); break;
      case 'Committed': { const r = round || openRound('unknown', { b: ev.b, d: [] }); r.commits.push({ v: ev.a, b: ev.b, i: ev.i ?? 0, last: !!ev.d?.[0] }); break; }
      case 'AllCommitted': break;
      case 'Revealed': {
        const r = round || openRound('unknown', { b: ev.b, d: [] });
        r.votes.push({ addr: ev.a, vt: ev.d[0], vote: VOTE_NAME(ev.d[0]), cls: voteKey(ev.d[0]), b: ev.b, i: ev.i ?? 0 });
        if (ev.d[1]) { r.result = ev.d[2]; r.closeB = ev.b; }
        break;
      }
      case 'Accepted': push({ kind: 'decision', block: ev.b, title: 'Accepted', text: round?.result != null ? `Closed with ${RESULT_NAME[round.result] || `result ${round.result}`}.` : 'TransactionAccepted.', tone: 'ok' }); if (round) round.label = round.label || 'Accepted'; break;
      case 'Undetermined': push({ kind: 'decision', block: ev.b, title: 'Undetermined', text: 'No result reached a majority with rotations left (TransactionUndetermined).', tone: 'bad' }); if (round) round.label = 'Undetermined'; break;
      case 'Finalized': push({ kind: 'finalized', round: null, block: ev.b, title: 'Finalized', text: 'The appeal window closed; the outcome is final (TransactionFinalized).', tone: 'ok' }); break;
      case 'Cancelled': push({ kind: 'cancelled', round: null, block: ev.b, who: ev.a, title: 'Cancelled', text: `Cancelled${ev.a ? ` by ${short(ev.a)}` : ''}.`, tone: 'bad' }); break;
      case 'IdleAccepted': push({ kind: 'decision', block: ev.b, title: 'Idleness processed', text: 'ProcessIdlenessAccepted: the round continued after idle seats were handled.', tone: 'warn' }); break;
      case 'TribReveal': push({ kind: 'reveals', block: ev.b, who: ev.a, title: 'Tribunal vote revealed', text: `${short(ev.a)}: ${VOTE_NAME(ev.d?.[1]) || 'vote'}.`, tone: 'info' }); break;
      case 'BondReturned': push({ kind: 'payout', block: ev.b, who: ev.a, title: 'Appeal bond returned', text: `${baseUnits(ev.amount)} base units to ${short(ev.a)}.`, tone: 'ok' }); break;
      case 'ProfitFailed': push({ kind: 'payout', block: ev.b, who: ev.a, title: 'Appellant payout incomplete', text: `${baseUnits(ev.amount)} base units returned, ${baseUnits(ev.unpaid)} of profit unpaid.`, tone: 'warn' }); break;
      default: break;
    }
  }
  // Fold commits and reveals into one step each per round, placed at their first block.
  for (const r of rounds) {
    if (r.commits.length) {
      const c0 = r.commits.reduce((a, c) => (c.b < a.b || (c.b === a.b && c.i < a.i) ? c : a));
      const b0 = c0.b;
      S.push({ kind: 'commits', round: r.index, block: b0, i: c0.i, t: T(b0), who: null, title: r.kind === 'appeal' ? 'Panel committed votes' : 'Votes committed', text: `${r.commits.length} of ${r.seated.length || '?'} seats committed a hidden vote (VoteCommitted).`, commits: r.commits.map((c) => ({ ...c, t: T(c.b) })), tone: 'info' });
    }
    if (r.votes.length) {
      const v0 = r.votes.reduce((a, c) => (c.b < a.b || (c.b === a.b && c.i < a.i) ? c : a));
      const b0 = v0.b;
      const tally = { agree: 0, disagree: 0, timeout: 0, idle: 0, other: 0 }; for (const v of r.votes) tally[v.cls]++;
      r.tally = tally;
      const missing = r.seated.filter((a) => !r.votes.some((v) => v.addr === a));
      S.push({ kind: 'reveals', round: r.index, block: b0, i: v0.i, t: T(b0), who: null, title: 'Votes revealed', text: `${tallyText(tally)}${missing.length ? `; ${plural(missing.length, 'seat')} did not reveal` : ''}${r.result != null ? `. Closing result: ${RESULT_NAME[r.result] || `result ${r.result}`}.` : '. Round not closed yet.'}`, votes: r.votes.map((v) => ({ addr: v.addr, vote: v.vote, cls: v.cls, block: v.b, t: T(v.b), self: v.addr === r.leader })), tally, tone: r.result === 1 ? 'ok' : r.result == null ? 'info' : 'bad' });
    } else r.tally = { agree: 0, disagree: 0, timeout: 0, idle: 0, other: 0 };
    r.seats = r.seated.length;
    r.outcome = r.result != null ? { text: RESULT_NAME[r.result] || `result ${r.result}`, tone: r.result === 1 ? 'ok' : 'bad' } : r.label ? { text: r.label, tone: 'bad' } : { text: 'Not closed in the events read', tone: 'muted' };
  }
  S.sort((x, y) => (x.block ?? Infinity) - (y.block ?? Infinity) || (x.i ?? 0) - (y.i ?? 0) || order(x.kind) - order(y.kind));
  // Leader changes and timeouts that set up a round belong under that round's header (as on studionet): walk back from
  // each round's opening step over activations, rotations and timeouts.
  for (let k = 0; k < S.length; k++) {
    if (S[k].kind !== 'proposal' && S[k].kind !== 'appeal') continue;
    for (let j = k - 1; j >= 0 && ['activated', 'rotation', 'timeout'].includes(S[j].kind); j--) S[j].round = S[k].round;
  }
  const appeals = (replay?.appeals || []).map((a, k) => ({ round: rounds.filter((r) => r.kind === 'appeal')[k]?.index ?? null, kind: 'validator', before: a.before != null ? RESULT_NAME[a.before] : null, after: a.after != null ? RESULT_NAME[a.after] : null, outcome: a.outcome, appellant: a.appellant, bond: a.bond, payout: a.bondReturned, panel: a.panelSize, tally: a.tally, at: a.ts, changed: a.changed }));

  const status = rec?.statusName || (replay?.status === 'finalized' ? 'FINALIZED' : null);
  const hasEv = (e) => evs.some((x) => x.e === e);
  const outcome = status === 'CANCELED' || hasEv('Cancelled') ? 'cancelled'
    : status === 'LEADER_TIMEOUT' ? 'leader_timeout' : status === 'VALIDATORS_TIMEOUT' ? 'validators_timeout'
      : status === 'UNDETERMINED' ? 'undetermined' : status === 'ACCEPTED' ? 'accepted'
        : status === 'FINALIZED' ? (lastDecisionChain(evs, rounds) || 'accepted') : status ? 'pending' : lastDecisionChain(evs, rounds) || 'pending';
  const firstNew = evs.find((e) => e.e === 'New'); const fin = evs.find((e) => e.e === 'Finalized');
  const firstDec = evs.find((e) => e.e === 'Accepted' || e.e === 'Undetermined' || e.e === 'LeaderTimeout');
  const lastDec = [...evs].reverse().find((e) => e.e === 'Accepted' || e.e === 'Undetermined' || e.e === 'LeaderTimeout');
  const seatsTotal = rounds.reduce((s, r) => s + r.seats, 0);
  const model = {
    net: dep, netName: NETS[dep]?.name || dep, id: lc(txId), evmHash: lc(evmHash),
    kind: rec?.kind === 'deploy' ? 'deploy' : 'call', contract: rec?.recipient && !/^0x0{40}$/.test(rec.recipient) ? rec.recipient : lc(firstNew?.a) || null, sender,
    method, args: null, signature: method ? `${method}(…)` : null,
    status, resultName: rec?.resultName || null, execution: null, leaderOnly: !!rec?.leaderOnly, mode: null,
    outcome, final: status === 'FINALIZED' || status === 'CANCELED' || !!fin,
    finalOutput: null, rounds, appeals, refundedAppeals: [],
    fees: { rounds: rounds.length, proposals: rounds.filter((r) => r.kind !== 'appeal').length, appealRounds: rounds.filter((r) => r.kind === 'appeal').length, seats: seatsTotal, ratio: rounds.length || null,
      bonds: appeals.filter((a) => a.bond != null).map((a) => ({ round: a.round, bond: a.bond, payout: a.payout, settlement: a.payout != null ? 'returned' : null })), unit: 'base units',
      note: 'Fees are not itemised in ConsensusMain events; work is shown as rounds and validator seats, relative to one round.' },
    principles: principlesFrom(code, method),
    times: { created: rec?.created || null, submittedBlock: firstNew?.b ?? null, firstDecision: firstDec ? T(firstDec.b) : null, decided: lastDec ? T(lastDec.b) : null, finalized: fin ? T(fin.b) : null, appealDeadline: null },
    blocks: { submitted: firstNew?.b ?? null, firstDecision: firstDec?.b ?? null, finalized: fin?.b ?? null, head, scanned },
    leaderTimeouts: evs.filter((e) => e.e === 'LeaderTimeout').length, rotations: evs.filter((e) => e.e === 'LeaderRot' || e.e === 'LeaderRepl' || e.e === 'LeaderIdle').length,
    gaps: [],
  };
  if (!firstNew && evs.length) model.gaps.push('The NewTransaction event was not in the scanned range, so the submission step is missing.');
  if (!evs.length) model.gaps.push('No consensus events were found for this transaction in the scanned blocks.');
  if (model.final === false && status && status !== 'FINALIZED') model.gaps.push(`Not final yet (stored status ${status}).`);
  model.steps = S;
  if (!model.final) S.push({ kind: 'now', round: null, t: null, block: head, who: null, title: `Now: ${status || 'in progress'}`, text: 'Not final yet. Reload to follow it.', tone: 'info' });
  model.verdict = verdict(model);
  return model;
}
const ORDER = ['submitted', 'activated', 'rotation', 'timeout', 'appeal', 'proposal', 'replace', 'commits', 'reveals', 'decision', 'payout', 'finalized', 'cancelled', 'now'];
const order = (k) => { const i = ORDER.indexOf(k); return i < 0 ? 99 : i; };
function lastDecisionChain(evs, rounds) {
  const last = [...evs].reverse().find((e) => ['Accepted', 'Undetermined', 'LeaderTimeout', 'Cancelled'].includes(e.e));
  if (!last) return null;
  return last.e === 'Accepted' ? 'accepted' : last.e === 'Undetermined' ? 'undetermined' : last.e === 'LeaderTimeout' ? 'leader_timeout' : 'cancelled';
}

// ------------------------------------------------------------------------------------------------
// Verdict
// ------------------------------------------------------------------------------------------------
const isFreeText = (s) => typeof s === 'string' && (s.trim().split(/\s+/).length >= 6 || s.length > 40);
/**
 * The plain-English verdict. Rules, in order (first match wins; every sentence uses only facts in the model):
 *  1. not final and not decided           -> IN_PROGRESS
 *  2. cancelled                           -> CANCELLED
 *  3. an appeal round exists              -> APPEAL_OVERTURNED (a successful appeal) / APPEAL_KEPT (failed) / APPEAL_OPEN
 *  4. leader timeout                      -> LEADER_TIMEOUT (with "appeal refunded" when the fee record says so)
 *  5. validators timeout                  -> VALIDATORS_TIMEOUT
 *  6. undetermined                        -> STALLED_FREE_TEXT when every leader output is free text, all differ, no
 *                                            validator agreed in any round, and the source (if read) uses strict_eq;
 *                                            STALLED_STABLE when 2+ leaders returned the identical output and still no
 *                                            validator agreed; otherwise STALLED
 *  7. accepted, leader-only               -> LEADER_ONLY
 *  8. accepted, execution rolled back / contract error -> AGREED_ON_ERROR
 *  9. accepted after rotations            -> ROTATED_THEN_ACCEPTED (notes when the leaders' outputs differed)
 * 10. accepted in round 1                 -> ACCEPTED
 */
export function verdict(m) {
  const R = m.rounds || []; const normal = R.filter((r) => !/appeal/.test(r.kind)); const n = normal.length;
  const outputs = normal.map((r) => r.leader?.output?.text ?? null).filter((x) => x != null && x !== '');
  const distinct = new Set(outputs).size;
  const agreeAny = normal.some((r) => (r.tally?.agree || 0) > 0 && r.votes?.some((v) => v.cls ? v.cls === 'agree' && !v.self : v.vote === 'agree' && !v.self));
  const P = m.principles; const strict = P ? (P.method || P.contract).includes('strict_eq') : null;
  const links = []; const notes = [];
  const L = (k) => { if (!links.some((x) => x.href === LINKS[k].href)) links.push(LINKS[k]); };
  const appealLink = () => links.push({ href: m.net === 'studionet' ? LINKS.appeals.href : `${LINKS.appeals.href}?net=${m.net}`, label: `${LINKS.appeals.label}${m.net === 'studionet' ? ' (chain 4221 appeals)' : ''}` });
  const final = m.final; const dec = m.times?.decided != null && m.times?.created != null ? m.times.decided - m.times.created : null;
  const finTxt = final && m.times?.finalized != null && m.times?.decided != null ? ` Final ${duration(m.times.finalized - m.times.decided)} later, when the appeal window closed.` : final ? ' It is final.' : ' The appeal window is still open.';
  const lastSeats = R[R.length - 1];
  const idleNote = R.some((r) => r.tally?.idle) && m.net === 'studionet';
  if (idleNote) { notes.push('"Stopped early" seats are validators Studio cancels once the majority can no longer change; they are recorded as idle.'); L('idle'); }
  if (P && (P.method || P.contract).length) notes.push(`Equivalence principle${(P.method || P.contract).length > 1 ? 's' : ''} in the ${P.method ? `code reachable from ${P.methodName}()` : 'contract source'}: ${(P.method || P.contract).join(', ')}.`);
  const lt = m.leaderTimeouts ?? R.filter((r) => r.decision === 'LEADER_TIMEOUT').length;
  if (lt && m.outcome !== 'leader_timeout') notes.push(`${lt === 1 ? 'One leader' : `${words(lt)} leaders`} timed out before proposing, so leadership rotated.`);
  const out = (code, tone, headline, text) => ({ code, tone, headline, text, notes, links });

  if (m.outcome === 'pending' && !final) return out('IN_PROGRESS', 'info', 'In progress', `Still being decided: currently ${m.status || 'pending'}${R.length ? ` after ${plural(R.length, 'round')}` : ''}. Reload to follow it.`);
  if (m.outcome === 'cancelled') return out('CANCELLED', 'bad', 'Cancelled', 'The transaction was cancelled before a final result.');

  const ap = m.appeals || [];
  if (ap.length) {
    appealLink();
    const a = ap[ap.length - 1]; const who = a.appellant ? short(a.appellant) : 'someone';
    const finalWord = m.outcome === 'accepted' ? 'accepted' : m.outcome === 'undetermined' ? 'undetermined' : m.outcome.replace('_', ' ');
    const after = (o) => { const later = R.filter((r) => r.index > o.round && !/appeal/.test(r.kind)); return later.length ? ` A new leader then re-ran it and the transaction was ${finalWord}.` : o.kind === 'leader' ? '' : ` The transaction ended ${finalWord}.`; };
    const amt = (x) => (m.net === 'studionet' ? `${Number(x).toLocaleString('en-US')} units` : `${baseUnits(x)} base units`);
    const paid = (o) => (o.payout != null && Number(o.payout) > 0 && o.bond != null ? ` The appellant got ${amt(o.payout)} back for a bond of ${amt(o.bond)}${ratio(o.payout, o.bond) ? ` (${ratio(o.payout, o.bond).toFixed(1)}×)` : ''}.` : '');
    if (ap.some((x) => x.outcome === 'overturned')) {
      const o = ap.find((x) => x.outcome === 'overturned');
      const what = o.kind === 'leader' ? `a new leader re-ran it and ${o.tally?.agree ?? 0} of ${o.panel} seats accepted the result (${tallyText(o.tally || {})})` : `a fresh panel of ${o.panel} rejected that decision (${tallyText(o.tally || {})})`;
      return out('APPEAL_OVERTURNED', 'warn', 'Overturned on appeal', `The first decision (${(o.before || 'unknown').toLowerCase()}) was appealed by ${o.appellant ? short(o.appellant) : 'someone'}; ${what}.${after(o)}${paid(o)}${finTxt}`);
    }
    if (ap.every((x) => x.outcome === 'kept')) {
      const what = a.kind === 'leader' ? `a new leader re-ran it with ${a.panel} seats and it still did not reach agreement (${tallyText(a.tally || {})})` : `a fresh panel of ${a.panel} upheld it (${tallyText(a.tally || {})})`;
      return out('APPEAL_KEPT', 'ok', 'Appeal upheld the decision', `${who} appealed the ${(a.before || 'earlier').toLowerCase()} decision; ${what}. The original outcome (${finalWord}) stands${a.settlement === 'forfeited' ? ' and the bond was forfeited to the validators' : ''}.${finTxt}`);
    }
    return out('APPEAL_OPEN', 'info', 'Appeal in progress', `${who} appealed the ${(a.before || 'earlier').toLowerCase()} decision; the appeal round has not closed in the data read.`);
  }
  if (m.outcome === 'leader_timeout') {
    const r = R.find((x) => x.decision === 'LEADER_TIMEOUT' || x.label === 'Leader Timeout' || x.label === 'Leader timeout');
    const ran = r?.times?.decided != null && r?.times?.proposing != null ? r.times.decided - r.times.proposing : null;
    const refund = (m.refundedAppeals || []).length ? ' An appeal was filed afterwards, but no committee could be formed for it and its bond was refunded.' : '';
    return out('LEADER_TIMEOUT', 'bad', 'Leader timed out', `The leader ${ran != null ? `ran for ${duration(ran)} and ` : ''}never produced a result, so validators had nothing to vote on${m.fees?.fundedRotations === 0 ? ' and no rotation was funded' : ''}.${refund}${finTxt} Look at the contract's slowest step (web requests, LLM calls, long loops).`);
  }
  if (m.outcome === 'validators_timeout') {
    const t = lastSeats?.tally || {};
    return out('VALIDATORS_TIMEOUT', 'bad', 'Validators timed out', `The leader proposed a result, but ${t.timeout ?? 'most'} of ${lastSeats?.seats ?? '?'} seats ran out of time re-running it, so there was no majority either way.${finTxt}`);
  }
  if (m.outcome === 'undetermined') {
    L('preflight'); L('benchmark');
    const times = n === 1 ? 'once' : n === 2 ? 'twice' : `${words(n)} times`;
    if (outputs.length >= 2 && outputs.every(isFreeText) && distinct >= 2 && !agreeAny && strict !== false) {
      const only = P && (P.method || P.contract).length === 1;
      const versions = `${words(distinct)} different version${distinct === 1 ? '' : 's'} in ${words(outputs.length)} rounds`;
      const lead = strict && only
        ? `The contract compares free AI text exactly (strict_eq), so validators re-ran it ${times} and never agreed: the leaders alone wrote ${versions}.`
        : `The leaders' free-text answers changed from round to round (${versions}) and no validator agreed in any round, the pattern of AI text compared exactly.${strict ? ` strict_eq is ${P.method ? `one of the principles reachable from ${P.methodName}()` : 'used in the contract'}.` : ''}`;
      return out('STALLED_FREE_TEXT', 'bad', 'Stalled on free AI text', `${lead} Compare a canonical value, or check the text in code, instead; preflight flags this before deployment.${finTxt}`);
    }
    if (outputs.length >= 2 && distinct === 1 && !agreeAny) {
      return out('STALLED_STABLE', 'bad', 'Stalled: the same result was rejected every time', `Every leader returned the same result, yet validators rejected it in all ${words(n)} rounds. The disagreement comes from the validators' own check rather than from leaders producing different output; review the validator function or comparison in the contract.${finTxt}`);
    }
    const t = lastSeats?.tally || {};
    return out('STALLED', 'bad', 'Stalled: no agreement', `Validators ${n > 1 ? `re-ran it ${times}` : 'voted once'} and no result won a majority (last round: ${tallyText(t, { idle: false })}).${distinct > 1 ? ` The leaders' outputs also differed (${words(distinct)} distinct in ${words(outputs.length)} rounds).` : ''}${n === 1 && m.fees?.fundedRotations === 0 ? ' No leader rotation was funded, so it stopped after one round.' : ''}${m.net !== 'studionet' ? ' Leader outputs are not in chain events; preflight can test the contract directly.' : ''}${finTxt}`);
  }
  if (m.outcome === 'accepted') {
    const acc = [...normal].reverse().find((r) => (r.label || '').startsWith('Accepted') || r.result === 1) || normal[n - 1];
    const t = acc?.tally || {}; const counted = (t.agree || 0) + (t.disagree || 0) + (t.timeout || 0) + (t.other || 0);
    const conf = acc ? `${t.agree} of ${counted} finished votes agreed with the leader's result${t.idle ? ` (${t.idle} more ${t.idle === 1 ? 'was' : 'were'} stopped early once the majority was certain)` : ''}` : 'it was accepted';
    const err = m.finalOutput && /rollback|contract_error|error/.test(m.finalOutput.status || '');
    if (m.leaderOnly) return out('LEADER_ONLY', 'warn', 'Accepted without re-checks', `Sent in leader-only mode: one leader ran it and no validator re-ran it.${finTxt}`);
    if (err) {
      const msg = m.finalOutput.text ? ` with "${m.finalOutput.text.length > 140 ? `${m.finalOutput.text.slice(0, 139)}…` : m.finalOutput.text}"` : '';
      return out('AGREED_ON_ERROR', 'warn', 'Agreed on an error', `Consensus worked: ${conf}. But the contract itself stopped (${m.finalOutput.status.replace('_', ' ')})${msg}, so no state change was made. If that was not intended, the fix is in the contract or the call's arguments.${finTxt}`);
    }
    if (n > 1) {
      if (distinct > 1) { L('preflight'); L('benchmark'); }
      const k = n - 1;
      return out('ROTATED_THEN_ACCEPTED', 'warn', `Accepted after ${plural(k, 'rotation')}`, `Validators rejected the first ${k === 1 ? "leader's result" : `${words(k)} leaders' results`}, then accepted the ${nth(n)} leader's: ${conf}.${distinct > 1 ? ` The leaders' outputs differed (${words(distinct)} different outputs in ${words(outputs.length)} rounds), so the result varies from run to run; the equivalence benchmark shows which comparisons settle in round 1.` : ''}${finTxt}`);
    }
    return out('ACCEPTED', 'ok', m.kind === 'deploy' ? 'Deployed in round 1' : 'Accepted in round 1', `${m.kind === 'deploy' ? 'Deployed' : 'Accepted'}${dec != null ? ` ${duration(dec)} after submission` : ' in the first round'}: ${conf}.${finTxt}`);
  }
  return out('UNKNOWN', 'info', 'Outcome not determined', `The data read does not show a final outcome (status ${m.status || 'unknown'}).`);
}

// ------------------------------------------------------------------------------------------------
// Network lookups (browser and node; `rpc` is a createRpc client)
// ------------------------------------------------------------------------------------------------
export const isNotFound = (e) => e && (e.code === -32001 || /not found|does not exist|unknown transaction/i.test(String(e.message || e)));

/** Studionet: the raw transaction or null. */
export async function fetchStudio(rpc, hash) {
  try { const t = await rpc.call('eth_getTransactionByHash', [hash]); return t && typeof t === 'object' && (t.hash || t.tx_id) ? t : null; } catch (e) { if (isNotFound(e)) return null; throw e; }
}
/** Studionet contract source (gen_getContractCode answers base64; addresses are looked up case-sensitively). */
export async function fetchStudioCode(rpc, address) {
  if (!address) return null;
  try { const b = await rpc.call('gen_getContractCode', [address]); return typeof b === 'string' && b ? K.decodeCodeB64(b) : null; } catch { return null; }
}

/** ConsensusDataBigRounds of a deployment, through its AddressManager (same two reads as the contracts page). */
export async function bigRoundsAddress(rpc, dep) {
  const d = NETS[dep];
  const am = K.decodeAddressResult(K.ABI.data, 'addressManager', await rpc.call('eth_call', [{ to: d.data, data: K.encodeAddressManager() }, 'latest']));
  const br = K.decodeAddressResult(K.ABI.am, 'getAddress', await rpc.call('eth_call', [{ to: am, data: K.encodeGetAddress(K.BIG_ROUNDS_KEY) }, 'latest']));
  if (/^0x0{40}$/.test(br)) throw new Error(`${K.BIG_ROUNDS_KEY} is not registered for ${d.name}`);
  return br;
}
/** The stored record of txId on one deployment, or null when that deployment does not know it. */
export async function fetchRecord(rpc, bigRounds, txId) {
  let out;
  try { out = await rpc.call('eth_call', [{ to: bigRounds, data: K.encodeLight(txId) }, 'latest']); } catch (e) { if (/revert|execution reverted/i.test(String(e.message || e))) return null; throw e; }
  if (!out || out === '0x') return null;
  const rec = decodeRecord(out);
  return rec.kind === 'missing' ? null : rec;
}
/** An EVM transaction hash on chain 4221 -> { txId, dep, block } of the GenLayer transaction it acts on, or null. */
export async function resolveEvmHash(rpc, hash) {
  let rc;
  try { rc = await rpc.call('eth_getTransactionReceipt', [hash]); } catch (e) { if (isNotFound(e)) return null; throw e; }
  if (!rc || !Array.isArray(rc.logs)) return null;
  for (const log of rc.logs) {
    const ev = decodeChainLog(log);
    if (ev && ev.tx && /^0x[0-9a-f]{64}$/.test(ev.tx)) return { txId: ev.tx, dep: ev.dep, block: parseInt(rc.blockNumber, 16) };
  }
  return null;
}

/**
 * The block closest to (at or before) unix time `ts`: interpolation search on block headers.
 * getTs(n) resolves to block n's timestamp; head/headTs bound the search. At most `budget` header reads.
 */
export async function blockAtTime(getTs, { ts, head, headTs, floor = 0, floorTs = null, budget = 24 }) {
  let lo = floor; let loTs = floorTs ?? (await getTs(floor)); let hi = head; let hiTs = headTs; let reads = floorTs == null ? 1 : 0;
  if (ts <= loTs) return { block: lo, reads }; if (ts >= hiTs) return { block: hi, reads };
  while (hi - lo > 1 && reads < budget) {
    let mid = lo + Math.round(((ts - loTs) * (hi - lo)) / Math.max(1, hiTs - loTs));
    mid = Math.min(hi - 1, Math.max(lo + 1, mid));
    if (reads % 3 === 2) mid = Math.floor((lo + hi) / 2); // every third probe bisects, so uneven block times cannot stall it
    const t = await getTs(mid); reads++;
    if (t <= ts) { lo = mid; loTs = t; } else { hi = mid; hiTs = t; }
  }
  return { block: lo, reads };
}

/** Every ConsensusMain event of txId on `dep` between from and to (oldest first); stops after the chunk holding a final event. */
export async function scanTxEvents(rpc, dep, txId, { from, to, onProgress } = {}) {
  const filter = { address: NETS[dep].main, topics: [CONTEXT_FETCH_TOPICS, [txId]] };
  const out = []; let raw = 0; let lastTo = from - 1;
  await scanRange(rpc, { from, to, filter, size: 20000, max: 50000, onChunk: ({ from: a, to: b, logs }) => {
    raw += logs.length; lastTo = b;
    for (const l of logs) { const ev = decodeChainLog(l); if (ev && ev.tx === txId) out.push(ev); }
    onProgress?.({ from, to, at: b, found: out.length });
    return !out.some((e) => e.e === 'Finalized' || e.e === 'Cancelled');
  } });
  return { events: mergeEvents([], out), raw, scannedTo: lastTo };
}

// ------------------------------------------------------------------------------------------------
// One-call autopsies (the page calls these; the tests drive them with a fake RPC)
// ------------------------------------------------------------------------------------------------
/** Studionet: the autopsy, or null when studionet does not know the hash. */
export async function autopsyStudio(rpc, hash, { onProgress } = {}) {
  onProgress?.({ net: 'studionet', phase: 'Asking studionet for the transaction' });
  const t = await fetchStudio(rpc, hash);
  if (!t) return null;
  let code = null;
  const deploy = !!t?.data?.contract_code || t?.type === 1;
  if (!deploy && t.to_address) { onProgress?.({ net: 'studionet', phase: 'Reading the contract source' }); code = await fetchStudioCode(rpc, t.to_address); }
  return analyzeStudio(t, { code });
}

export const CHAIN_SCAN = { before: 1500, back: 20000, maxBlocks: 400000, maxHeaders: 120 };
const SCAN_FLOOR = 695000;
/**
 * Chain 4221: find the transaction on the given deployments (a GenLayer txId, or an EVM hash whose receipt names one),
 * locate its first block, read its ConsensusMain events and block times, and build the autopsy. Null when not found.
 * cache: { bigRounds: {dep: address}, ts: Map(block -> seconds) } reused between lookups.
 */
export async function autopsyChain(rpc, hash, deps = CHAIN_DEPS, { onProgress, cache = {}, limits = CHAIN_SCAN, now = () => Date.now() / 1000 } = {}) {
  const P = (phase, extra = {}) => onProgress?.({ net: 'chain', phase, ...extra });
  cache.bigRounds = cache.bigRounds || {}; cache.ts = cache.ts || new Map();
  const recordOn = async (dep, id) => { if (!cache.bigRounds[dep]) cache.bigRounds[dep] = await bigRoundsAddress(rpc, dep); return fetchRecord(rpc, cache.bigRounds[dep], id); };
  let found = null; const errors = [];
  for (const dep of deps) {
    P(`Looking for the transaction id on ${NETS[dep].name}`);
    try { const rec = await recordOn(dep, hash); if (rec) { found = { dep, txId: hash, rec, evm: null }; break; } } catch (e) { errors.push(`${NETS[dep].name}: ${e.message || e}`); }
  }
  if (!found) {
    P('Checking whether it is an EVM transaction hash');
    const evm = await resolveEvmHash(rpc, hash);
    if (!evm) { if (errors.length === deps.length) throw new Error(errors.join('; ')); return null; }
    let rec = null; try { rec = await recordOn(evm.dep, evm.txId); } catch (e) { errors.push(String(e.message || e)); }
    found = { dep: evm.dep, txId: evm.txId, rec, evm };
  }
  const head = parseInt(await rpc.call('eth_blockNumber', []), 16);
  const blockTs = async (b) => {
    if (cache.ts.has(b)) return cache.ts.get(b);
    const blk = await rpc.call('eth_getBlockByNumber', [hex(b), false]);
    const ts = blk ? parseInt(blk.timestamp, 16) : null; if (ts != null) cache.ts.set(b, ts); return ts;
  };
  // Where to start reading: the recorded activation block when its time matches the record, else the block at the
  // record's creation time, else the EVM receipt's block.
  let created = found.rec?.created || null; if (created && created > 1e12) created = Math.floor(created / 1000);
  let anchor = null;
  const act = found.rec?.activationBlock;
  if (act > 0 && act <= head) { P('Checking the recorded activation block'); const t = await blockTs(act); if (t != null && (!created || Math.abs(t - created) < 6 * 3600)) anchor = act; }
  if (anchor == null && created) {
    P('Finding the block at the submission time');
    const headTs = await blockTs(head);
    const r = await blockAtTime(blockTs, { ts: created, head, headTs, floor: SCAN_FLOOR });
    anchor = r.block;
  }
  if (anchor == null) anchor = found.evm?.block ?? Math.max(SCAN_FLOOR, head - limits.back);
  let from = Math.max(SCAN_FLOOR, anchor - limits.before); const to = Math.min(head, from + limits.maxBlocks);
  P('Reading consensus events', { from, to });
  let { events, raw, scannedTo } = await scanTxEvents(rpc, found.dep, found.txId, { from, to, onProgress: (x) => P('Reading consensus events', x) });
  if (!events.some((e) => e.e === 'New') && from > SCAN_FLOOR) {
    const lo = Math.max(SCAN_FLOOR, from - limits.back);
    P('Looking further back for the submission', { from: lo, to: from - 1 });
    const back = await scanTxEvents(rpc, found.dep, found.txId, { from: lo, to: from - 1 });
    events = mergeEvents(events, back.events); raw += back.raw; from = lo;
  }
  // Block times: the log's own blockTimestamp when the node sends it, otherwise one header per distinct block.
  for (const e of events) if (e.ts != null) cache.ts.set(e.b, e.ts);
  const need = [...new Set(events.map((e) => e.b))].filter((b) => !cache.ts.has(b)).slice(0, limits.maxHeaders);
  let k = 0; for (const b of need) { P('Reading block times', { done: k++, of: need.length }); await blockTs(b); }
  let code = null;
  const contract = found.rec?.recipient && !/^0x0{40}$/.test(found.rec.recipient) ? found.rec.recipient : null;
  if (found.rec?.kind === 'call' && contract) { P('Reading the contract source'); try { const b = await rpc.call('gen_getContractCode', [{ address: contract }]); code = K.decodeCodeB64(b); } catch { code = null; } }
  const m = analyzeChain({ dep: found.dep, txId: found.txId, rec: found.rec, events, time: (b) => cache.ts.get(b) ?? null, evmHash: found.evm ? hash : null, code, head, scanned: { from, to: scannedTo, raw } });
  if (!found.rec) m.gaps.push('The stored record could not be read, so status and sender come from events only.');
  if (scannedTo < head && !m.final) m.gaps.push(`Events were read up to block ${scannedTo.toLocaleString('en-US')}; the head is ${head.toLocaleString('en-US')}.`);
  m.readAt = now();
  return m;
}

/** The chain stored record's Studio-independent status name helper (re-exported for the page). */
export const statusName = (s) => transactionsStatusNumberToName[String(s)] || String(s);
export { hex };
