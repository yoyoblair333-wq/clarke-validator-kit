// Appeals Explorer (Bradbury and Clarke, chain 4221): pure decoding, per-appeal reconstruction and aggregate stats.
// No DOM access in this file, so it runs unchanged in the browser bundle and in the node tests.
//
// Nothing here re-implements a decoder another page already has. It reuses:
//   * src/consensus/core.mjs  createRpc (one request at a time, 250 ms apart = 240 per minute, back-off on rate limits),
//                              the consensus-event decoder and topic table, VOTE_CLASS / RESULT_NAME, TimeIndex, percentile.
//   * src/validator/core.mjs  decodeMainLog (the consensus decoder for either deployment), the code -> topic table T,
//                              CONTEXT_TOPICS and contextBatches (per-transaction context fetch, topic1 = txIds).
//   * src/chooser/core.mjs    DEPLOYMENTS (ConsensusMain of Bradbury and Clarke from genlayer-js 2.2.0), scanRange
//                              (bounded eth_getLogs with shrink/grow), toGen, byChain, SCAN_FLOOR.
// What this file adds (details: README "Appeals Explorer"):
//   * The `bond` field of AppealStarted(txId indexed, appellant indexed, uint256 bond, address[] validators), which the
//     consensus decoder skips (it reads only the validator list), and the tribunal vote fields of
//     TribunalAppealVoteRevealed(txId indexed, uint256 tribunalIndex, validator indexed, uint8 voteType).
//   * Two ConsensusMain events no other page reads, from the genlayer-js 2.2.0 ConsensusMain ABI (topics re-derived in
//     the tests): AppealBondReturned(txId indexed, appealer indexed, uint256 amount) and
//     AppealerProfitPayoutFailed(txId indexed, appealer indexed, uint256 bondReturned, uint256 profitUnpaid).
//   * A per-transaction round replay focused on appeals: result before and after each appeal, rounds before and after,
//     re-proposal, time to final, and each validator's vote before the appeal against its next vote after it.
import { TOPICS as CTOPICS, VOTE_CLASS, RESULT_NAME, createRpc, TimeIndex, percentile, hex, DEFAULT_RPC } from '../consensus/core.mjs';
import { decodeMainLog, T, CONTEXT_TOPICS, contextBatches } from '../validator/core.mjs';
import { DEPLOYMENTS, DEP_LIST, SCAN_FLOOR, scanRange, toGen, byChain } from '../chooser/core.mjs';

export { VOTE_CLASS, RESULT_NAME, createRpc, TimeIndex, percentile, hex, DEFAULT_RPC, DEPLOYMENTS, DEP_LIST, SCAN_FLOOR, toGen, contextBatches };
export const CHAIN_ID = 4221;

// ------------------------------------------------------------------------------------------------
// Topics
// ------------------------------------------------------------------------------------------------
export const EXTRA_TOPICS = {
  '0x206a81949fa2f9dad3979f1ad9e02868fb17baca136a76760ed851e8e659e49e': 'BondReturned', // AppealBondReturned(txId, appealer, amount)
  '0x20f5c6ba0c4efa3fccfbe3339863b75abe592e655c1a1bb1538a229f56181e26': 'ProfitFailed', // AppealerProfitPayoutFailed(txId, appealer, bondReturned, profitUnpaid)
};
const X = Object.fromEntries(Object.entries(EXTRA_TOPICS).map(([t, c]) => [c, t]));
export { T };
/** Window scan: the transaction lifecycle (for the appeal-rate denominator and the finality baseline) and every appeal. */
export const WINDOW_TOPICS = [T.New, T.Accepted, T.Finalized, T.Undetermined, T.Cancelled, T.Appeal, X.BondReturned, X.ProfitFailed];
/** Context fetch of appealed transactions: every ConsensusMain event the consensus page decodes, plus the two bond events. */
export const CONTEXT_FETCH_TOPICS = [...CONTEXT_TOPICS, X.BondReturned, X.ProfitFailed];
export const MAIN_ADDRESSES = DEP_LIST.map((d) => d.main);
export const windowFilter = () => ({ address: MAIN_ADDRESSES, topics: [WINDOW_TOPICS] });
export const contextFilter = (dep, txIds) => ({ address: DEPLOYMENTS[dep].main, topics: [CONTEXT_FETCH_TOPICS, txIds] });
// Appeals happen after acceptance and before finality, so 6,000 blocks back (about 9 h at the December 2026 rate of
// roughly 16,000 blocks a day) reaches the submission of nearly every appealed transaction, and 20,000 forward its end.
export const CONTEXT = { size: 25, before: 6000, after: 20000 };

// ------------------------------------------------------------------------------------------------
// Decoding
// ------------------------------------------------------------------------------------------------
const word = (data, k) => (data || '0x').slice(2 + 64 * k, 66 + 64 * k);
const big = (w) => (w && w.length === 64 ? BigInt('0x' + w) : null);
const small = (w) => { const v = big(w); return v != null && v <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(v) : null; };
const topicAddr = (t) => (t ? '0x' + t.slice(26).toLowerCase() : '');
const n16 = (x) => parseInt(x ?? '0x0', 16);

/**
 * One raw eth_getLogs entry -> compact event with `dep`, or null when it is not from a known ConsensusMain.
 * Consensus events keep the consensus page's shape ({ b, i, e, tx, a, c, d, ts? }); additions:
 *   Appeal:       bond (wei, decimal string)            a = appellant, d = panel validators
 *   TribReveal:   d = [tribunalIndex, voteType]         a = validator
 *   BondReturned: a = appealer, amount (wei string)
 *   ProfitFailed: a = appealer, amount (bond returned, wei string), unpaid (wei string)
 */
export function decodeLog(log) {
  const address = (log.address || '').toLowerCase();
  const dep = DEP_LIST.find((d) => d.main === address);
  if (!dep || !log.topics?.length) return null;
  const extra = EXTRA_TOPICS[log.topics[0]];
  if (extra) {
    const ev = { dep: dep.key, b: n16(log.blockNumber), i: n16(log.logIndex), e: extra, tx: (log.topics[1] || '').toLowerCase(), a: topicAddr(log.topics[2]), c: '', d: null };
    if (log.blockTimestamp) { const ts = n16(log.blockTimestamp); if (ts > 0) ev.ts = ts; }
    const w0 = big(word(log.data, 0)); const w1 = big(word(log.data, 1));
    if (w0 == null || (extra === 'ProfitFailed' && w1 == null)) return { ...ev, e: 'Undecoded', d: [extra, 'short data'] };
    ev.amount = w0.toString(); if (extra === 'ProfitFailed') ev.unpaid = w1.toString();
    return ev;
  }
  const ev = decodeMainLog(log);
  if (!ev) return null;
  ev.tx = (ev.tx || '').toLowerCase();
  if (ev.e === 'Appeal') { const b = big(word(log.data, 0)); if (b == null) return { ...ev, e: 'Undecoded', d: ['Appeal', 'no bond word'] }; ev.bond = b.toString(); }
  if (ev.e === 'TribReveal') ev.d = [small(word(log.data, 0)), small(word(log.data, 1))];
  return ev;
}

export const evKey = (x) => `${x.dep}:${x.b}:${x.i}`;
/** Merge decoded events, dropping duplicates (same deployment, block and log index); keeps chain order. */
export function mergeEvents(base, extra) {
  const seen = new Set(base.map(evKey));
  for (const x of extra) { const k = evKey(x); if (!seen.has(k)) { seen.add(k); base.push(x); } }
  return base.sort((x, y) => x.b - y.b || x.i - y.i || (x.dep < y.dep ? -1 : x.dep > y.dep ? 1 : 0));
}

// ------------------------------------------------------------------------------------------------
// One transaction: rounds and appeals
// ------------------------------------------------------------------------------------------------
export const voteClass = (vt) => (vt == null ? null : VOTE_CLASS[vt] || 'other');

/**
 * Replay one transaction's events in chain order. A round starts at TransactionReceiptProposed (proposal) or
 * AppealStarted (appeal), as on the consensus page; ValidatorReplaced swaps a seat; a VoteRevealed with isLastVote
 * closes the round with its `result`. A reveal before any round in range opens a round of unknown kind.
 * `time(b)` returns the exact block timestamp or null.
 */
export function replayTx(events, time = () => null) {
  const evs = [...events].sort(byChain);
  const tx = { id: evs[0]?.tx || '', dep: evs[0]?.dep || '', contract: null, newB: null, accB: [], finB: null, undB: null, canB: null, rounds: [], bondReturns: [], profitFailed: [], tribunal: [] };
  let round = null;
  const open = (kind, ev) => { round = { k: kind, b: ev.b, seated: new Set(ev.d || []), votes: new Map(), result: null, closeB: null }; tx.rounds.push(round); return round; };
  for (const ev of evs) {
    switch (ev.e) {
      case 'New': if (tx.newB == null) { tx.newB = ev.b; tx.contract = ev.a && !/^0x0{40}$/.test(ev.a) ? ev.a : null; } break;
      case 'Proposed': open('proposal', ev); break;
      case 'Appeal': { const r = open('appeal', ev); r.appellant = ev.a; r.bond = ev.bond ?? null; break; }
      case 'ValRepl': if (round) { round.seated.delete(ev.a); round.seated.add(ev.c); } break;
      case 'Revealed': {
        const r = round || open('unknown', { b: ev.b, d: [] });
        r.votes.set(ev.a, ev.d[0]);
        if (ev.d[1]) { r.result = ev.d[2]; r.closeB = ev.b; }
        break;
      }
      case 'Accepted': tx.accB.push(ev.b); break;
      case 'Finalized': if (tx.finB == null) tx.finB = ev.b; break;
      case 'Undetermined': if (tx.undB == null) tx.undB = ev.b; break;
      case 'Cancelled': if (tx.canB == null) tx.canB = ev.b; break;
      case 'BondReturned': tx.bondReturns.push({ b: ev.b, to: ev.a, amount: ev.amount }); break;
      case 'ProfitFailed': tx.profitFailed.push({ b: ev.b, to: ev.a, amount: ev.amount, unpaid: ev.unpaid }); break;
      case 'TribReveal': tx.tribunal.push({ b: ev.b, validator: ev.a, index: ev.d?.[0] ?? null, voteType: ev.d?.[1] ?? null }); break;
      default: break;
    }
  }
  tx.status = tx.finB != null ? 'finalized' : tx.undB != null ? 'undetermined' : tx.canB != null ? 'cancelled' : 'open';
  tx.endB = tx.finB ?? tx.undB ?? tx.canB ?? null;
  tx.ts = { new: tx.newB != null ? time(tx.newB) : null, end: tx.endB != null ? time(tx.endB) : null, firstAcc: tx.accB.length ? time(tx.accB[0]) : null };
  tx.appeals = tx.rounds.map((r, k) => (r.k === 'appeal' ? analyseAppeal(tx, k, time) : null)).filter(Boolean);
  return tx;
}

/**
 * One appeal round (index k in tx.rounds).
 * before: result of the last closed round before the appeal; after: result of the appeal round's closing vote.
 * outcome: 'kept' when equal, 'overturned' when different, 'open' when either is unknown (same rule as the consensus page).
 * voteChanges: every validator that revealed a vote in the last closed round before the appeal and revealed again in
 * the appeal round or a later round; `after` is its first vote from the appeal round on.
 */
export function analyseAppeal(tx, k, time = () => null) {
  const r = tx.rounds[k];
  let prev = null; for (let j = k - 1; j >= 0; j--) if (tx.rounds[j].result != null) { prev = tx.rounds[j]; break; }
  const before = prev ? prev.result : null; const after = r.result;
  const outcome = before == null || after == null ? 'open' : before === after ? 'kept' : 'overturned';
  const later = tx.rounds.slice(k + 1);
  const changes = [];
  if (prev) {
    for (const [v, vt] of prev.votes) {
      let next = null; let where = null;
      for (let j = k; j < tx.rounds.length && next == null; j++) if (tx.rounds[j].votes.has(v)) { next = tx.rounds[j].votes.get(v); where = j === k ? 'appeal' : tx.rounds[j].k; }
      if (next == null) continue;
      const c0 = voteClass(vt); const c1 = voteClass(next);
      changes.push({ validator: v, before: vt, after: next, round: where, changed: c0 !== c1 });
    }
  }
  const panel = [...r.votes.entries()].map(([v, vt]) => ({ validator: v, vote: vt, cls: voteClass(vt) }));
  const tally = { agree: 0, disagree: 0, timeout: 0, other: 0 }; for (const p of panel) tally[p.cls]++;
  const ts = time(r.b);
  const ret = tx.bondReturns.find((x) => x.b >= r.b && x.to === r.appellant) || null;
  const pf = tx.profitFailed.find((x) => x.b >= r.b && x.to === r.appellant) || null;
  const endTs = tx.ts.end;
  return {
    tx: tx.id, dep: tx.dep, contract: tx.contract, b: r.b, ts, appellant: r.appellant, bond: r.bond, index: tx.rounds.slice(0, k).filter((x) => x.k === 'appeal').length + 1,
    panelSize: r.seated.size, panelSeated: [...r.seated], panel, tally, before, after, outcome,
    roundsBefore: k, roundsAfter: later.length, reproposed: later.some((x) => x.k === 'proposal'),
    status: tx.status, timeToFinal: tx.status === 'finalized' && tx.ts.new != null && endTs != null ? endTs - tx.ts.new : null,
    appealToFinal: tx.status === 'finalized' && ts != null && endTs != null ? endTs - ts : null,
    submissionSeen: tx.newB != null, closeB: r.closeB,
    voteChanges: changes, changed: changes.filter((c) => c.changed).length,
    bondReturned: ret ? ret.amount : pf ? pf.amount : null, profitUnpaid: pf ? pf.unpaid : null,
  };
}

// ------------------------------------------------------------------------------------------------
// Aggregate
// ------------------------------------------------------------------------------------------------
const ratio = (n, d) => (d > 0 ? n / d : null);
const dist = (a) => ({ n: a.length, p50: percentile(a, 0.5), p90: percentile(a, 0.9), max: a.length ? Math.max(...a) : null });
const sumWei = (list) => list.reduce((s, x) => s + BigInt(x || 0), 0n);
export const BASELINE_MAX = 200; // newest non-appealed finalized transactions used as the finality baseline

/**
 * events: decoded events of every deployment (window scan + context). opts: { dep, fromTs, toTs, time: TimeIndex }.
 * Window rule: an appeal belongs to the window when its AppealStarted block time is in [fromTs, toTs); a transaction
 * counts as accepted in the window when one of its TransactionAccepted blocks is.
 *  * appeal rate    = distinct transactions with an appeal in the window ÷ distinct transactions accepted in the window
 *  * overturn rate  = overturned ÷ (kept + overturned)
 *  * added finality = (finalized − submitted) of each appealed, finalized transaction − the median (finalized − submitted)
 *                     of non-appealed transactions finalized in the window (newest BASELINE_MAX with both ends timed)
 */
export function aggregate(events, { dep, fromTs, toTs, time }) {
  const at = (b) => (b == null ? null : time.exact(b));
  const inWin = (ts) => ts != null && ts >= fromTs && ts < toTs;
  const byTx = new Map();
  for (const ev of events) { if (ev.dep !== dep || !ev.tx || ev.e === 'Undecoded') continue; let l = byTx.get(ev.tx); if (!l) byTx.set(ev.tx, (l = [])); l.push(ev); }
  const txs = [...byTx.values()].map((l) => replayTx(l, at));
  const appeals = []; const accepted = new Set(); const appealedTx = new Set(); const baseline = []; const need = new Set(); const needBase = new Set();
  const acceptedByContract = new Map();
  for (const tx of txs) {
    const acc = tx.accB.some((b) => inWin(at(b)));
    if (acc) { accepted.add(tx.id); if (tx.contract) acceptedByContract.set(tx.contract, (acceptedByContract.get(tx.contract) || 0) + 1); }
    for (const b of tx.accB) if (at(b) == null) needBase.add(b);
    let mine = false;
    for (const a of tx.appeals) {
      if (a.ts == null) { need.add(a.b); continue; }
      if (inWin(a.ts)) { appeals.push(a); appealedTx.add(tx.id); mine = true; }
    }
    const anyAppeal = tx.rounds.some((r) => r.k === 'appeal');
    if (mine) { if (tx.newB != null && tx.ts.new == null) need.add(tx.newB); if (tx.endB != null && tx.ts.end == null) need.add(tx.endB); }
    if (!anyAppeal && tx.status === 'finalized') {
      const f = tx.ts.end; const s = tx.ts.new;
      if (inWin(f) && s != null) baseline.push({ b: tx.finB, d: f - s });
      else if (tx.newB != null && (f == null || s == null)) { if (f == null) needBase.add(tx.finB); if (s == null) needBase.add(tx.newB); }
    }
  }
  appeals.sort((x, y) => y.b - x.b || (x.tx < y.tx ? -1 : 1));
  baseline.sort((x, y) => y.b - x.b);
  const base = baseline.slice(0, BASELINE_MAX).map((x) => x.d);
  const baseMedian = percentile(base, 0.5);

  const o = { kept: 0, overturned: 0, open: 0 }; for (const a of appeals) o[a.outcome]++;
  const finalTx = new Map(); // one finality sample per appealed transaction (its latest appeal in the window)
  for (const a of appeals) if (a.timeToFinal != null && !finalTx.has(a.tx)) finalTx.set(a.tx, a);
  const ttf = [...finalTx.values()].map((a) => a.timeToFinal);
  const a2f = [...finalTx.values()].map((a) => a.appealToFinal);
  const added = baseMedian == null ? [] : ttf.map((x) => x - baseMedian);

  const contracts = new Map(); const appellants = new Map(); const vals = new Map();
  const V = (v) => { let r = vals.get(v); if (!r) vals.set(v, (r = { validator: v, panelSeats: 0, panelVotes: 0, panelAgree: 0, panelDisagree: 0, panelTimeout: 0, compared: 0, changed: 0, changedToAgree: 0, changedToDisagree: 0, changedToTimeout: 0 })); return r; };
  for (const a of appeals) {
    const ck = a.contract || '(unknown)';
    let c = contracts.get(ck); if (!c) contracts.set(ck, (c = { contract: a.contract, appeals: 0, txs: new Set(), overturned: 0, kept: 0, open: 0 }));
    c.appeals++; c.txs.add(a.tx); c[a.outcome]++;
    let p = appellants.get(a.appellant); if (!p) appellants.set(a.appellant, (p = { appellant: a.appellant, appeals: 0, bonds: [], overturned: 0, kept: 0, open: 0, returned: 0 }));
    p.appeals++; if (a.bond != null) p.bonds.push(a.bond); p[a.outcome]++; if (a.bondReturned != null) p.returned++;
    for (const s of a.panel) { const r = V(s.validator); r.panelVotes++; if (s.cls === 'agree') r.panelAgree++; else if (s.cls === 'disagree') r.panelDisagree++; else if (s.cls === 'timeout') r.panelTimeout++; }
    for (const s of a.panelSeated || []) V(s).panelSeats++;
    for (const ch of a.voteChanges) { const r = V(ch.validator); r.compared++; if (ch.changed) { r.changed++; const k = voteClass(ch.after); if (k === 'agree') r.changedToAgree++; else if (k === 'disagree') r.changedToDisagree++; else if (k === 'timeout') r.changedToTimeout++; } }
  }
  const topContracts = [...contracts.values()].map((c) => ({ contract: c.contract, appeals: c.appeals, appealedTx: c.txs.size, overturned: c.overturned, kept: c.kept, open: c.open,
    acceptedTx: c.contract ? acceptedByContract.get(c.contract) || 0 : null, appealRate: c.contract ? ratio(c.txs.size, acceptedByContract.get(c.contract) || 0) : null }))
    .sort((x, y) => y.appeals - x.appeals || y.appealedTx - x.appealedTx || String(x.contract).localeCompare(String(y.contract)));
  const topAppellants = [...appellants.values()].map((p) => ({ appellant: p.appellant, appeals: p.appeals, overturned: p.overturned, kept: p.kept, open: p.open, returned: p.returned, bondTotal: sumWei(p.bonds).toString() }))
    .sort((x, y) => y.appeals - x.appeals || (x.appellant < y.appellant ? -1 : 1));
  const validators = [...vals.values()].sort((x, y) => y.changed - x.changed || y.compared - x.compared || y.panelVotes - x.panelVotes || (x.validator < y.validator ? -1 : 1));
  const bonds = appeals.map((a) => a.bond).filter((x) => x != null).map((x) => BigInt(x));
  const bondsSorted = [...bonds].sort((x, y) => (x < y ? -1 : x > y ? 1 : 0));
  const medBond = bondsSorted.length ? bondsSorted[Math.max(0, Math.ceil(0.5 * bondsSorted.length) - 1)] : null;
  const changes = appeals.reduce((s, a) => s + a.changed, 0); const compared = appeals.reduce((s, a) => s + a.voteChanges.length, 0);
  return {
    window: { fromTs, toTs, dep },
    appeals, transactions: txs.length,
    totals: { appeals: appeals.length, appealedTx: appealedTx.size, acceptedTx: accepted.size, ...o, closed: o.kept + o.overturned, reproposed: appeals.filter((a) => a.reproposed).length,
      bondsReturned: appeals.filter((a) => a.bondReturned != null).length, voteChanges: changes, votesCompared: compared, submissionsMissing: appeals.filter((a) => !a.submissionSeen).length },
    rates: { appealRate: ratio(appealedTx.size, accepted.size), overturnRate: ratio(o.overturned, o.kept + o.overturned), voteChangeRate: ratio(changes, compared) },
    timing: { appealedToFinal: dist(ttf), appealToFinal: dist(a2f), baseline: { ...dist(base), sampled: base.length }, added: dist(added) },
    bonds: { n: bonds.length, median: medBond == null ? null : medBond.toString(), total: sumWei(bonds).toString() },
    topContracts, topAppellants, validators,
    // Blocks still missing an exact timestamp: appeal-related first, then the baseline and the accepted count.
    needBlocks: [...[...need].filter((b) => b != null).sort((x, y) => y - x), ...[...needBase].filter((b) => b != null && !need.has(b)).sort((x, y) => y - x)],
  };
}

/** Appealed transactions whose context should be (re)fetched: any not yet seen final. Map txId -> first block seen. */
export function contextWanted(events, dep, done = new Set()) {
  const first = new Map(); const appealed = new Set();
  for (const ev of events) {
    if (ev.dep !== dep || !ev.tx) continue;
    if (!first.has(ev.tx) || ev.b < first.get(ev.tx)) first.set(ev.tx, ev.b);
    if (ev.e === 'Appeal') appealed.add(ev.tx);
  }
  const out = new Map(); for (const id of appealed) if (!done.has(id)) out.set(id, first.get(id));
  return out;
}
/** A transaction's context is complete once the fetch has seen it reach a final state. */
export function finalTxIds(events, dep) {
  const s = new Set(); for (const ev of events) if (ev.dep === dep && (ev.e === 'Finalized' || ev.e === 'Undetermined' || ev.e === 'Cancelled')) s.add(ev.tx); return s;
}

// ------------------------------------------------------------------------------------------------
// Window scan: newest first in segments, each scanned with the shared bounded scanner.
// ------------------------------------------------------------------------------------------------
export const SEGMENT = 20000;
/**
 * Scan backwards from `to` until the lower edge of a segment is older than `fromTs`, the floor is reached, or
 * `maxBlocks` have been scanned. blockTime(n) returns n's timestamp (one header read per segment edge).
 * Returns { lo, loTs, complete } where [lo, to] is the range now covered.
 */
export async function scanBack(rpc, { to, fromTs, floor = SCAN_FLOOR, maxBlocks = 250000, blockTime, onLogs, onSegment, filter = windowFilter(), seg = SEGMENT, keepGoing = () => true }) {
  let hi = to; let lo = to + 1; let loTs = null;
  while (hi >= floor && to - hi < maxBlocks && keepGoing()) {
    const a = Math.max(floor, hi - seg + 1);
    const r = await scanRange(rpc, { from: a, to: hi, filter, onChunk: async ({ from, to: b, logs }) => { await onLogs({ from, to: b, logs }); return keepGoing(); } });
    if (r.stoppedAt < hi) return { lo, loTs, complete: false }; // interrupted inside a segment: it is not covered
    lo = a; loTs = await blockTime(a); hi = a - 1;
    if (onSegment) await onSegment({ lo, loTs });
    if (loTs < fromTs) return { lo, loTs, complete: true };
  }
  return { lo, loTs, complete: lo <= floor };
}

// ------------------------------------------------------------------------------------------------
// Cache: events with strings interned, bigints already strings.
// ------------------------------------------------------------------------------------------------
export const CACHE_VERSION = 1;
export function packCache({ lo, hi, events, time, done, savedAt }) {
  const strs = []; const ix = new Map();
  const id = (s) => { if (s == null || s === '') return -1; let k = ix.get(s); if (k == null) { k = strs.length; strs.push(s); ix.set(s, k); } return k; };
  const ev = events.map((x) => [x.dep === 'clarke' ? 1 : 0, x.b, x.i, x.e, id(x.tx), id(x.a), id(x.c),
    Array.isArray(x.d) ? x.d.map((v) => (typeof v === 'string' ? { s: id(v) } : v)) : null, x.bond ?? x.amount ?? null, x.unpaid ?? null]);
  return { v: CACHE_VERSION, chain: CHAIN_ID, mains: MAIN_ADDRESSES, lo, hi, savedAt, strs, ev, ts: time.toJSON(), done: [...(done || [])].map(id) };
}
export function unpackCache(c) {
  if (!c || c.v !== CACHE_VERSION || c.chain !== CHAIN_ID || JSON.stringify(c.mains) !== JSON.stringify(MAIN_ADDRESSES) || !Array.isArray(c.ev) || !Array.isArray(c.strs)) return null;
  if (!Number.isInteger(c.lo) || !Number.isInteger(c.hi)) return null;
  const s = (k) => (k >= 0 ? c.strs[k] ?? '' : '');
  const events = c.ev.map(([dp, b, i, e, tx, a, cc, d, n1, n2]) => {
    const x = { dep: dp ? 'clarke' : 'bradbury', b, i, e, tx: s(tx), a: s(a), c: s(cc), d: Array.isArray(d) ? d.map((v) => (v && typeof v === 'object' ? s(v.s) : v)) : null };
    if (e === 'Appeal') x.bond = n1; else if (e === 'BondReturned' || e === 'ProfitFailed') { x.amount = n1; if (e === 'ProfitFailed') x.unpaid = n2; }
    return x;
  });
  return { lo: c.lo, hi: c.hi, savedAt: c.savedAt || 0, events: mergeEvents([], events), time: new TimeIndex(Array.isArray(c.ts) ? c.ts : []), done: new Set((c.done || []).map(s).filter(Boolean)) };
}

export const WINDOWS = {
  '24h': { label: '24 hours', sec: 86400 },
  '3d': { label: '3 days', sec: 3 * 86400 },
  '7d': { label: '7 days', sec: 7 * 86400 },
  '14d': { label: '14 days', sec: 14 * 86400 },
};

/** Rows for the CSV download (one per appeal). */
export function csvRows(appeals) {
  return [['appeal_block', 'appeal_time_utc', 'deployment', 'tx_id', 'contract', 'appellant', 'bond_gen', 'appeal_number', 'panel_size', 'rounds_before', 'rounds_after', 'result_before', 'result_after', 'outcome', 'reproposed', 'final_status', 'time_to_final_s', 'appeal_to_final_s', 'panel_agree', 'panel_disagree', 'panel_timeout', 'votes_compared', 'votes_changed', 'bond_returned_gen'],
    ...appeals.map((a) => [a.b, a.ts != null ? new Date(a.ts * 1000).toISOString() : '', a.dep, a.tx, a.contract || '', a.appellant, a.bond != null ? toGen(a.bond) : '', a.index, a.panelSize, a.roundsBefore, a.roundsAfter,
      a.before ?? '', a.after ?? '', a.outcome, a.reproposed ? 'yes' : 'no', a.status, a.timeToFinal ?? '', a.appealToFinal ?? '', a.tally.agree, a.tally.disagree, a.tally.timeout, a.voteChanges.length, a.changed, a.bondReturned != null ? toGen(a.bondReturned) : ''])];
}
