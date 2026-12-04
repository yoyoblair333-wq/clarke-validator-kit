// Validator profile pages (Clarke and Bradbury): pure decoding, per-validator reconstruction and text summary.
// No DOM access in this file, so it runs unchanged in the browser bundle and in the node tests.
//
// Nothing here is a new decoder for an event another page already reads. It reuses:
//   * src/consensus/core.mjs  decodeLog (all consensus-main events, VoteRevealed vote types, committees), createRpc,
//                              packCache/unpackCache (interned event cache), VOTE_CLASS, RESULT_NAME, STRIKE_TYPE.
//   * src/chooser/core.mjs    deployments, decodeStakingLog / decodeFields (staking events), decodeStrikeLog,
//                              epochIndex (block -> epoch), toGen, scanRange, createBatcher.
// What this file adds (details and formulas: docs/VALIDATOR_PROFILES.md):
//   * Five more staking events from the genlayer-js 2.2.0 STAKING_ABI that the chooser does not read
//     (quarantine in/out, ban removed, all bans removed, validator claim). Topics re-derived in the tests.
//   * OwnershipTransferred(address indexed previousOwner, address indexed newOwner): the OpenZeppelin Ownable event,
//     as declared in the genlayer-js ConsensusMain ABI. The validator-wallet ABI in the SDK declares no events, but
//     its errors (OwnableUnauthorizedAccount, OwnableInvalidOwner) are OpenZeppelin Ownable's, which emits this event.
//     If a wallet emits none, the page shows the current owner() only and says so.
//   * Address-filtered consensus scans (the validator is an indexed topic in VoteCommitted, VoteRevealed,
//     TransactionActivated, ValidatorReplaced and the leader-change events) and a per-transaction context
//     fetch (topic1 = txId) that rebuilds each round the validator was part of and its outcome.
// Not derivable from documented events, so not shown: identity change history (the wallet ABI has setIdentity()
// but declares no event for it), intermediate operator changes (initiate/completeOperatorTransfer declare no event).
import { decodeLog as decodeConsensusLog, TOPICS as CTOPICS, ADDR as BRADBURY, VOTE_CLASS, RESULT_NAME, STRIKE_TYPE, packCache, unpackCache, TimeIndex } from '../consensus/core.mjs';
import { DEPLOYMENTS, DEP_LIST, SCAN_FLOOR, STAKING_EVENTS, decodeFields, decodeStakingLog, decodeStrikeLog, STRIKE_TOPIC, epochIndex, toGen, byChain } from '../chooser/core.mjs';

export { DEPLOYMENTS, DEP_LIST, SCAN_FLOOR, VOTE_CLASS, RESULT_NAME, STRIKE_TYPE, STRIKE_TOPIC, toGen };
export const CHAIN_ID = 4221;

// ------------------------------------------------------------------------------------------------
// Topics
// ------------------------------------------------------------------------------------------------
/** consensus event code -> topic0 (inverse of the consensus page's table). */
export const T = Object.fromEntries(Object.entries(CTOPICS.main).map(([topic, code]) => [code, topic]));
export const CONTEXT_TOPICS = Object.keys(CTOPICS.main);

// Staking events from genlayer-js 2.2.0 STAKING_ABI that src/chooser/core.mjs does not decode.
export const EXTRA_STAKING_EVENTS = {
  '0x6917318dac70d2950cf691aa372c972b60d4a75903e00a01f89a795a70de6837': ['Quarantined', ['address', 'uint']], // ValidatorQuarantined(validator, quarantinedAt)
  '0xafe1b5701d937b2e60b3848d1cfa44c92f6199d8e1c5bd2cec4ad0e153d078ab': ['QuarantineRemoved', ['address']], // ValidatorQuarantineRemoved(validator)
  '0x14ad70993200099d43e1f87a4c680f1a748142d340ffc4197c6eb268a725622c': ['BanRemoved', ['address']], // ValidatorBanRemoved(validator)
  '0x59dd5c64d1987c202422ae7f4a43661c8a5c1bc51299a1c3dd35c1546ee1842c': ['AllBansRemoved', []], // AllValidatorBansRemoved()
  '0xe71b3808a03ec3abf96c85c4ab34d58813e0f0abfddc97761acc10cfc1318cfe': ['VClaim', ['address', 'uint']], // ValidatorClaim(validator, amount)
};
export const PROFILE_STAKING_TOPICS = [...Object.keys(STAKING_EVENTS), ...Object.keys(EXTRA_STAKING_EVENTS)];
export const OWNERSHIP_TOPIC = '0x8be0079c531659141344cd1fd0a4f28419497f9722a3daafe3b4186f6b6457e0'; // OwnershipTransferred(address,address)

const small = (big) => (big <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(big) : Number.NaN);
const n16 = (x) => parseInt(x ?? '0x0', 16);
export const isAddress = (s) => /^0x[0-9a-fA-F]{40}$/.test(String(s || '').trim());
export const addrTopic = (a) => '0x' + '0'.repeat(24) + String(a).slice(2).toLowerCase();
const topicAddr = (t) => (t ? '0x' + t.slice(26).toLowerCase() : '');

// ------------------------------------------------------------------------------------------------
// Decoding
// ------------------------------------------------------------------------------------------------
/** Every staking event the profile uses: the chooser's set first, then the five extra ones. */
export function decodeProfileStakingLog(log) {
  const known = decodeStakingLog(log); if (known) return known;
  const address = (log.address || '').toLowerCase();
  const dep = DEP_LIST.find((d) => d.staking === address);
  const spec = dep && EXTRA_STAKING_EVENTS[log.topics?.[0]];
  if (!spec) return null;
  const [e, types] = spec;
  const base = { dep: dep.key, b: n16(log.blockNumber), i: n16(log.logIndex), e };
  const f = decodeFields(log, types);
  if (!f) return { ...base, e: 'Undecoded', why: `${e}: layout not recognised` };
  switch (e) {
    case 'Quarantined': return { ...base, v: f[0], at: small(f[1]) };
    case 'QuarantineRemoved': case 'BanRemoved': return { ...base, v: f[0] };
    case 'AllBansRemoved': return base;
    case 'VClaim': return { ...base, v: f[0], amount: f[1] };
    default: return null;
  }
}

/**
 * A consensus-main log of either deployment -> the consensus page's compact event plus `dep`.
 * src/consensus/core.mjs decodeLog only accepts Bradbury's address; both deployments use the same ConsensusMain ABI
 * (asserted in the tests), so a Clarke log is decoded by handing it over under Bradbury's address.
 */
export function decodeMainLog(log) {
  const dep = DEP_LIST.find((d) => d.main === (log.address || '').toLowerCase());
  if (!dep) return null;
  const ev = decodeConsensusLog({ ...log, address: BRADBURY.main });
  return ev ? { ...ev, dep: dep.key } : null;
}

/** OwnershipTransferred(previousOwner indexed, newOwner indexed) on a validator wallet. */
export function decodeOwnershipLog(log) {
  if (log.topics?.[0] !== OWNERSHIP_TOPIC || (log.topics || []).length !== 3) return null;
  return { b: n16(log.blockNumber), i: n16(log.logIndex), e: 'Owner', wallet: (log.address || '').toLowerCase(), prev: topicAddr(log.topics[1]), next: topicAddr(log.topics[2]), h: (log.transactionHash || '').toLowerCase() };
}

// ------------------------------------------------------------------------------------------------
// Scan filters
// ------------------------------------------------------------------------------------------------
/** The two eth_getLogs filters that find every consensus event naming the validator in an indexed topic. */
export function ownFilters(dep, addr) {
  const t = addrTopic(addr);
  return [
    // topic2: VoteCommitted.validator, VoteRevealed.validator, TransactionActivated.leader, ValidatorReplaced.oldValidator,
    //         TransactionLeaderRotated.newLeader, TransactionLeaderReplaced.oldLeader, LeaderIdlenessProcessed.oldLeader
    { address: dep.main, topics: [[T.Committed, T.Revealed, T.Activated, T.ValRepl, T.LeaderRot, T.LeaderRepl, T.LeaderIdle], null, t] },
    // topic3: ValidatorReplaced.newValidator, TransactionLeaderReplaced.newLeader, LeaderIdlenessProcessed.newLeader
    { address: dep.main, topics: [[T.ValRepl, T.LeaderRepl, T.LeaderIdle], null, null, t] },
  ];
}
/** Every consensus event of a group of transactions (topic1 = any of txIds). */
export const contextFilter = (dep, txIds) => ({ address: dep.main, topics: [CONTEXT_TOPICS, txIds] });

/** Group transaction ids (with the first block the validator touched each) into context requests of `size`, newest first. */
export const CONTEXT = { size: 25, before: 3000, after: 20000 };
export function contextBatches(txFirstBlock, { size = CONTEXT.size, before = CONTEXT.before, after = CONTEXT.after, head = Infinity, priority = [] } = {}) {
  const pri = new Set(priority);
  const list = [...txFirstBlock.entries()].sort((x, y) => (pri.has(y[0]) - pri.has(x[0])) || y[1] - x[1]);
  const out = [];
  for (let k = 0; k < list.length; k += size) {
    const part = list.slice(k, k + size); const bs = part.map((x) => x[1]);
    out.push({ txIds: part.map((x) => x[0]), from: Math.max(SCAN_FLOOR, Math.min(...bs) - before), to: Math.min(head, Math.max(...bs) + after) });
  }
  return out;
}

// ------------------------------------------------------------------------------------------------
// One transaction, seen from one validator
// ------------------------------------------------------------------------------------------------
/**
 * All decoded consensus events of one transaction -> a compact, cacheable record of the rounds `addr` took part in.
 * Rounds start at TransactionReceiptProposed or AppealStarted (as in the consensus page's replay). The leader is the
 * most recently activated one, and a TransactionLeaderTimeout is attributed to it (same rule as the consensus page).
 * { c: contract (NewTransaction recipient), r: [{ k: 0 proposal | 1 appeal | null unknown, b, s: seated, l: led,
 *   vt: own vote type, cm: committed, x: replaced out, res: round result }], f: last round result, lt: leader timeouts
 *   while led by addr, acc, fin, und, can, ap: appeals }
 */
export function summarizeTx(events, addr) {
  const a = addr.toLowerCase();
  const out = { c: null, r: [], f: null, lt: 0, acc: false, fin: false, und: false, can: false, ap: 0 };
  let leader = ''; let round = null;
  const implicit = (b) => { round = { k: null, b, s: true, l: false, vt: null, cm: false, x: false, res: null }; out.r.push(round); return round; };
  for (const ev of [...events].sort(byChain)) {
    switch (ev.e) {
      case 'New': out.c = ev.a && !/^0x0{40}$/.test(ev.a) ? ev.a : null; break;
      case 'Activated': leader = ev.a; break;
      case 'Proposed': case 'Appeal': {
        const appeal = ev.e === 'Appeal'; if (appeal) out.ap++;
        round = { k: appeal ? 1 : 0, b: ev.b, s: (ev.d || []).includes(a), l: !appeal && leader === a, vt: null, cm: false, x: false, res: null };
        out.r.push(round); break;
      }
      case 'ValRepl': if (!round) break; if (ev.c === a) round.s = true; if (ev.a === a) round.x = true; break;
      case 'Committed': if (ev.a === a) (round || implicit(ev.b)).cm = true; break;
      case 'Revealed': {
        if (ev.a === a) (round || implicit(ev.b)).vt = ev.d[0];
        if (ev.d[1]) { if (round) round.res = ev.d[2]; out.f = ev.d[2]; }
        break;
      }
      case 'LeaderTimeout': if (leader && leader === a) out.lt++; break;
      case 'Accepted': out.acc = true; break;
      case 'Finalized': out.fin = true; break;
      case 'Undetermined': out.und = true; break;
      case 'Cancelled': out.can = true; break;
      default: break;
    }
  }
  out.r = out.r.filter((r) => r.s || r.l || r.vt != null || r.cm || r.x);
  return out;
}

/** Did a vote match an outcome? agree <-> Majority agree (1), disagree <-> Majority disagree (2), timeout <-> Majority timeout (3). */
const RESULT_CLASS = { 1: 'agree', 2: 'disagree', 3: 'timeout' };
export function matches(voteType, result) {
  const v = VOTE_CLASS[voteType]; const r = RESULT_CLASS[result];
  if (!v || !r) return null;
  return v === r;
}

// ------------------------------------------------------------------------------------------------
// The profile
// ------------------------------------------------------------------------------------------------
const ratio = (n, d) => (d > 0 ? n / d : null);
/**
 * input: { addr, dep, view (current reads or null), stakingEvents (decoded, this deployment, any validator),
 *          strikes (decoded, any contract), own (decoded consensus events naming addr), txInfo (Map txId -> summarizeTx),
 *          ownerEvents (decoded OwnershipTransferred on the wallet) }
 */
export function buildProfile(input) {
  const a = input.addr.toLowerCase(); const dep = input.dep; const view = input.view || null;
  const stk = (input.stakingEvents || []).filter((x) => x.e !== 'Undecoded' && (!x.dep || x.dep === dep));
  const E = epochIndex(stk);
  const mine = stk.filter((x) => x.v === a).sort(byChain);
  const own = (input.own || []).filter((x) => x.e !== 'Undecoded' && (!x.dep || x.dep === dep)).sort(byChain);
  const txInfo = input.txInfo instanceof Map ? input.txInfo : new Map(Object.entries(input.txInfo || {}));
  const strikes = (input.strikes || []).filter((s) => s.e === 'Strike' && s.v === a).map((s) => ({ b: s.b, tx: s.tx, epoch: E.epochAt(s.b), epochField: s.epochField, type: s.type, typeName: STRIKE_TYPE[s.type] || `type ${s.type}`, src: s.src })).sort(byChain);
  const epochNow = Math.max(view?.epoch ?? 0, E.adv.length ? E.adv[E.adv.length - 1].epoch : 0);

  // ---- owner and operator ----------------------------------------------------------------------------
  const join = mine.find((x) => x.e === 'VJoin') || null;
  const ownerHist = (input.ownerEvents || []).filter((x) => x.e === 'Owner').sort(byChain).map((x) => ({ b: x.b, prev: x.prev, next: x.next, h: x.h || '' }));
  const lastOwnerEvent = ownerHist.length ? ownerHist[ownerHist.length - 1].next : null;
  const owner = { current: view?.owner || null, history: ownerHist, changes: ownerHist.filter((x) => !/^0x0{40}$/.test(x.prev)).length,
    consistent: view?.owner && lastOwnerEvent ? view.owner === lastOwnerEvent : null };
  const operator = { atJoin: join ? join.who : null, joinBlock: join ? join.b : null, current: view?.operator || null,
    changedSinceJoin: join && view?.operator ? join.who !== view.operator : null };

  // ---- stake timeline (forward from zero) -----------------------------------------------------------
  let V = 0n; let D = 0n; const stake = [];
  for (const x of mine) {
    let dV = 0n; let dD = 0n;
    if (x.e === 'VJoin' || x.e === 'VDeposit') dV = x.amount; else if (x.e === 'VExit') dV = -x.amount;
    else if (x.e === 'DJoin') dD = x.amount; else if (x.e === 'DExit') dD = -x.amount;
    else if (x.e === 'Prime') { dV = x.vR; dD = x.dR; } else if (x.e === 'Slash') { dV = -x.vS; dD = -x.dS; }
    else if (x.e !== 'VClaim') continue;
    V += dV; D += dD;
    stake.push({ b: x.b, epoch: E.epochAt(x.b), e: x.e, who: x.who || null, dV: toGen(dV), dD: toGen(dD), V: toGen(V), D: toGen(D), claim: x.e === 'VClaim' ? toGen(x.amount) : null, primeEpoch: x.e === 'Prime' ? x.epoch : null });
  }
  const recon = view ? { viewSelf: toGen(view.vStake ?? 0n), viewDelegated: toGen(view.dStake ?? 0n), rebuiltSelf: toGen(V), rebuiltDelegated: toGen(D) } : null;
  if (recon) { recon.diffSelf = recon.viewSelf - recon.rebuiltSelf; recon.diffDelegated = recon.viewDelegated - recon.rebuiltDelegated; }
  const delegators = new Map(); for (const x of mine) if (x.e === 'DJoin' || x.e === 'DExit') delegators.set(x.who, (delegators.get(x.who) || 0n) + (x.e === 'DJoin' ? x.amount : -x.amount));

  // ---- bans, quarantine, slashes -------------------------------------------------------------------
  const bans = mine.filter((x) => x.e === 'Ban').map((x) => ({ b: x.b, from: x.from, until: x.until, tx: x.tx }));
  const banLifts = stk.filter((x) => (x.e === 'BanRemoved' && x.v === a) || (x.e === 'AllBansRemoved' && bans.some((y) => y.b <= x.b))).map((x) => ({ b: x.b, all: x.e === 'AllBansRemoved', epoch: E.epochAt(x.b) }));
  const quarantine = mine.filter((x) => x.e === 'Quarantined' || x.e === 'QuarantineRemoved').map((x) => ({ b: x.b, e: x.e === 'Quarantined' ? 'in' : 'out', at: x.at ?? null, epoch: E.epochAt(x.b) }));
  const slashes = mine.filter((x) => x.e === 'Slash').map((x) => ({ b: x.b, epoch: x.epoch, self: toGen(x.vS), delegated: toGen(x.dS) }));
  const primes = mine.filter((x) => x.e === 'Prime');

  // ---- rounds --------------------------------------------------------------------------------------
  const byTx = new Map();
  for (const ev of own) { if (!ev.tx) continue; let g = byTx.get(ev.tx); if (!g) { g = []; byTx.set(ev.tx, g); } g.push(ev); }
  const rounds = []; let withContext = 0;
  for (const [tx, evs] of byTx) {
    const info = txInfo.get(tx);
    if (info) {
      withContext++;
      for (const r of info.r) rounds.push({ tx, b: r.b, kind: r.k === 1 ? 'appeal' : r.k === 0 ? 'proposal' : 'round', seated: r.s, led: r.l, vt: r.vt, vote: r.vt == null ? null : VOTE_CLASS[r.vt] || 'other', committed: r.cm, replaced: r.x, res: r.res, final: info.f, contract: info.c, ctx: true, accepted: info.acc, finalized: info.fin });
      continue;
    }
    let any = false;
    for (const ev of evs) {
      if (ev.e === 'Revealed' && ev.a === a) { any = true; rounds.push({ tx, b: ev.b, kind: 'round', seated: true, led: false, vt: ev.d[0], vote: VOTE_CLASS[ev.d[0]] || 'other', committed: true, replaced: false, res: ev.d[1] ? ev.d[2] : null, final: null, contract: null, ctx: false }); }
    }
    if (!any) {
      const first = evs[0];
      rounds.push({ tx, b: first.b, kind: 'round', seated: evs.some((e) => e.e === 'Committed' || (e.e === 'ValRepl' && e.c === a)), led: evs.some((e) => e.e === 'Activated' && e.a === a), vt: null, vote: null, committed: evs.some((e) => e.e === 'Committed'), replaced: evs.some((e) => e.e === 'ValRepl' && e.a === a), res: null, final: null, contract: null, ctx: false });
    }
  }
  rounds.sort((x, y) => y.b - x.b || (x.tx < y.tx ? -1 : 1));
  for (const r of rounds) { r.epoch = E.epochAt(r.b); r.agreeRound = r.vt == null || r.res == null ? null : matches(r.vt, r.res); r.agreeFinal = r.vt == null || r.final == null ? null : matches(r.vt, r.final); }

  // ---- epoch table -------------------------------------------------------------------------------
  const ep = new Map();
  const row = (e) => { let r = ep.get(e); if (!r) { r = { epoch: e, rounds: 0, seated: 0, votes: 0, agree: 0, disagree: 0, timeout: 0, other: 0, commits: 0, leaderSlots: 0, leaderTimeouts: 0, validatorRewards: 0, delegatorRewards: 0, feeRewards: 0, feePenalties: 0, strikes: 0, slashes: 0, bans: 0, endSelf: null, endDelegated: null }; ep.set(e, r); } return r; };
  const firstLead = new Map();
  for (const ev of own) {
    const r = row(E.epochAt(ev.b));
    if (ev.e === 'Revealed' && ev.a === a) { r.votes++; r[VOTE_CLASS[ev.d[0]] || 'other']++; }
    else if (ev.e === 'Committed' && ev.a === a) r.commits++;
    else if (ev.e === 'Activated' && ev.a === a) { r.leaderSlots++; if (!firstLead.has(ev.tx)) firstLead.set(ev.tx, ev.b); }
  }
  for (const [tx, b] of firstLead) { const info = txInfo.get(tx); if (info && info.lt) row(E.epochAt(b)).leaderTimeouts += info.lt; }
  for (const r of rounds) { const x = row(r.epoch); x.rounds++; if (r.seated) x.seated++; }
  for (const p of primes) { const x = row(p.epoch); x.validatorRewards += toGen(p.vR); x.delegatorRewards += toGen(p.dR); x.feeRewards += toGen(p.feeR); x.feePenalties += toGen(p.feeP); }
  for (const s of strikes) row(s.epoch).strikes++;
  for (const s of slashes) row(s.epoch).slashes++;
  for (const bn of bans) row(bn.from).bans++;
  for (const pt of stake) { const x = row(pt.epoch); x.endSelf = pt.V; x.endDelegated = pt.D; }
  const epochs = [...ep.values()].sort((x, y) => y.epoch - x.epoch);
  // carry the stake forward through epochs with no stake event
  let lastS = null; let lastD = null;
  for (const r of [...epochs].reverse()) { if (r.endSelf == null) { r.endSelf = lastS; r.endDelegated = lastD; } else { lastS = r.endSelf; lastD = r.endDelegated; } }

  // ---- totals -------------------------------------------------------------------------------------
  const sum = (k) => epochs.reduce((t, r) => t + r[k], 0);
  const votes = sum('votes');
  const cmpR = rounds.filter((r) => r.agreeRound != null); const cmpF = rounds.filter((r) => r.agreeFinal != null);
  const totals = {
    rounds: rounds.length, seated: rounds.filter((r) => r.seated).length, votes, agree: sum('agree'), disagree: sum('disagree'), timeout: sum('timeout'), other: sum('other'), commits: sum('commits'),
    leaderSlots: sum('leaderSlots'), leaderTimeouts: sum('leaderTimeouts'), rewardsValidator: sum('validatorRewards'), rewardsDelegator: sum('delegatorRewards'), feeRewards: sum('feeRewards'), feePenalties: sum('feePenalties'),
    primes: primes.length, primedEpochs: new Set(primes.map((p) => p.epoch)).size, strikes: strikes.length, bans: bans.length, slashes: slashes.length, slashedSelf: slashes.reduce((t, s) => t + s.self, 0), slashedDelegated: slashes.reduce((t, s) => t + s.delegated, 0),
    quarantined: quarantine.filter((q) => q.e === 'in').length, replaced: rounds.filter((r) => r.replaced).length,
    delegatorsEver: delegators.size, delegatorsNetPositive: [...delegators.values()].filter((v) => v > 0n).length,
  };
  const agreement = {
    round: { n: cmpR.length, agree: cmpR.filter((r) => r.agreeRound).length, rate: ratio(cmpR.filter((r) => r.agreeRound).length, cmpR.length) },
    final: { n: cmpF.length, agree: cmpF.filter((r) => r.agreeFinal).length, rate: ratio(cmpF.filter((r) => r.agreeFinal).length, cmpF.length) },
  };
  const rates = { agree: ratio(totals.agree, votes), disagree: ratio(totals.disagree, votes), timeout: ratio(totals.timeout, votes), leaderTimeout: ratio(totals.leaderTimeouts, totals.leaderSlots) };

  let status = 'Unknown';
  if (view) status = view.bannedNow ? 'Banned' : view.quarantined ? 'Quarantined' : view.selectable ? 'Selectable' : view.joined === false ? 'Not a validator here' : 'Not selectable';
  const firstBlock = Math.min(...[join?.b, own[0]?.b, mine[0]?.b].filter((x) => x != null)) ;

  return {
    addr: a, dep, status, epochNow, identity: view?.identity || null, owner, operator,
    firstBlock: Number.isFinite(firstBlock) ? firstBlock : null, joinEpoch: join ? E.epochAt(join.b) : null,
    stake, recon, bans, banLifts, quarantine, slashes, strikes, rounds, epochs, totals, agreement, rates,
    coverage: { transactions: byTx.size, withContext, ownEvents: own.length },
  };
}

// ------------------------------------------------------------------------------------------------
// Paging, search
// ------------------------------------------------------------------------------------------------
export function page(list, n, size = 50) {
  const pages = Math.max(1, Math.ceil(list.length / size)); const p = Math.min(Math.max(1, n | 0), pages);
  return { page: p, pages, size, total: list.length, items: list.slice((p - 1) * size, p * size) };
}
/** Index search: every term must match moniker, address, owner or operator (case-insensitive). */
export function searchValidators(rows, q) {
  const terms = String(q || '').toLowerCase().split(/\s+/).filter(Boolean);
  if (!terms.length) return rows;
  return rows.filter((r) => { const hay = `${r.moniker || ''} ${r.addr} ${r.owner || ''} ${r.operator || ''}`.toLowerCase(); return terms.every((t) => hay.includes(t)); });
}
export const profileUrl = (base, addr, net) => `${base}validator.html?addr=${addr.toLowerCase()}&net=${net}`;

// ------------------------------------------------------------------------------------------------
// Plain-text summary for copy and paste
// ------------------------------------------------------------------------------------------------
const g = (n, d = 0) => (n == null || !Number.isFinite(n) ? '-' : Number(n).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d }));
const p1 = (r) => (r == null ? '-' : `${g(r * 100, 1)}%`);
export function summaryText(pr, { url = '', at = '', depName = '' } = {}) {
  const t = pr.totals; const id = pr.identity || {};
  const name = id.moniker ? `${id.moniker} (${pr.addr})` : pr.addr;
  const lines = [
    `GenLayer validator ${name}`,
    `${depName || pr.dep} on chain ${CHAIN_ID} · status ${pr.status} · epoch ${pr.epochNow}${pr.joinEpoch != null ? ` · joined in epoch ${pr.joinEpoch}` : ''}`,
    pr.recon ? `Stake now: ${g(pr.recon.viewSelf)} GEN self + ${g(pr.recon.viewDelegated)} GEN delegated` : null,
    `Votes revealed: ${g(t.votes)} (agree ${p1(pr.rates.agree)}, disagree ${p1(pr.rates.disagree)}, timeout ${p1(pr.rates.timeout)})`,
    `Leader: ${g(t.leaderSlots)} activations, ${g(t.leaderTimeouts)} leader timeouts`,
    `Agreement with the final outcome: ${p1(pr.agreement.final.rate)} of ${g(pr.agreement.final.n)} comparable rounds`,
    `Rewards primed: ${g(t.rewardsValidator + t.rewardsDelegator)} GEN in ${g(t.primedEpochs)} epochs (${g(t.rewardsDelegator)} GEN to delegators)`,
    `Idleness strikes ${g(t.strikes)} · bans ${g(t.bans)} · slashes ${g(t.slashes)} · quarantined ${g(t.quarantined)}`,
    `Read from on-chain events${at ? ` at ${at}` : ''}${pr.coverage.transactions ? ` · round outcomes loaded for ${g(pr.coverage.withContext)} of ${g(pr.coverage.transactions)} transactions` : ''}`,
    url || null,
  ];
  return lines.filter(Boolean).join('\n');
}

// ------------------------------------------------------------------------------------------------
// Cache: own consensus events reuse the consensus page's interned format; tx summaries are already compact.
// ------------------------------------------------------------------------------------------------
export const CACHE_VERSION = 1;
export const packOwn = ({ lo, hi, events, savedAt }) => packCache({ lo, hi, events: events.map(({ dep, ...e }) => e), time: new TimeIndex(), savedAt });
export function unpackOwn(c, dep) { const u = unpackCache(c); return u ? { lo: u.lo, hi: u.hi, savedAt: u.savedAt, events: u.events.map((e) => ({ ...e, dep })) } : null; }
