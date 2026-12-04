// Intelligent Contract explorer: pure decoding, indexing, source analysis and search.
// No DOM access in this file, so it runs unchanged in the browser bundle and in the node tests.
//
// Where every constant and method comes from (nothing here is guessed):
//   * ConsensusMain / ConsensusData addresses of Bradbury and Clarke: genlayer-js 2.2.0 `testnetBradbury`
//     and `testnetClarke`. test/contracts.test.mjs asserts they still match the SDK.
//   * Event topics: re-derived in the tests from the genlayer-js ConsensusMain ABI of both chains.
//     NewTransaction(bytes32 indexed txId, address indexed recipient, address indexed activator).
//   * The per-transaction record: `getStoredTransactionDataLight` on the ConsensusDataBigRounds contract,
//     resolved through ConsensusData.addressManager() and AddressManager.getAddress("ConsensusDataBigRounds").
//     This is exactly the first read genlayer-js `getTransaction` makes on non-Studio chains; the ABI
//     strings below are copied from the SDK bundle and a test checks they are still there verbatim.
//   * Deploy vs call: genlayer-js `decodeInputData` (an RLP list of 3 items is a deploy: code, constructor
//     args, leader-only flag; 2 items is a call: calldata, leader-only flag). For a deploy the SDK reports
//     the stored record's `recipient` as the new contract's address.
//   * Current code and schema: the SDK's own non-Studio requests, `gen_getContractCode` with params
//     [{ address }] (base64 answer) and `gen_getContractSchema` with params [{ code: base64 }].
//   * Status, result names: genlayer-js `transactionsStatusNumberToName` / `transactionResultNumberToName`.
//   * Public methods and AI features from source: the regex method splitter and feature tests of
//     clarke-validator-kit research/studio-ecosystem/analyze.js (same author, MIT).
import { encodeFunctionData, decodeFunctionResult, parseAbi } from 'viem';
import { decodeInputData } from 'genlayer-js';
import { transactionsStatusNumberToName, transactionResultNumberToName } from 'genlayer-js/types';
import { createRpc, TimeIndex, percentile, hex, CHUNK, DEFAULT_RPC } from '../consensus/core.mjs';

export { createRpc, TimeIndex, percentile, hex, DEFAULT_RPC };
export const CHAIN_ID = 4221;

export const DEPLOYMENTS = {
  bradbury: { key: 'bradbury', name: 'Bradbury', main: '0x0f4f0e05475723790e4a2ed0598370783c300926', data: '0x2247b85b7ca7fb1fea990b4afab4328d9c597f28' },
  clarke: { key: 'clarke', name: 'Clarke', main: '0xa44222e0bedab12329557499ae6e555b1c9d02ee', data: '0x16ef1e1ef400a7fe0e572445974b95da17370de9' },
};
export const NET_OF_MAIN = Object.fromEntries(Object.values(DEPLOYMENTS).map((d) => [d.main, d.key]));
export const MAIN_ADDRESSES = Object.values(DEPLOYMENTS).map((d) => d.main);
// Bradbury's first staking event is at block 695,044 (research/full-history); nothing on either
// deployment's consensus contract predates it, so a scan from here covers each one's whole history.
export const SCAN_FLOOR = 695000;

export const TOPICS = {
  '0xdab9102861c7483a187584d6371d88316f005af507982ccf95c110879f3ed5a5': 'New', // NewTransaction(txId, recipient, activator)
  '0xf250caa116f9eac0e4e82d403f131ce0a520b6c232dbcbe270b3729b0aaca09e': 'Accepted', // TransactionAccepted(txId)
  '0x24196ec40f90671b7144e716978686b4f3c7d6b00b23da3971ef2b52af27d87f': 'Finalized', // TransactionFinalized(txId)
  '0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff': 'Appeal', // AppealStarted(txId, appellant, bond, validators)
  '0xb9f69df2250e1788b862d0715b1dad98b2a50311c017ebb71f6cd83de656b06d': 'Undetermined', // TransactionUndetermined(txId)
  '0x0a94f6cf3e473cb72e765b24d1365bfcbef8d31a73215bb27e50df39757f578a': 'Cancelled', // TransactionCancelled(txId, cancelledBy)
  '0xe51a41760ba25c8a4ac33894d5eb8698cf110a90d4e6f764fa0579ec8767b466': 'LeaderTimeout', // TransactionLeaderTimeout(txId)
};
export const TOPIC_LIST = Object.keys(TOPICS);
const ZERO = '0x0000000000000000000000000000000000000000';

// Copied verbatim from genlayer-js 2.2.0 (dist/index.js, CONSENSUS_DATA_TRAIN_ABI, ADDRESS_MANAGER_TRAIN_ABI,
// CONSENSUS_DATA_BIG_ROUNDS_TRAIN_ABI). The test suite fails if the SDK no longer contains these strings.
export const SDK_ABI_STRINGS = {
  addressManager: 'function addressManager() view returns (address)',
  getAddress: 'function getAddress(string _name) view returns (address)',
  light: 'function getStoredTransactionDataLight(bytes32 _txId) view returns ((uint256 observedAt, address sender, address recipient, uint256 initialRotations, uint256 txSlot, uint256 createdTimestamp, uint256 lastVoteTimestamp, bytes32 randomSeed, uint8 result, bytes32 txExecutionHash, bytes txCalldata, bytes eqBlocksOutputs, (uint8 messageType, address recipient, uint256 value, bytes data, bool onAcceptance, uint256 saltNonce, bytes feeParams, uint256 declaredBudget, bytes allocationSubtree, bytes32 callKey, bool useBalance)[] messages, uint8 queueType, uint256 queuePosition, address activator, address lastLeader, uint8 status, bytes32 txId, (uint256 activationBlock, uint256 processingBlock, uint256 proposalBlock) readStateBlockRange, uint256 numOfRounds, (uint256 round, uint256 leaderIndex, uint256 votesCommitted, uint256 votesRevealed, uint256 appealBond, uint256 rotationsLeft, uint8 result, uint256 validatorsCount) lastRound, uint256 consumedValidatorsCount) transaction)',
};
export const ABI = {
  data: parseAbi([SDK_ABI_STRINGS.addressManager]),
  am: parseAbi([SDK_ABI_STRINGS.getAddress]),
  rounds: parseAbi([SDK_ABI_STRINGS.light]),
};
export const BIG_ROUNDS_KEY = 'ConsensusDataBigRounds';

// ------------------------------------------------------------------------------------------------
// Log decoding
// ------------------------------------------------------------------------------------------------
const topicAddr = (t) => (t ? '0x' + t.slice(26).toLowerCase() : '');
const n16 = (x) => (x == null ? null : parseInt(x, 16));

/**
 * One raw eth_getLogs entry -> compact event, or null when it is not one of ours.
 * { k: kind, net, tx: GenLayer tx id, r: recipient (New only), b: block, i: log index, h: EVM tx hash, ts?: seconds }
 */
export function decodeLog(log) {
  const net = NET_OF_MAIN[(log.address || '').toLowerCase()];
  const k = net && log.topics && TOPICS[log.topics[0]];
  if (!k || !log.topics[1]) return null;
  const ev = { k, net, tx: log.topics[1].toLowerCase(), b: n16(log.blockNumber), i: n16(log.logIndex ?? '0x0'), h: (log.transactionHash || '').toLowerCase() };
  if (k === 'New') ev.r = topicAddr(log.topics[2]);
  if (log.blockTimestamp) { const ts = n16(log.blockTimestamp); if (Number.isFinite(ts) && ts > 0) ev.ts = ts; }
  return ev;
}
export const evKey = (e) => `${e.b}:${e.i}:${e.k}`;
export function mergeEvents(base, extra) {
  const seen = new Set(base.map(evKey));
  for (const e of extra) { const key = evKey(e); if (!seen.has(key)) { seen.add(key); base.push(e); } }
  return base.sort((x, y) => x.b - y.b || x.i - y.i);
}

/** Bounded eth_getLogs scan over both consensus contracts, newest range first. */
export async function scanLogs(rpc, { from, to, onChunk, size = CHUNK.start }) {
  let hi = to; let fails = 0;
  while (hi >= from) {
    const a = Math.max(from, hi - size + 1);
    let logs;
    try { logs = await rpc.call('eth_getLogs', [{ address: MAIN_ADDRESSES, fromBlock: hex(a), toBlock: hex(hi), topics: [TOPIC_LIST] }]); fails = 0; } catch (e) {
      if (size > CHUNK.min) { size = Math.max(CHUNK.min, Math.floor(size / 2)); continue; }
      if (++fails >= 3) throw e;
      continue;
    }
    if (!Array.isArray(logs)) throw new Error('eth_getLogs: unexpected answer');
    const b = hi; hi = a - 1;
    if ((await onChunk({ from: a, to: b, logs })) === false) return;
    if (logs.length > 6000) size = Math.max(CHUNK.min, Math.floor(size / 2)); else if (logs.length < 1500) size = Math.min(CHUNK.max, size * 2);
  }
}

// ------------------------------------------------------------------------------------------------
// Stored transaction record (getStoredTransactionDataLight)
// ------------------------------------------------------------------------------------------------
export const encodeLight = (txId) => encodeFunctionData({ abi: ABI.rounds, functionName: 'getStoredTransactionDataLight', args: [txId] });
export const encodeAddressManager = () => encodeFunctionData({ abi: ABI.data, functionName: 'addressManager' });
export const encodeGetAddress = (name) => encodeFunctionData({ abi: ABI.am, functionName: 'getAddress', args: [name] });
export const decodeAddressResult = (abi, functionName, data) => String(decodeFunctionResult({ abi, functionName, data })).toLowerCase();

const callMethod = (cd) => {
  if (!cd) return null;
  const v = cd instanceof Map ? cd.get('') : cd[''];
  return typeof v === 'string' ? v : null;
};
/**
 * Raw eth_call answer of getStoredTransactionDataLight -> a compact, JSON-safe record.
 * kind: 'deploy' | 'call' | 'empty' (no calldata) | 'unknown' (calldata the SDK could not decode).
 */
export function decodeLight(data) {
  const t = decodeFunctionResult({ abi: ABI.rounds, functionName: 'getStoredTransactionDataLight', data });
  const status = Number(t.status); const result = Number(t.result);
  const rec = {
    sender: t.sender.toLowerCase(), recipient: t.recipient.toLowerCase(), status, statusName: transactionsStatusNumberToName[String(status)] || `status ${status}`,
    result, resultName: transactionResultNumberToName[String(result)] || `result ${result}`,
    created: Number(t.createdTimestamp), lastVote: Number(t.lastVoteTimestamp), rounds: Number(t.numOfRounds),
    appealBond: t.lastRound.appealBond.toString(), kind: 'empty', method: null, leaderOnly: null, code: null,
  };
  if (rec.sender === ZERO && rec.status === 0) rec.kind = 'missing'; // UNINITIALIZED: no such tx in this deployment
  const cd = t.txCalldata;
  if (cd && cd !== '0x' && rec.kind !== 'missing') {
    let d = null; const warn = console.warn; const err = console.error;
    try { console.warn = () => {}; console.error = () => {}; d = decodeInputData(cd, rec.recipient); } finally { console.warn = warn; console.error = err; }
    if (!d) rec.kind = 'unknown';
    else if (d.type === 'deploy') { rec.kind = 'deploy'; rec.code = d.code; rec.leaderOnly = !!d.leaderOnly; }
    else if (d.type === 'call') { rec.kind = 'call'; rec.method = callMethod(d.callData); rec.leaderOnly = !!d.leaderOnly; }
    else rec.kind = 'unknown';
  }
  return rec;
}
/** Statuses after which a stored record no longer changes, so it can be cached for good. */
export const FINAL_STATUS = new Set(['FINALIZED', 'CANCELED', 'UNDETERMINED']);

/** gen_getContractCode answers base64 (genlayer-js b64ToArray + TextDecoder). */
export function decodeCodeB64(b64) {
  if (typeof b64 !== 'string') throw new Error('gen_getContractCode: expected a base64 string');
  const bin = atob(b64); const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}
export function encodeCodeB64(code) {
  const bytes = new TextEncoder().encode(code); let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}
/** The SDK's ContractSchema ({ ctor, methods: { name: { params, kwparams, ret, readonly, payable? } } }) -> rows. */
export function schemaMethods(schema) {
  if (!schema || typeof schema !== 'object' || !schema.methods || typeof schema.methods !== 'object') return null;
  const fmtT = (t) => (typeof t === 'string' ? t : JSON.stringify(t));
  return Object.entries(schema.methods).map(([name, m]) => ({
    name, kind: m.readonly ? 'view' : m.payable ? 'write (payable)' : 'write',
    params: (Array.isArray(m.params) ? m.params : []).map((p) => (Array.isArray(p) ? `${p[0]}: ${fmtT(p[1])}` : fmtT(p))).concat(Object.entries(m.kwparams || {}).map(([k, t]) => `${k}=: ${fmtT(t)}`)),
    ret: m.ret == null ? '' : fmtT(m.ret),
  })).sort((a, b) => a.name.localeCompare(b.name));
}
export const isMethodMissing = (err) => err && (err.code === -32601 || /method not found|does not exist|not supported|unknown method|not available/i.test(String(err.message || err)));

// ------------------------------------------------------------------------------------------------
// Index: transactions and contracts from consensus events plus decoded records
// ------------------------------------------------------------------------------------------------
/**
 * events: decoded logs (any order). recs: Map/obj txId -> decodeLight record (optional, may be partial).
 * time: TimeIndex for blocks whose log carried no timestamp.
 * Returns { txs: Map, contracts: Map, unresolved: [txIds of zero-recipient New events without a record] }.
 */
export function buildIndex(events, recs = new Map(), time = new TimeIndex()) {
  const R = recs instanceof Map ? recs : new Map(Object.entries(recs || {}));
  const ts = (e) => (e.ts != null ? e.ts : time.exact(e.b));
  const txs = new Map();
  const T = (e) => { let t = txs.get(e.tx); if (!t) { t = { id: e.tx, net: e.net, contract: null, newB: null, newTs: null, h: '', accB: null, accTs: null, finB: null, finTs: null, appeals: 0, leaderTimeouts: 0, undetermined: false, cancelled: false }; txs.set(e.tx, t); } return t; };
  for (const e of [...events].sort((x, y) => x.b - y.b || x.i - y.i)) {
    const t = T(e);
    switch (e.k) {
      case 'New': if (t.newB == null) { t.newB = e.b; t.newTs = ts(e); t.h = e.h; t.eventRecipient = e.r; } break;
      case 'Accepted': if (t.accB == null) { t.accB = e.b; t.accTs = ts(e); } break;
      case 'Finalized': if (t.finB == null) { t.finB = e.b; t.finTs = ts(e); } break;
      case 'Appeal': t.appeals++; break;
      case 'LeaderTimeout': t.leaderTimeouts++; break;
      case 'Undetermined': t.undetermined = true; break;
      case 'Cancelled': t.cancelled = true; break;
      default: break;
    }
  }
  const contracts = new Map(); const unresolved = [];
  const C = (addr, net) => { let c = contracts.get(addr); if (!c) { c = { addr, net, txIds: [], txCount: 0, firstB: null, lastB: null, lastTs: null, firstTs: null, deploy: null, finality: [], appealed: 0, methods: {} }; contracts.set(addr, c); } return c; };
  for (const t of txs.values()) {
    if (t.newB == null) continue; // events for a tx submitted before the scanned range
    const rec = R.get(t.id);
    // The contract is the event's recipient; a zero recipient (or a deploy record) defers to the stored record.
    let addr = t.eventRecipient && t.eventRecipient !== ZERO ? t.eventRecipient : null;
    if (rec && rec.kind === 'deploy' && rec.recipient && rec.recipient !== ZERO) addr = rec.recipient;
    if (!addr) { unresolved.push(t.id); continue; }
    t.contract = addr;
    const c = C(addr, t.net);
    c.txIds.push(t.id); c.txCount++;
    if (c.firstB == null || t.newB < c.firstB) { c.firstB = t.newB; c.firstTs = t.newTs; c.firstTx = t.id; }
    const lastB = Math.max(t.newB, t.accB ?? 0, t.finB ?? 0);
    if (c.lastB == null || lastB > c.lastB) { c.lastB = lastB; c.lastTs = t.finB === lastB ? t.finTs : t.accB === lastB ? t.accTs : t.newTs; }
    if (t.appeals) c.appealed++;
    if (t.newTs != null && t.finTs != null) c.finality.push(t.finTs - t.newTs);
    if (rec && rec.kind === 'deploy' && (!c.deploy || t.newB < c.deploy.block)) c.deploy = { tx: t.id, block: t.newB, ts: t.newTs, deployer: rec.sender, leaderOnly: rec.leaderOnly };
    if (rec && rec.kind === 'call') { const m = rec.method || '(no method name)'; c.methods[m] = (c.methods[m] || 0) + 1; }
  }
  for (const c of contracts.values()) {
    c.txIds.sort((a, b) => txs.get(b).newB - txs.get(a).newB); // newest first
    c.finalityP50 = percentile(c.finality, 0.5);
    // A contract whose earliest scanned tx is a confirmed call was deployed before that tx was decoded as a deploy.
    const firstRec = R.get(c.firstTx);
    c.origin = c.deploy ? 'deployed' : firstRec ? (firstRec.kind === 'missing' ? 'unknown' : 'not-a-deploy') : 'pending';
  }
  return { txs, contracts, unresolved };
}

/** Transactions whose stored record the index still needs: zero-recipient submissions, then each contract's first tx. */
export function recordsNeeded(index, recs) {
  const R = recs instanceof Map ? recs : new Map(Object.entries(recs || {}));
  const out = [];
  for (const id of index.unresolved) if (!R.has(id)) out.push(id);
  const firsts = [...index.contracts.values()].filter((c) => !R.has(c.firstTx)).sort((a, b) => (b.lastB || 0) - (a.lastB || 0)).map((c) => c.firstTx);
  return [...new Set([...out, ...firsts])];
}

// ------------------------------------------------------------------------------------------------
// Statistics
// ------------------------------------------------------------------------------------------------
export const dayOf = (ts) => new Date(ts * 1000).toISOString().slice(0, 10); // UTC day
/** Per UTC day: confirmed deploys, submitted transactions and distinct active contracts. */
export function perDay(index) {
  const days = new Map(); const D = (d) => { let x = days.get(d); if (!x) { x = { day: d, deploys: 0, txs: 0, active: new Set() }; days.set(d, x); } return x; };
  for (const c of index.contracts.values()) if (c.deploy && c.deploy.ts != null) D(dayOf(c.deploy.ts)).deploys++;
  for (const t of index.txs.values()) if (t.newTs != null && t.contract) { const x = D(dayOf(t.newTs)); x.txs++; x.active.add(t.contract); }
  const out = [...days.values()].sort((a, b) => a.day.localeCompare(b.day));
  // fill gaps so the chart has one bar per day
  const filled = [];
  for (let i = 0; i < out.length; i++) {
    filled.push({ day: out[i].day, deploys: out[i].deploys, txs: out[i].txs, active: out[i].active.size });
    if (i + 1 < out.length) { let d = new Date(out[i].day + 'T00:00:00Z'); for (;;) { d = new Date(d.getTime() + 86400000); const s = d.toISOString().slice(0, 10); if (s >= out[i + 1].day) break; filled.push({ day: s, deploys: 0, txs: 0, active: 0 }); } }
  }
  return filled;
}
/** Most active contracts by submitted transactions, optionally only since `sinceTs`. */
export function mostActive(index, n = 10, sinceTs = null) {
  const cnt = new Map();
  for (const t of index.txs.values()) { if (!t.contract) continue; if (sinceTs != null && (t.newTs == null || t.newTs < sinceTs)) continue; cnt.set(t.contract, (cnt.get(t.contract) || 0) + 1); }
  return [...cnt.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, n).map(([addr, txs]) => ({ addr, txs }));
}
export function summary(index, nowTs) {
  const cs = [...index.contracts.values()]; const tx = [...index.txs.values()].filter((t) => t.newB != null);
  const fin = []; let appealed = 0; let accepted = 0; let finalized = 0;
  for (const t of tx) { if (t.accB != null) accepted++; if (t.finB != null) finalized++; if (t.appeals) appealed++; if (t.newTs != null && t.finTs != null) fin.push(t.finTs - t.newTs); }
  const day = nowTs != null ? nowTs - 86400 : null;
  return {
    contracts: cs.length, deploys: cs.filter((c) => c.deploy).length, pendingOrigin: cs.filter((c) => c.origin === 'pending').length,
    transactions: tx.length, accepted, finalized, appealed, appealRate: accepted ? appealed / accepted : null,
    finality: { n: fin.length, p50: percentile(fin, 0.5), p90: percentile(fin, 0.9) },
    tx24h: day != null ? tx.filter((t) => t.newTs != null && t.newTs >= day).length : null,
    active24h: day != null ? new Set(tx.filter((t) => t.newTs != null && t.newTs >= day && t.contract).map((t) => t.contract)).size : null,
    deploys24h: day != null ? cs.filter((c) => c.deploy && c.deploy.ts != null && c.deploy.ts >= day).length : null,
    byNet: cs.reduce((m, c) => ((m[c.net] = (m[c.net] || 0) + 1), m), {}),
    unresolved: index.unresolved.length,
  };
}

// ------------------------------------------------------------------------------------------------
// Source analysis (research/studio-ecosystem/analyze.js)
// ------------------------------------------------------------------------------------------------
/** Split Python source into def blocks with their decorators, parameters and return annotation. */
export function methods(src) {
  const lines = String(src || '').split('\n'); const out = [];
  for (let i = 0; i < lines.length; i++) {
    const m = lines[i].match(/^(\s*)def\s+(\w+)\s*\(/);
    if (!m) continue;
    const ind = m[1].length; let j = i - 1; const decos = [];
    while (j >= 0 && /^\s*@/.test(lines[j])) { decos.push(lines[j].trim()); j--; }
    let k = i + 1; let sig = lines[i];
    while (!/\)\s*(->[^:]*)?:\s*(#.*)?$/.test(sig) && k < lines.length && k < i + 15) { sig += ' ' + lines[k].trim(); k++; }
    const inner = (sig.match(/\(([\s\S]*)\)\s*(->[^:]*)?:/) || [, ''])[1];
    const params = splitParams(inner).filter((p) => p && p !== 'self' && !/^\*$/.test(p));
    const ret = ((sig.match(/\)\s*->\s*([^:]+):/) || [, ''])[1] || '').trim();
    out.push({ name: m[2], line: i + 1, indent: ind, decos, params, ret });
  }
  return out;
}
function splitParams(s) { // split on top-level commas only (types like dict[str, int] contain commas)
  const out = []; let depth = 0; let cur = '';
  for (const ch of s) { if ('[({'.includes(ch)) depth++; if ('])}'.includes(ch)) depth--; if (ch === ',' && depth === 0) { out.push(cur.trim()); cur = ''; } else cur += ch; }
  if (cur.trim()) out.push(cur.trim());
  return out;
}
/** Public methods from the GenLayer decorators @gl.public.view / @gl.public.write(.payable). */
export function publicMethods(src) {
  return methods(src).map((m) => {
    const d = m.decos.find((x) => /^@gl\.public\.(view|write)/.test(x));
    if (!d) return null;
    const kind = /^@gl\.public\.view/.test(d) ? 'view' : /^@gl\.public\.write\.payable/.test(d) ? 'write (payable)' : 'write';
    return { name: m.name, kind, params: m.params, ret: m.ret, line: m.line };
  }).filter(Boolean);
}
export function features(src) {
  const s = String(src || '');
  const f = {
    lines: s ? s.split('\n').length : 0,
    header: (s.match(/^#\s*(v[\d.]+)/m) || [, ''])[1],
    depends: (s.match(/py-genlayer:(\w+)/) || [, ''])[1].slice(0, 12),
    classes: [...s.matchAll(/^class\s+(\w+)\s*\(\s*gl\.Contract|^class\s+(\w+)\s*\(\s*gl\.contract\.Contract/gm)].map((m) => m[1] || m[2]),
    llm: /exec_prompt\s*\(/.test(s),
    web: /gl\.nondet\.web\.|web\.render\s*\(|web\.get\s*\(|web\.request\s*\(|get_webpage\s*\(/.test(s),
    strictEq: /strict_eq\s*\(/.test(s), comparative: /prompt_comparative\s*\(/.test(s), nonComparative: /prompt_non_comparative\s*\(/.test(s),
    customValidator: /run_nondet(_unsafe|_default)?\s*\(/.test(s),
    payable: /public\.write\.payable/.test(s), evm: /gl\.evm|emit_transfer/.test(s),
  };
  f.tags = [f.llm && 'LLM', f.web && 'web', f.comparative && 'comparative', f.nonComparative && 'non-comparative', f.strictEq && 'strict_eq', f.customValidator && 'custom validator', f.payable && 'payable', f.evm && 'EVM'].filter(Boolean);
  return f;
}
/** Small, fast, non-cryptographic hash (cyrb53) used to de-duplicate identical sources in the cache. */
export function hashSource(str) {
  let h1 = 0xdeadbeef; let h2 = 0x41c6ce57;
  for (let i = 0; i < str.length; i++) { const ch = str.charCodeAt(i); h1 = Math.imul(h1 ^ ch, 2654435761); h2 = Math.imul(h2 ^ ch, 1597334677); }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
}

// ------------------------------------------------------------------------------------------------
// Full-text search over cached sources
// ------------------------------------------------------------------------------------------------
/** "a b" -> ['a','b'];  'exec_prompt "give coin"' -> ['exec_prompt', 'give coin']. Case-insensitive. */
export function parseQuery(q) {
  const out = []; const re = /"([^"]+)"|(\S+)/g; let m;
  while ((m = re.exec(String(q || '')))) { const t = (m[1] ?? m[2]).trim().toLowerCase(); if (t) out.push(t); }
  return [...new Set(out)];
}
/**
 * sources: Map/obj address -> source text. Every term must occur somewhere in the source.
 * Returns [{ addr, hits, lines: [{ n, text }] }] sorted by hits, with up to `maxLines` matching lines each.
 */
export function searchSources(sources, query, { maxLines = 3, limit = 200 } = {}) {
  const terms = parseQuery(query); if (!terms.length) return [];
  const S = sources instanceof Map ? sources : new Map(Object.entries(sources || {}));
  const out = [];
  for (const [addr, src] of S) {
    if (typeof src !== 'string' || !src) continue;
    const low = src.toLowerCase();
    if (!terms.every((t) => low.includes(t))) continue;
    let hits = 0; for (const t of terms) { let p = -1; while ((p = low.indexOf(t, p + 1)) !== -1) hits++; }
    const lines = []; const ls = src.split('\n');
    for (let n = 0; n < ls.length && lines.length < maxLines; n++) { const l = ls[n].toLowerCase(); if (terms.some((t) => l.includes(t))) lines.push({ n: n + 1, text: ls[n].trim().slice(0, 200) }); }
    out.push({ addr, hits, lines });
  }
  return out.sort((a, b) => b.hits - a.hits || a.addr.localeCompare(b.addr)).slice(0, limit);
}

// ------------------------------------------------------------------------------------------------
// Cache (events interned; records and sources kept separately)
// ------------------------------------------------------------------------------------------------
export const CACHE_VERSION = 1;
export function packEvents({ lo, hi, events, savedAt }) {
  const strs = []; const ix = new Map();
  const id = (s) => { if (!s) return -1; let k = ix.get(s); if (k == null) { k = strs.length; strs.push(s); ix.set(s, k); } return k; };
  const K = { New: 0, Accepted: 1, Finalized: 2, Appeal: 3, Undetermined: 4, Cancelled: 5, LeaderTimeout: 6 };
  const ev = events.map((e) => [e.b, e.i, K[e.k], e.net === 'clarke' ? 1 : 0, id(e.tx), e.r != null ? id(e.r) : -1, id(e.h), e.ts ?? 0]);
  return { v: CACHE_VERSION, chain: CHAIN_ID, lo, hi, savedAt, strs, ev };
}
export function unpackEvents(c) {
  if (!c || c.v !== CACHE_VERSION || c.chain !== CHAIN_ID || !Array.isArray(c.ev) || !Array.isArray(c.strs)) return null;
  if (!Number.isInteger(c.lo) || !Number.isInteger(c.hi) || c.lo > c.hi + 1) return null;
  const KN = ['New', 'Accepted', 'Finalized', 'Appeal', 'Undetermined', 'Cancelled', 'LeaderTimeout'];
  const s = (k) => (k >= 0 ? c.strs[k] ?? '' : '');
  const events = c.ev.map(([b, i, k, n, tx, r, h, ts]) => { const e = { k: KN[k], net: n ? 'clarke' : 'bradbury', tx: s(tx), b, i, h: s(h) }; if (r >= 0) e.r = s(r); if (ts) e.ts = ts; return e; }).filter((e) => e.k);
  return { lo: c.lo, hi: c.hi, savedAt: c.savedAt || 0, events: events.sort((x, y) => x.b - y.b || x.i - y.i) };
}
/** Records are cached without their source code (sources are de-duplicated separately). */
export const slimRecord = (r) => { const { code, ...rest } = r; return rest; };
