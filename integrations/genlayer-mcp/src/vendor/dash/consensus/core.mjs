// Bradbury consensus health: pure decoding, aggregation and RPC pacing logic.
// No DOM access in this file, so it runs unchanged in the browser bundle and in the node tests.
//
// Where every constant comes from:
//   * Bradbury ConsensusMain and Staking addresses: genlayer-js 2.2.0 `testnetBradbury` (the same
//     source src/explorer.js uses). test/consensus.test.mjs asserts they still match the SDK.
//   * Consensus event topics: clarke-validator-kit research/full-history/collect.js (19 events),
//     each one also re-derived from the genlayer-js ABI in the tests.
//   * Slashing contract and the five-field SlashedFromIdleness topic: research/idleness-bans
//     (data/stats.json "strike_event") and research/three-strikes (data/stats.json).
//   * ValidatorBannedIdleness / EpochAdvance: genlayer-js staking ABI (no indexed fields).
//   * Vote types (1 and 2 agree, 3 timeout, 4 disagree): research/full-history README, section 1.

export const CHAIN_ID = 4221;
export const DEFAULT_RPC = 'https://rpc.testnet-chain.genlayer.com';

export const ADDR = {
  main: '0x0f4f0e05475723790e4a2ed0598370783c300926', // Bradbury ConsensusMain
  staking: '0xce16862eaf10b97a0619bebb662991fb4a52e346', // Bradbury Staking
  slashing: '0x3927c3a6ced5de740f02f29c59eb9c253c735b6d', // Bradbury slashing (idleness strikes)
};

// topic0 -> short event code, grouped by the contract that must have emitted it.
export const TOPICS = {
  main: {
    '0xdab9102861c7483a187584d6371d88316f005af507982ccf95c110879f3ed5a5': 'New', // NewTransaction(txId, recipient, activator)
    '0x1081f7638e5a02d916250da410b76a0821bdb2b09c574c0f237830409c37d0c8': 'Activated', // TransactionActivated(txId, leader)
    '0xeeb84a2b70442f0f7263c2cc055eaaba369bc7f3d87dd784346cb4ed69679035': 'Proposed', // TransactionReceiptProposed(txId, address[] validators)
    '0xc5dd23f5cc17858ca1e3d0f06cbcc78820753b0dd2fea89d03d0d842192c1531': 'Committed', // VoteCommitted(txId, validator, isLastVote)
    '0x14d4bda97d7d28622aa0ad6e4d069bb9215b9e2346ecbdf2313b04121da0b68a': 'Revealed', // VoteRevealed(txId, validator, voteType, isLastVote, result)
    '0xb61dd9b213508bbd8e6c89d7c254d830e0ed7e8cd5bd4163a167a47b12e46e81': 'AllCommitted', // AllVotesCommitted(txId, newStatus)
    '0xf250caa116f9eac0e4e82d403f131ce0a520b6c232dbcbe270b3729b0aaca09e': 'Accepted', // TransactionAccepted(txId)
    '0x24196ec40f90671b7144e716978686b4f3c7d6b00b23da3971ef2b52af27d87f': 'Finalized', // TransactionFinalized(txId)
    '0xb9f69df2250e1788b862d0715b1dad98b2a50311c017ebb71f6cd83de656b06d': 'Undetermined', // TransactionUndetermined(txId)
    '0x0a94f6cf3e473cb72e765b24d1365bfcbef8d31a73215bb27e50df39757f578a': 'Cancelled', // TransactionCancelled(txId, cancelledBy)
    '0xe51a41760ba25c8a4ac33894d5eb8698cf110a90d4e6f764fa0579ec8767b466': 'LeaderTimeout', // TransactionLeaderTimeout(txId)
    '0x42dd93d103ec25ce3ac597cec3f3aa55b91b52ffa90a04f9e14545f4543e7c48': 'LeaderRot', // TransactionLeaderRotated(txId, newLeader)
    '0xb98cc84d56c2b022674167069cdec37b63dda2f205cae1c0e3ea4584cca0dcc5': 'LeaderRepl', // TransactionLeaderReplaced(txId, old, new)
    '0x1c717affb0f2d0bd7bccd509af90bc762d34bc45ad812ef154a3f5efdae1ca6b': 'LeaderIdle', // LeaderIdlenessProcessed(txId, old, new)
    '0xb9adb9860846c6726d973e93f6d5994ba6aa797233e2d15851d42e9c68a5dd72': 'ValRepl', // ValidatorReplaced(txId, old, new, validatorIndex)
    '0xf7861b60d3b514908b00c1461e500857f819123764586496fcddba2eb034c94c': 'ActRepl', // ActivatorReplaced(txId, old, new)
    '0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff': 'Appeal', // AppealStarted(txId, appellant, bond, address[] validators)
    '0x6ae3550300804fa352835a3e1279593d83ce88e20c9feb43302db45b1d89e6c9': 'IdleAccepted', // ProcessIdlenessAccepted(txId)
    '0xb3a6dcf1e56feb92caee0711bfd92afd8d3676f66a059b62cc0e4ab5dc461bf8': 'TribReveal', // TribunalAppealVoteRevealed(...)
  },
  staking: {
    '0x46cda53c301fdcf68b170f57e98b59fbc32ad0d522bdd36278d635e4750ac520': 'Ban', // ValidatorBannedIdleness(validator, txId, bannedAt, bannedUntil), nothing indexed
    '0x98f021e0ecab7c38e92fb55a25d5d8d422d82e26b170cee83568d7d6221353af': 'Epoch', // EpochAdvance(epoch), nothing indexed
  },
  slashing: {
    '0x8bff456eb52695ca4babf087dfbced7da0eb81279f28380481066de4f2ebd4e1': 'Strike', // SlashedFromIdleness(address,bytes32,uint256,uint256,uint8)
  },
};
export const ALL_TOPICS = [...Object.keys(TOPICS.main), ...Object.keys(TOPICS.staking), ...Object.keys(TOPICS.slashing)];
export const ALL_ADDRESSES = [ADDR.main, ADDR.staking, ADDR.slashing];

// Minimal staking and validator-wallet ABI fragments (same entries as abis.json / genlayer-js).
export const STAKING_ABI = [
  { name: 'epoch', type: 'function', stateMutability: 'view', inputs: [], outputs: [{ name: '', type: 'uint256' }] },
  { name: 'selectableValidators', type: 'function', stateMutability: 'view', inputs: [], outputs: [{ name: '', type: 'address[]' }] },
  { name: 'getValidatorQuarantineList', type: 'function', stateMutability: 'view', inputs: [], outputs: [{ name: '', type: 'address[]' }] },
  { name: 'getAllBannedValidators', type: 'function', stateMutability: 'view', inputs: [{ name: '_startIndex', type: 'uint256' }, { name: '_size', type: 'uint256' }],
    outputs: [{ name: 'validatorList', type: 'tuple[]', components: [{ name: 'validator', type: 'address' }, { name: 'untilEpochBanned', type: 'uint256' }, { name: 'permanentlyBanned', type: 'bool' }] }] },
];

export const VOTE_CLASS = { 1: 'agree', 2: 'agree', 3: 'timeout', 4: 'disagree' }; // anything else: 'other'
export const RESULT_NAME = { 1: 'Majority agree', 2: 'Majority disagree', 3: 'Majority timeout', 4: 'Deterministic violation', 5: 'No majority' };
// Strike types as read in research/idleness-bans (an inference from 24 Bradbury strikes, not documented by GenLayer).
export const STRIKE_TYPE = { 1: 'missed activation', 2: 'leader idle', 3: 'replaced before commit', 4: 'no reveal' };

// ------------------------------------------------------------------------------------------------
// Log decoding
// ------------------------------------------------------------------------------------------------
const word = (data, i) => data.slice(2 + 64 * i, 66 + 64 * i);
const words = (data) => { const n = Math.floor(((data || '0x').length - 2) / 64); const out = []; for (let i = 0; i < n; i++) out.push(word(data, i)); return out; };
const wNum = (w) => { const v = BigInt('0x' + (w || '0')); return v <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(v) : Number.NaN; };
const wAddr = (w) => '0x' + w.slice(24).toLowerCase();
const topicAddr = (t) => (t ? '0x' + t.slice(26).toLowerCase() : '');
const isAddrWord = (w) => /^0{24}/.test(w) && !/^0{40}/.test(w); // 12 zero bytes, then a value too large to be a counter
const isHashWord = (w) => !/^0{24}/.test(w);

/** Decode a dynamic `address[]` whose offset sits in data word `offsetWord`. */
export function decodeAddressArray(data, offsetWord = 0) {
  const ws = words(data);
  const off = wNum(ws[offsetWord]);
  if (!Number.isFinite(off) || off % 32) throw new Error('bad array offset');
  const at = off / 32; const len = wNum(ws[at]);
  if (!Number.isFinite(len) || at + 1 + len > ws.length) throw new Error('bad array length');
  const out = []; for (let i = 0; i < len; i++) out.push(wAddr(ws[at + 1 + i]));
  return out;
}

/**
 * SlashedFromIdleness(address validator, bytes32 txId, uint256 epoch, uint256 percentage, uint8 type).
 * The research documents the signature and the field order, but not which fields are indexed. Solidity
 * puts indexed fields in topics and the rest in data, both in declaration order, so each possible
 * layout is tried and one is accepted only if it is the single layout that satisfies the documented
 * invariants: validator is an address, txId is a hash, percentage is 100 bps (true of every event in
 * the study) and type fits a uint8. Otherwise the log is reported as undecoded, never guessed.
 */
export function decodeStrike(log) {
  const idx = log.topics.slice(1).map((t) => t.slice(2));
  const dat = words(log.data);
  if (idx.length + dat.length !== 5) return null;
  const hits = [];
  for (let mask = 0; mask < 32; mask++) {
    let bits = 0; for (let k = 0; k < 5; k++) if (mask & (1 << k)) bits++;
    if (bits !== idx.length) continue;
    let ti = 0; let di = 0; const f = [];
    for (let k = 0; k < 5; k++) f.push(mask & (1 << k) ? idx[ti++] : dat[di++]);
    const [validator, txId, epoch, pct, type] = f;
    if (!isAddrWord(validator) || !isHashWord(txId)) continue;
    if (wNum(pct) !== 100) continue;
    const e = wNum(epoch); const t = wNum(type);
    if (!(e >= 0 && e < 1e7) || !(t >= 0 && t <= 255)) continue;
    const key = `${validator}|${txId}|${e}|${t}`;
    if (!hits.some((h) => h.key === key)) hits.push({ key, validator: wAddr(validator), txId: '0x' + txId, epoch: e, type: t });
  }
  return hits.length === 1 ? hits[0] : null;
}

/**
 * Turn one raw eth_getLogs entry into a compact event, or null when it is not one of ours.
 * Shape: { b: block, i: logIndex, e: code, tx: txId, a, c: addresses, d: extra numbers/addresses, ts?: seconds }.
 * `ts` is set only when the node includes the optional `blockTimestamp` field in the log.
 */
export function decodeLog(log) {
  const address = (log.address || '').toLowerCase();
  const t0 = log.topics && log.topics[0];
  const group = address === ADDR.main ? 'main' : address === ADDR.staking ? 'staking' : address === ADDR.slashing ? 'slashing' : null;
  const e = group && TOPICS[group][t0];
  if (!e) return null;
  const ev = { b: parseInt(log.blockNumber, 16), i: parseInt(log.logIndex ?? '0x0', 16), e, tx: '', a: '', c: '', d: null };
  if (log.blockTimestamp) { const ts = parseInt(log.blockTimestamp, 16); if (Number.isFinite(ts) && ts > 0) ev.ts = ts; }
  try {
    if (group === 'main') {
      ev.tx = log.topics[1] || '';
      ev.a = topicAddr(log.topics[2]); ev.c = topicAddr(log.topics[3]);
      if (e === 'Revealed') ev.d = [wNum(word(log.data, 0)), wNum(word(log.data, 1)), wNum(word(log.data, 2))]; // voteType, isLastVote, result
      else if (e === 'Committed') ev.d = [wNum(word(log.data, 0))]; // isLastVote
      else if (e === 'Proposed') ev.d = decodeAddressArray(log.data, 0);
      else if (e === 'Appeal') ev.d = decodeAddressArray(log.data, 1); // word 0 is the bond
    } else if (e === 'Ban') {
      const w = words(log.data); if (w.length !== 4) throw new Error('ban event: expected 4 data words');
      ev.a = wAddr(w[0]); ev.tx = '0x' + w[1]; ev.d = [wNum(w[2]), wNum(w[3])]; // bannedAt, bannedUntil (epochs)
    } else if (e === 'Epoch') {
      ev.d = [wNum(word(log.data, 0))];
    } else if (e === 'Strike') {
      const s = decodeStrike(log); if (!s) throw new Error('strike event: layout not recognised');
      ev.a = s.validator; ev.tx = s.txId; ev.d = [s.epoch, s.type];
    }
  } catch (err) { return { ...ev, e: 'Undecoded', d: [e, String(err.message || err)] }; }
  return ev;
}

export const sortEvents = (evs) => evs.sort((x, y) => x.b - y.b || x.i - y.i);

/** Merge new events into a list, dropping duplicates (same block, log index and code). */
export function mergeEvents(base, extra) {
  const seen = new Set(base.map((x) => `${x.b}:${x.i}:${x.e}`));
  for (const x of extra) { const k = `${x.b}:${x.i}:${x.e}`; if (!seen.has(k)) { seen.add(k); base.push(x); } }
  return sortEvents(base);
}

// ------------------------------------------------------------------------------------------------
// Time: block -> unix seconds. Blocks are not a clock on this chain (research/consensus-timing §5),
// so exact timestamps are used for durations and interpolation only for placing events in buckets.
// ------------------------------------------------------------------------------------------------
export class TimeIndex {
  constructor(pairs = []) { this.map = new Map(pairs); this.sorted = null; }
  set(block, ts) { if (!this.map.has(block)) { this.map.set(block, ts); this.sorted = null; } }
  has(block) { return this.map.has(block); }
  exact(block) { return this.map.get(block) ?? null; }
  get size() { return this.map.size; }
  keys() { if (!this.sorted) this.sorted = [...this.map.keys()].sort((x, y) => x - y); return this.sorted; }
  /** Exact when known, otherwise linear between the nearest known blocks (clamped at the ends). */
  estimate(block) {
    const hit = this.map.get(block); if (hit != null) return hit;
    const k = this.keys(); if (!k.length) return null;
    let lo = 0; let hi = k.length - 1;
    if (block <= k[0]) return this.map.get(k[0]);
    if (block >= k[hi]) return this.map.get(k[hi]);
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (k[m] <= block) lo = m; else hi = m; }
    const t0 = this.map.get(k[lo]); const t1 = this.map.get(k[hi]);
    return Math.round(t0 + ((t1 - t0) * (block - k[lo])) / (k[hi] - k[lo]));
  }
  /** Largest time gap between neighbouring known blocks inside [from, to]: the next block to fetch. */
  widestGap(from, to) {
    const k = this.keys().filter((b) => b >= from && b <= to); let best = null;
    for (let i = 1; i < k.length; i++) {
      if (k[i] - k[i - 1] < 2) continue;
      const gap = this.map.get(k[i]) - this.map.get(k[i - 1]);
      if (!best || gap > best.gap) best = { gap, mid: Math.floor((k[i] + k[i - 1]) / 2) };
    }
    return best;
  }
  toJSON() { return this.keys().map((b) => [b, this.map.get(b)]); }
}

// ------------------------------------------------------------------------------------------------
// Statistics
// ------------------------------------------------------------------------------------------------
/** Nearest-rank percentile (p in 0..1) of a numeric array; null when empty. */
export function percentile(values, p) {
  if (!values.length) return null;
  const s = [...values].sort((x, y) => x - y);
  return s[Math.min(s.length - 1, Math.max(0, Math.ceil(p * s.length) - 1))];
}
const ratio = (n, d) => (d > 0 ? n / d : null);
const blankValidator = (addr) => ({ addr, seats: 0, commits: 0, votes: 0, agree: 0, disagree: 0, timeout: 0, other: 0, leaderSlots: 0, leaderTimeouts: 0, strikes: 0, strikesEpoch: 0, strikeTypes: {}, bans: 0, bannedUntil: null, lastBlock: 0 });

/**
 * Replay every scanned event in chain order and summarise the ones whose (estimated) time falls in
 * [fromTs, toTs). Transactions are replayed from the whole scan so a round that started just before
 * the window still has its committee when its votes arrive inside it.
 *
 * opts: { time: TimeIndex, fromTs, toTs, bucketSec, epoch (current staking epoch or null) }
 */
export function aggregate(events, opts) {
  const { time, fromTs, toTs, bucketSec, epoch = null } = opts;
  const nB = Math.max(1, Math.ceil((toTs - fromTs) / bucketSec));
  const buckets = Array.from({ length: nB }, (_, k) => ({ t: fromTs + k * bucketSec, rounds: 0, newTx: 0, accepted: 0, finalized: 0, appeals: 0, leaderTimeouts: 0, voteTimeouts: 0, reveals: 0, acceptSecs: [] }));
  const T = { newTx: 0, activations: 0, proposals: 0, appeals: 0, rounds: 0, accepted: 0, finalized: 0, undetermined: 0, cancelled: 0,
    leaderTimeouts: 0, leaderRotations: 0, validatorReplacements: 0, activatorReplacements: 0, commits: 0, reveals: 0,
    agree: 0, disagree: 0, timeout: 0, other: 0, closedRounds: 0, unanimous: 0, unanimousAgree: 0, strikes: 0, bans: 0, undecoded: 0, events: 0 };
  const results = {}; const committeeSizes = {};
  const vals = new Map(); const V = (a) => { let v = vals.get(a); if (!v) { v = blankValidator(a); vals.set(a, v); } return v; };
  const txs = new Map();
  const TX = (id) => { let t = txs.get(id); if (!t) { t = { id, newB: null, accB: null, finB: null, nAcc: 0, nAct: 0, nProp: 0, plain: true, leader: '', round: null, lastResult: null, appeals: [] }; txs.set(id, t); } return t; };
  const appealsInWindow = []; const appealedTx = new Set(); const acceptedTx = new Set();
  let latestEpoch = null;

  for (const ev of events) {
    const ts = ev.ts ?? time.estimate(ev.b);
    const inWin = ts != null && ts >= fromTs && ts < toTs;
    const bk = inWin ? buckets[Math.min(nB - 1, Math.floor((ts - fromTs) / bucketSec))] : null;
    if (inWin) T.events++;
    const touch = (a) => { const v = V(a); if (ev.b > v.lastBlock) v.lastBlock = ev.b; return v; };

    if (ev.e === 'Undecoded') { if (inWin) T.undecoded++; continue; }
    if (ev.e === 'Epoch') { latestEpoch = ev.d[0]; continue; }
    if (ev.e === 'Strike') {
      if (inWin) { T.strikes++; const v = touch(ev.a); v.strikes++; v.strikeTypes[ev.d[1]] = (v.strikeTypes[ev.d[1]] || 0) + 1; }
      if (epoch != null && ev.d[0] === epoch) V(ev.a).strikesEpoch++;
      continue;
    }
    if (ev.e === 'Ban') { if (inWin) { T.bans++; const v = touch(ev.a); v.bans++; v.bannedUntil = ev.d[1]; } continue; }

    const tx = TX(ev.tx);
    switch (ev.e) {
      case 'New': tx.newB = ev.b; if (inWin) { T.newTx++; bk.newTx++; } break;
      case 'Activated': tx.leader = ev.a; tx.nAct++; if (inWin) { T.activations++; touch(ev.a).leaderSlots++; } break;
      case 'Proposed': case 'Appeal': {
        const appeal = ev.e === 'Appeal';
        tx.round = { appeal, seated: new Set(ev.d || []), votes: new Map(), counted: inWin };
        if (appeal) {
          tx.plain = false; const rec = { tx: tx.id, block: ev.b, size: (ev.d || []).length, before: tx.lastResult, after: null }; tx.appeals.push(rec);
          if (inWin) { T.appeals++; bk.appeals++; appealsInWindow.push(rec); appealedTx.add(tx.id); }
        } else { tx.nProp++; if (inWin) T.proposals++; }
        if (inWin) { T.rounds++; bk.rounds++; const n = (ev.d || []).length; committeeSizes[n] = (committeeSizes[n] || 0) + 1; for (const a of ev.d || []) touch(a).seats++; }
        break;
      }
      case 'ValRepl': tx.plain = false; if (tx.round) { tx.round.seated.delete(ev.a); tx.round.seated.add(ev.c); } if (inWin) { T.validatorReplacements++; touch(ev.c).seats++; } break;
      case 'Committed': if (inWin) { T.commits++; touch(ev.a).commits++; } break;
      case 'Revealed': {
        const [voteType, isLast, result] = ev.d; const cls = VOTE_CLASS[voteType] || 'other';
        if (inWin) { T.reveals++; T[cls]++; bk.reveals++; if (cls === 'timeout') bk.voteTimeouts++; const v = touch(ev.a); v.votes++; v[cls]++; }
        if (tx.round) tx.round.votes.set(ev.a, cls);
        if (isLast) {
          tx.lastResult = result;
          const open = tx.appeals.find((r) => r.after == null && r.block <= ev.b && tx.round && tx.round.appeal); if (open) open.after = result;
          if (inWin) {
            T.closedRounds++; results[result] = (results[result] || 0) + 1;
            if (tx.round) {
              const cl = new Set(tx.round.votes.values()); const full = tx.round.seated.size > 0 && [...tx.round.seated].every((a) => tx.round.votes.has(a));
              if (full && cl.size === 1) { T.unanimous++; if (cl.has('agree')) T.unanimousAgree++; }
            }
          }
        }
        break;
      }
      case 'Accepted': tx.nAcc++; if (tx.accB == null) tx.accB = ev.b; if (inWin) { T.accepted++; bk.accepted++; acceptedTx.add(tx.id); tx.accIn = true; } break;
      case 'Finalized': if (tx.finB == null) tx.finB = ev.b; if (inWin) { T.finalized++; bk.finalized++; tx.finIn = true; } break;
      case 'Undetermined': if (inWin) T.undetermined++; break;
      case 'Cancelled': if (inWin) T.cancelled++; break;
      case 'LeaderTimeout': // attributed to the most recently activated leader of the transaction (full-history, Limits)
        tx.plain = false; if (inWin) { T.leaderTimeouts++; bk.leaderTimeouts++; if (tx.leader) touch(tx.leader).leaderTimeouts++; } break;
      case 'LeaderRot': case 'LeaderRepl': case 'LeaderIdle': tx.plain = false; if (inWin) T.leaderRotations++; break;
      case 'ActRepl': tx.plain = false; if (inWin) T.activatorReplacements++; break;
      default: break; // AllCommitted, IdleAccepted, TribReveal: scanned, not used in a panel
    }
  }

  // Durations use exact block timestamps only. Blocks still missing one are returned in `needBlocks`.
  const need = new Set(); const want = (b) => { if (b != null && !time.has(b)) need.add(b); };
  const accept = []; const finality = []; const appealWindow = []; const acceptOrd = []; const finalityOrd = [];
  let untimed = 0;
  for (const tx of txs.values()) {
    const ordinary = tx.plain && tx.nAct === 1 && tx.nProp === 1 && tx.nAcc === 1; // research/consensus-timing §1
    if (tx.accIn && tx.newB != null) {
      const t0 = time.exact(tx.newB); const t1 = time.exact(tx.accB);
      if (t0 != null && t1 != null) { accept.push(t1 - t0); if (ordinary) acceptOrd.push(t1 - t0); const k = Math.floor((t1 - fromTs) / bucketSec); if (k >= 0 && k < nB) buckets[k].acceptSecs.push(t1 - t0); } else { untimed++; want(tx.newB); want(tx.accB); }
    }
    if (tx.finIn && tx.newB != null) {
      const t0 = time.exact(tx.newB); const t2 = time.exact(tx.finB); const t1 = tx.accB != null ? time.exact(tx.accB) : null;
      if (t0 != null && t2 != null) { finality.push(t2 - t0); if (ordinary) finalityOrd.push(t2 - t0); if (t1 != null && ordinary) appealWindow.push(t2 - t1); } else { untimed++; want(tx.newB); want(tx.finB); }
      if (tx.accB != null && ordinary) want(tx.accB);
    }
  }
  const dist = (a) => ({ n: a.length, p50: percentile(a, 0.5), p90: percentile(a, 0.9), max: a.length ? Math.max(...a) : null });
  for (const b of buckets) { b.acceptP50 = percentile(b.acceptSecs, 0.5); b.acceptP90 = percentile(b.acceptSecs, 0.9); b.acceptN = b.acceptSecs.length; delete b.acceptSecs; }

  const outcomes = { kept: 0, changed: 0, open: 0 };
  for (const r of appealsInWindow) { if (r.after == null || r.before == null) outcomes.open++; else if (r.after === r.before) outcomes.kept++; else outcomes.changed++; }

  const hours = (toTs - fromTs) / 3600;
  const validators = [...vals.values()].filter((v) => v.seats || v.votes || v.commits || v.leaderSlots || v.strikes || v.bans || v.strikesEpoch)
    .map((v) => ({ ...v, timeoutRate: ratio(v.timeout, v.votes), agreeRate: ratio(v.agree, v.votes) }));
  return {
    window: { fromTs, toTs, hours, bucketSec },
    totals: T, results, committeeSizes, buckets, validators,
    rates: {
      roundsPerHour: T.rounds / hours,
      finalizedPerHour: T.finalized / hours,
      leaderTimeoutRate: ratio(T.leaderTimeouts, T.activations),
      validatorTimeoutRate: ratio(T.timeout, T.reveals),
      unanimousShare: ratio(T.unanimous, T.closedRounds),
      appealRate: ratio(appealedTx.size, acceptedTx.size),
    },
    appeals: { started: T.appeals, transactionsAppealed: appealedTx.size, transactionsAccepted: acceptedTx.size, outcomes, sizes: appealsInWindow.reduce((m, r) => ((m[r.size] = (m[r.size] || 0) + 1), m), {}) },
    timing: { accept: dist(accept), finality: dist(finality), acceptOrdinary: dist(acceptOrd), finalityOrdinary: dist(finalityOrd), appealWindow: dist(appealWindow), untimed },
    needBlocks: [...need].sort((x, y) => y - x),
    transactions: txs.size, latestEpochEvent: latestEpoch,
  };
}

// ------------------------------------------------------------------------------------------------
// Cache: events are stored with transaction ids and addresses interned, which keeps a week of
// Bradbury consensus well inside the localStorage quota.
// ------------------------------------------------------------------------------------------------
export const CACHE_VERSION = 1;
export function packCache({ lo, hi, events, time, savedAt }) {
  const strs = []; const ix = new Map();
  const id = (s) => { if (!s) return -1; let k = ix.get(s); if (k == null) { k = strs.length; strs.push(s); ix.set(s, k); } return k; };
  const ev = events.map((x) => [x.b, x.i, x.e, id(x.tx), id(x.a), id(x.c), Array.isArray(x.d) ? x.d.map((v) => (typeof v === 'string' && v.startsWith('0x') ? { s: id(v) } : v)) : null]);
  return { v: CACHE_VERSION, chain: CHAIN_ID, main: ADDR.main, lo, hi, savedAt, strs, ev, ts: time.toJSON() };
}
export function unpackCache(c) {
  if (!c || c.v !== CACHE_VERSION || c.chain !== CHAIN_ID || c.main !== ADDR.main || !Array.isArray(c.ev) || !Array.isArray(c.strs)) return null;
  if (!Number.isInteger(c.lo) || !Number.isInteger(c.hi) || c.lo > c.hi + 1) return null;
  const s = (k) => (k >= 0 ? c.strs[k] ?? '' : '');
  const events = c.ev.map(([b, i, e, tx, a, cc, d]) => ({ b, i, e, tx: s(tx), a: s(a), c: s(cc), d: Array.isArray(d) ? d.map((v) => (v && typeof v === 'object' ? s(v.s) : v)) : null }));
  return { lo: c.lo, hi: c.hi, savedAt: c.savedAt || 0, events: sortEvents(events), time: new TimeIndex(Array.isArray(c.ts) ? c.ts : []) };
}

// ------------------------------------------------------------------------------------------------
// RPC: strictly one request at a time, a pause between requests, and a growing wait on rate limits.
// ------------------------------------------------------------------------------------------------
export const PACE_MS = 250;
export const BACKOFF_MS = 2500;
export const isRateLimit = (status, body) => status === 429 || body?.error?.code === -32017 || body?.error?.code === 429 || /rate.?limit|too many requests/i.test(body?.error?.message || '');

export function createRpc({ url = DEFAULT_RPC, fetchImpl, sleep, pace = PACE_MS, backoff = BACKOFF_MS, maxAttempts = 6, timeoutMs = 25000, onEvent } = {}) {
  const doFetch = fetchImpl || ((...a) => globalThis.fetch(...a));
  const wait = sleep || ((ms) => new Promise((r) => setTimeout(r, ms)));
  const stats = { requests: 0, ok: 0, retries: 0, rateLimited: 0, failed: 0, lastOkAt: 0, lastLatencyMs: null, lastError: null };
  let chain = Promise.resolve(); let id = 0; let first = true;
  async function once(method, params) {
    const ctl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer = ctl ? setTimeout(() => ctl.abort(), timeoutMs) : null;
    try {
      const res = await doFetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', id: ++id, method, params }), signal: ctl?.signal });
      let body = null; try { body = await res.json(); } catch { /* non-JSON answer */ }
      return { status: res.status, body };
    } finally { if (timer) clearTimeout(timer); }
  }
  async function run(method, params) {
    for (let attempt = 1; ; attempt++) {
      if (!first) await wait(pace); first = false;
      stats.requests++; const t0 = Date.now(); let out = null; let netErr = null;
      try { out = await once(method, params); } catch (e) { netErr = e; }
      if (out && out.status >= 200 && out.status < 300 && out.body && 'result' in out.body && !out.body.error) {
        stats.ok++; stats.lastOkAt = Date.now(); stats.lastLatencyMs = stats.lastOkAt - t0; return out.body.result;
      }
      const limited = out ? isRateLimit(out.status, out.body) : false;
      const transient = limited || !!netErr || (out && (out.status >= 500 || !out.body));
      const message = netErr ? `network: ${netErr.message || netErr}` : out.body?.error ? `rpc ${out.body.error.code}: ${out.body.error.message}` : `http ${out.status}`;
      if (!transient || attempt >= maxAttempts) { stats.failed++; stats.lastError = message; const err = new Error(`${method}: ${message}`); err.rateLimited = limited; err.code = out?.body?.error?.code; throw err; }
      stats.retries++; if (limited) stats.rateLimited++;
      onEvent?.({ type: 'retry', method, attempt, limited, message });
      await wait(backoff * attempt);
    }
  }
  const call = (method, params = []) => { const p = chain.then(() => run(method, params)); chain = p.catch(() => {}); return p; };
  return { call, stats, url };
}

export const hex = (n) => '0x' + n.toString(16);
export const CHUNK = { start: 2000, min: 250, max: 5000 };

/**
 * Scan [from, to] with bounded eth_getLogs ranges, newest first ('desc') or oldest first ('asc').
 * The range shrinks when the node refuses or returns a lot, and grows again (up to CHUNK.max) when
 * results are small. onChunk({ from, to, logs }) may return false to stop early.
 */
export async function scanLogs(rpc, { from, to, direction = 'desc', onChunk, size = CHUNK.start }) {
  let lo = from; let hi = to; let fails = 0;
  while (lo <= hi) {
    const a = direction === 'desc' ? Math.max(lo, hi - size + 1) : lo;
    const b = direction === 'desc' ? hi : Math.min(hi, lo + size - 1);
    let logs;
    try { logs = await rpc.call('eth_getLogs', [{ address: ALL_ADDRESSES, fromBlock: hex(a), toBlock: hex(b), topics: [ALL_TOPICS] }]); fails = 0; } catch (e) {
      if (size > CHUNK.min) { size = Math.max(CHUNK.min, Math.floor(size / 2)); continue; }
      if (++fails >= 3) throw e;
      continue;
    }
    if (!Array.isArray(logs)) throw new Error('eth_getLogs: unexpected answer');
    if (direction === 'desc') hi = a - 1; else lo = b + 1;
    const keep = await onChunk({ from: a, to: b, logs });
    if (keep === false) return { stoppedAt: direction === 'desc' ? a : b };
    if (logs.length > 6000) size = Math.max(CHUNK.min, Math.floor(size / 2)); else if (logs.length < 1500) size = Math.min(CHUNK.max, size * 2);
  }
  return { stoppedAt: direction === 'desc' ? from : to };
}

export const WINDOWS = {
  '6h': { label: '6 hours', sec: 6 * 3600, bucketSec: 1800 },
  '24h': { label: '24 hours', sec: 24 * 3600, bucketSec: 3600 },
  '3d': { label: '3 days', sec: 3 * 86400, bucketSec: 3 * 3600 },
  '7d': { label: '7 days', sec: 7 * 86400, bucketSec: 6 * 3600 },
};
