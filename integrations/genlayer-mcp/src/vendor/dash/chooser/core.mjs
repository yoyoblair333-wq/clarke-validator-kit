// Delegator's validator chooser (Clarke and Bradbury): pure decoding, reconstruction and scoring logic.
// No DOM access in this file, so it runs unchanged in the browser bundle and in the node tests.
//
// Where every constant and rule comes from (details and formulas: docs/DELEGATOR_CHOOSER.md):
//   * Staking contract addresses: genlayer-js 2.2.0 `testnetClarke` / `testnetBradbury` (asserted in the tests).
//     Consensus main addresses: the same SDK configs (Bradbury via src/consensus/core.mjs, Clarke via
//     src/contracts/core.mjs). Bradbury's slashing contract: research/idleness-bans.
//   * Staking event topics: keccak of the genlayer-js 2.2.0 STAKING_ABI event signatures (re-derived in the tests).
//     The SDK marks none of these fields as indexed; research/staking-events and the Ban decoder in
//     src/consensus/core.mjs (four data words) agree for the events they read.
//   * SlashedFromIdleness (strikes), its layout decoder and the strike-type reading: src/consensus/core.mjs,
//     research/idleness-bans, research/three-strikes (strikes counted by the epoch current at their block).
//   * VoteRevealed vote types (3 = timeout): research/full-history, as in src/consensus/core.mjs.
//   * Selection weight (alpha 0.6, beta 0.5 on alpha*self + (1-alpha)*delegated): GenLayer staking docs, as
//     quoted in research/validator-earnings; beta = 0.5 tested on chain in research/stake-economics.
//   * Two-epoch activation delay for deposits: GenLayer staking docs, confirmed in research/stake-economics.
import { decodeStrike, VOTE_CLASS, ADDR as BRADBURY, STRIKE_TYPE } from '../consensus/core.mjs';

export const CHAIN_ID = 4221;
export const DEFAULT_RPC = 'https://rpc.testnet-chain.genlayer.com';
// Bradbury's first staking event is at block 695,044 (research/full-history); Clarke's staking contract is younger
// (research/chain-census row 16), so a scan from here covers both deployments' whole staking history.
export const SCAN_FLOOR = 695000;

export const DEPLOYMENTS = {
  clarke: { key: 'clarke', name: 'Clarke', staking: '0x711d111510af2bb35c3929b709677a1e9f8ffce2', main: '0xa44222e0bedab12329557499ae6e555b1c9d02ee', slashing: null },
  bradbury: { key: 'bradbury', name: 'Bradbury', staking: BRADBURY.staking, main: BRADBURY.main, slashing: BRADBURY.slashing },
};
export const DEP_LIST = Object.values(DEPLOYMENTS);

// Documented selection-weight parameters (staking docs). Not readable through a view function in the SDK ABI;
// the page also reports any SetValidatorWeightParams event it finds, raw, without reinterpreting its scale.
export const WEIGHT = { alpha: 0.6, beta: 0.5 };
export const ACTIVATION_DELAY_EPOCHS = 2;

// topic0 -> [code, field types in declaration order]. Signatures from genlayer-js 2.2.0 STAKING_ABI.
export const STAKING_EVENTS = {
  '0x83a4d1d5fed63cb49275488e05bc88ce0504f7542a75a6568e8922cbbe777505': ['Prime', ['address', 'uint', 'uint', 'uint', 'uint', 'uint']], // ValidatorPrime(validator, epoch, validatorRewards, delegatorRewards, feeRewards, feePenalties)
  '0xa627246e5775111863fbcde9461dd14307b2830d3cbe4c384728da5bb175fbe0': ['Slash', ['address', 'uint', 'uint', 'uint']], // ValidatorSlash(validator, validatorSlashing, delegatorSlashing, epoch)
  '0x46cda53c301fdcf68b170f57e98b59fbc32ad0d522bdd36278d635e4750ac520': ['Ban', ['address', 'bytes32', 'uint', 'uint']], // ValidatorBannedIdleness(validator, txId, bannedAt, bannedUntil)
  '0x98f021e0ecab7c38e92fb55a25d5d8d422d82e26b170cee83568d7d6221353af': ['Epoch', ['uint']], // EpochAdvance(epoch)
  '0x6d2ee17c3e63e44ca319d04a2bf487a02380d088524c4fee3917527e99c67c69': ['DJoin', ['address', 'address', 'uint']], // DelegatorJoin(validator, delegator, amount)
  '0xe7175052c71d96e638f6404303b2266a8f2604be0c8788061cb02d8d943ad3ed': ['DExit', ['address', 'address', 'uint']], // DelegatorExit(validator, delegator, amount)
  '0x2b7297b31452d0a13e57c605870ec3c9b4ac6ef33e5cbae7a0f00bc2a3e96782': ['VJoin', ['address', 'address', 'uint']], // ValidatorJoin(operator, validator, amount)
  '0x1ed371ca1748e85e2d9554206ef61b0e69b21d41f30b4d4987d7b006fb4801cc': ['VDeposit', ['address', 'uint']], // ValidatorDeposit(validator, amount)
  '0xe815bd2d7799009532f4f9795d54d49b1d5616664b7416a3ecc10afb0071056e': ['VExit', ['address', 'uint']], // ValidatorExit(validator, amount)
  '0x50721f4a66d681f3d4cc90420668ef54fb88787373b953616e3cdf26b901a43d': ['WeightParams', ['uint', 'uint']], // SetValidatorWeightParams(alpha, beta)
};
export const STAKING_TOPICS = Object.keys(STAKING_EVENTS);
export const STRIKE_TOPIC = '0x8bff456eb52695ca4babf087dfbced7da0eb81279f28380481066de4f2ebd4e1'; // SlashedFromIdleness(address,bytes32,uint256,uint256,uint8)
export const REVEAL_TOPIC = '0x14d4bda97d7d28622aa0ad6e4d069bb9215b9e2346ecbdf2313b04121da0b68a'; // VoteRevealed(txId, validator, voteType, isLastVote, result)
export { STRIKE_TYPE };

// ------------------------------------------------------------------------------------------------
// Words and numbers
// ------------------------------------------------------------------------------------------------
const words = (data) => { const n = Math.floor(((data || '0x').length - 2) / 64); const out = []; for (let i = 0; i < n; i++) out.push(data.slice(2 + 64 * i, 66 + 64 * i)); return out; };
const isAddrWord = (w) => /^0{24}/.test(w) && !/^0{40}/.test(w);
const wAddr = (w) => '0x' + w.slice(24).toLowerCase();
const WEI = 10n ** 18n;
/** wei (bigint) -> GEN as a float, exact to 1e-9 GEN for any realistic amount. */
export const toGen = (wei) => { const b = BigInt(wei ?? 0); return Number(b / 10n ** 9n) / 1e9; };
export const fromGen = (gen) => BigInt(Math.round(Number(gen) * 1e9)) * 10n ** 9n;
const small = (big) => (big <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(big) : Number.NaN);

/**
 * Decode a staking event without assuming which fields are indexed. The SDK marks none as indexed and that is
 * tried first; if the log has extra topics, every placement of that many fields into topics is tried (Solidity
 * keeps declaration order in both topics and data) and accepted only when exactly one placement passes the type
 * checks (address = 12 zero bytes then a non-zero value). Anything else is reported as undecoded, never guessed.
 */
export function decodeFields(log, types) {
  const idx = (log.topics || []).slice(1).map((t) => t.slice(2));
  const dat = words(log.data);
  if (idx.length + dat.length !== types.length) return null;
  const hits = [];
  for (let mask = 0; mask < 1 << types.length; mask++) {
    let bits = 0; for (let k = 0; k < types.length; k++) if (mask & (1 << k)) bits++;
    if (bits !== idx.length) continue;
    let ti = 0; let di = 0; const f = [];
    for (let k = 0; k < types.length; k++) f.push(mask & (1 << k) ? idx[ti++] : dat[di++]);
    // With nothing indexed there is a single placement: only require the 12 zero high bytes of an address.
    const addrOk = idx.length === 0 ? (w) => /^0{24}/.test(w) : isAddrWord;
    if (!types.every((t, k) => (t === 'address' ? addrOk(f[k]) : true))) continue;
    const vals = f.map((w, k) => (types[k] === 'address' ? wAddr(w) : types[k] === 'bytes32' ? '0x' + w : BigInt('0x' + w)));
    const key = vals.map(String).join('|');
    if (!hits.some((h) => h.key === key)) hits.push({ key, vals });
  }
  return hits.length === 1 ? hits[0].vals : null;
}

/**
 * One raw staking-contract log -> { dep, b, i, e, v (validator), ... } or null when it is not one of ours.
 * Amounts stay in wei (bigint). An event we expect but cannot decode becomes { e: 'Undecoded', why }.
 */
export function decodeStakingLog(log) {
  const address = (log.address || '').toLowerCase();
  const dep = DEP_LIST.find((d) => d.staking === address);
  const spec = dep && STAKING_EVENTS[log.topics?.[0]];
  if (!spec) return null;
  const [e, types] = spec;
  const base = { dep: dep.key, b: parseInt(log.blockNumber, 16), i: parseInt(log.logIndex ?? '0x0', 16), e };
  const f = decodeFields(log, types);
  if (!f) return { ...base, e: 'Undecoded', why: `${e}: layout not recognised (${(log.topics || []).length - 1} topics, ${words(log.data).length} data words)` };
  switch (e) {
    case 'Prime': return { ...base, v: f[0], epoch: small(f[1]), vR: f[2], dR: f[3], feeR: f[4], feeP: f[5] };
    case 'Slash': return { ...base, v: f[0], vS: f[1], dS: f[2], epoch: small(f[3]) };
    case 'Ban': return { ...base, v: f[0], tx: f[1], from: small(f[2]), until: small(f[3]) };
    case 'Epoch': return { ...base, epoch: small(f[0]) };
    case 'DJoin': case 'DExit': return { ...base, v: f[0], who: f[1], amount: f[2] };
    case 'VJoin': return { ...base, v: f[1], who: f[0], amount: f[2] };
    case 'VDeposit': case 'VExit': return { ...base, v: f[0], amount: f[1] };
    case 'WeightParams': return { ...base, alphaRaw: f[0], betaRaw: f[1] };
    default: return null;
  }
}

/** SlashedFromIdleness from any contract (the chain has several); attributed to a deployment later by validator. */
export function decodeStrikeLog(log) {
  if (log.topics?.[0] !== STRIKE_TOPIC) return null;
  const s = decodeStrike(log);
  const base = { b: parseInt(log.blockNumber, 16), i: parseInt(log.logIndex ?? '0x0', 16), src: (log.address || '').toLowerCase() };
  if (!s) return { ...base, e: 'Undecoded', why: 'strike: layout not recognised' };
  return { ...base, e: 'Strike', v: s.validator, tx: s.txId, epochField: s.epoch, type: s.type };
}

/** VoteRevealed(txId indexed, validator indexed, voteType, isLastVote, result), same layout the consensus page decodes. */
export function decodeRevealLog(log) {
  const address = (log.address || '').toLowerCase();
  const dep = DEP_LIST.find((d) => d.main === address);
  if (!dep || log.topics?.[0] !== REVEAL_TOPIC || !log.topics[2]) return null;
  const w = words(log.data); if (!w.length) return null;
  return { dep: dep.key, b: parseInt(log.blockNumber, 16), i: parseInt(log.logIndex ?? '0x0', 16), e: 'Reveal', v: '0x' + log.topics[2].slice(26).toLowerCase(), vote: small(BigInt('0x' + w[0])) };
}

export const byChain = (x, y) => x.b - y.b || (x.i ?? 0) - (y.i ?? 0);

// ------------------------------------------------------------------------------------------------
// Epochs
// ------------------------------------------------------------------------------------------------
/** Sorted [{ epoch, b }] from EpochAdvance events; epochAt(block) = the latest advance at or before it, else 0. */
export function epochIndex(stakingEvents) {
  const adv = stakingEvents.filter((x) => x.e === 'Epoch').sort(byChain).map((x) => ({ epoch: x.epoch, b: x.b }));
  const epochAt = (b) => { let e = 0; for (const a of adv) { if (a.b <= b) e = a.epoch; else break; } return e; };
  const startOf = (epoch) => adv.find((a) => a.epoch === epoch)?.b ?? null;
  return { adv, epochAt, startOf };
}

// ------------------------------------------------------------------------------------------------
// Selection weight
// ------------------------------------------------------------------------------------------------
export const weightOf = (selfGen, delegatedGen, p = WEIGHT) => Math.pow(Math.max(0, p.alpha * selfGen + (1 - p.alpha) * delegatedGen), p.beta);

// ------------------------------------------------------------------------------------------------
// Stake walk-back: the stake each validator had just before each of its primes, rebuilt from the current
// validatorView stake by undoing that validator's later events block by block (newest first).
// ------------------------------------------------------------------------------------------------
export function walkBack(v, events) {
  let V = BigInt(v.vStake); let D = BigInt(v.dStake);
  const mine = events.filter((x) => x.v === v.addr && x.e !== 'Ban').sort(byChain).reverse();
  const primes = []; let exitsUndone = 0; let negative = false;
  for (let k = 0; k < mine.length;) {
    const b = mine[k].b; const block = []; while (k < mine.length && mine[k].b === b) block.push(mine[k++]);
    for (const x of block) {
      if (x.e === 'Prime') { V -= x.vR; D -= x.dR; }
      else if (x.e === 'Slash') { V += x.vS; D += x.dS; }
      else if (x.e === 'DJoin') D -= x.amount;
      else if (x.e === 'DExit') { D += x.amount; exitsUndone++; }
      else if (x.e === 'VJoin' || x.e === 'VDeposit') V -= x.amount;
      else if (x.e === 'VExit') { V += x.amount; exitsUndone++; }
    }
    if (V < 0n || D < 0n) negative = true;
    for (const x of block) if (x.e === 'Prime') primes.push({ ...x, baseV: V, baseD: D, exitsAfter: exitsUndone });
  }
  return { primes: primes.reverse(), negative };
}

// ------------------------------------------------------------------------------------------------
// The table
// ------------------------------------------------------------------------------------------------
const ratio = (n, d) => (d > 0 ? n / d : null);
const median = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

/**
 * validators: [{ addr, vStake, dStake (wei bigint), delegators, moniker, website, owner, selectable, bannedNow, bannedUntil,
 *                permanentlyBanned, quarantined, eBanned }]
 * ctx: { dep, epoch (current, from the view), minSelf (wei), stakingEvents (decoded, this deployment), strikes (decoded, any
 *        contract), reveals (decoded, this deployment), windowEpochs, revealFrom (first block the reveal scan covers) }
 */
export function buildTable(validators, ctx) {
  const { epoch: curEpoch = 0, windowEpochs = 5, minSelf = 0n } = ctx;
  const evs = (ctx.stakingEvents || []).filter((x) => x.e !== 'Undecoded');
  const E = epochIndex(evs);
  const current = Math.max(curEpoch ?? 0, E.adv.length ? E.adv[E.adv.length - 1].epoch : 0);
  const firstWinEpoch = Math.max(0, current - windowEpochs + 1);
  const firstBlock = evs.length ? Math.min(...evs.map((x) => x.b)) : 0;
  const winStart = Math.max(E.startOf(firstWinEpoch) ?? firstBlock, firstBlock);
  const set = new Set(validators.map((v) => v.addr));
  const strikes = (ctx.strikes || []).filter((s) => s.e === 'Strike' && set.has(s.v)).map((s) => ({ ...s, epoch: E.epochAt(s.b) }));
  const revealFrom = Math.max(winStart, ctx.revealFrom ?? 0);
  const reveals = (ctx.reveals || []).filter((r) => r.b >= revealFrom && set.has(r.v));
  const weightParams = evs.filter((x) => x.e === 'WeightParams').map((x) => ({ b: x.b, alphaRaw: String(x.alphaRaw), betaRaw: String(x.betaRaw) }));

  const totalStake = validators.reduce((a, v) => a + toGen(v.vStake) + toGen(v.dStake), 0);
  const ownerStake = new Map();
  for (const v of validators) { const o = v.owner || v.addr; ownerStake.set(o, (ownerStake.get(o) || 0) + toGen(v.vStake) + toGen(v.dStake)); }
  const ownerCount = new Map(); for (const v of validators) { const o = v.owner || v.addr; ownerCount.set(o, (ownerCount.get(o) || 0) + 1); }
  const selWeight = (v) => (v.selectable ? weightOf(toGen(v.vStake), toGen(v.dStake)) : 0);
  const totalWeight = validators.reduce((a, v) => a + selWeight(v), 0);

  let netVotes = 0; let netTimeouts = 0;
  const rows = validators.map((v) => {
    const self = toGen(v.vStake); const del = toGen(v.dStake); const stake = self + del;
    const mineEv = evs.filter((x) => x.v === v.addr);
    const bans = mineEv.filter((x) => x.e === 'Ban').map((x) => ({ b: x.b, from: x.from, until: x.until, tx: x.tx }));
    const slashes = mineEv.filter((x) => x.e === 'Slash').map((x) => ({ b: x.b, epoch: x.epoch, self: toGen(x.vS), delegated: toGen(x.dS) }));
    const myStrikes = strikes.filter((s) => s.v === v.addr);
    const strikesByEpoch = {}; for (const s of myStrikes) (strikesByEpoch[s.epoch] ||= []).push(s.type);
    const strikesWindow = myStrikes.filter((s) => s.b >= winStart).length;
    const myReveals = reveals.filter((r) => r.v === v.addr);
    const votes = myReveals.length; const timeouts = myReveals.filter((r) => VOTE_CLASS[r.vote] === 'timeout').length;
    netVotes += votes; netTimeouts += timeouts;

    const wb = walkBack(v, evs);
    const winPrimes = wb.primes.filter((p) => p.b >= winStart);
    const perEpoch = {}; for (const p of winPrimes) { const k = p.epoch; const r = (perEpoch[k] ||= { epoch: k, validator: 0, delegator: 0, fee: 0 }); r.validator += toGen(p.vR); r.delegator += toGen(p.dR); r.fee += toGen(p.feeR); }
    const rewardsByEpoch = Object.values(perEpoch).sort((a, b) => a.epoch - b.epoch);
    const sumR = winPrimes.reduce((a, p) => a + toGen(p.vR) + toGen(p.dR), 0);
    const sumBase = winPrimes.reduce((a, p) => a + toGen(p.baseV) + toGen(p.baseD), 0);
    const dPrimes = winPrimes.filter((p) => p.baseD > 0n);
    const sumDR = dPrimes.reduce((a, p) => a + toGen(p.dR), 0); const sumDBase = dPrimes.reduce((a, p) => a + toGen(p.baseD), 0);
    const reconOk = !wb.negative;
    const poolRate = reconOk && winPrimes.length ? ratio(sumR, sumBase) : null; // reward per GEN of pool stake, per prime
    const delegatorRate = reconOk && dPrimes.length ? ratio(sumDR, sumDBase) : null;
    const allDR = winPrimes.reduce((a, p) => a + toGen(p.dR), 0);
    const delegatorRewardShare = sumR > 0 && winPrimes.some((p) => p.baseD > 0n) ? allDR / sumR : null;
    const delegatedStakeShare = sumBase > 0 && winPrimes.some((p) => p.baseD > 0n) ? winPrimes.reduce((a, p) => a + toGen(p.baseD), 0) / sumBase : null;
    const w = selWeight(v); const o = v.owner || v.addr;

    let status = 'Not selectable';
    if (v.bannedNow) status = 'Banned'; else if (v.quarantined) status = 'Quarantined'; else if (v.selectable) status = 'Selectable'; else if (BigInt(v.vStake) < BigInt(minSelf)) status = 'Below minimum self-stake'; else status = 'Not selectable yet';

    const row = {
      addr: v.addr, moniker: v.moniker || '', website: v.website || '', owner: v.owner || null, status,
      self, delegated: del, stake, delegators: v.delegators ?? null,
      weight: w, weightShare: totalWeight > 0 ? w / totalWeight : 0,
      stakeShare: totalStake > 0 ? stake / totalStake : 0,
      ownerShare: totalStake > 0 ? ownerStake.get(o) / totalStake : 0, ownerValidators: ownerCount.get(o),
      strikesWindow, strikesAll: myStrikes.length, strikesByEpoch, bans, bansAll: bans.length, slashes,
      votes, timeouts, timeoutRate: ratio(timeouts, votes),
      rewardsByEpoch, primesInWindow: winPrimes.length, rewardWindow: sumR,
      poolRate, delegatorRate, delegatorRewardShare, delegatedStakeShare,
      recon: { ok: reconOk, exitsUndone: wb.primes.reduce((a, p) => Math.max(a, p.exitsAfter), 0) },
      bannedUntil: v.bannedUntil ?? null, permanentlyBanned: !!v.permanentlyBanned,
    };
    return row;
  });
  const network = {
    deployment: ctx.dep, epoch: current, windowEpochs, firstWindowEpoch: firstWinEpoch, windowStartBlock: winStart, revealFrom,
    validators: rows.length, selectable: rows.filter((r) => r.status === 'Selectable').length,
    totalStake, totalSelf: rows.reduce((a, r) => a + r.self, 0), totalDelegated: rows.reduce((a, r) => a + r.delegated, 0),
    totalWeight, topOwner: topOwner(rows), timeoutRate: ratio(netTimeouts, netVotes), votes: netVotes,
    medianPoolRate: median(rows.map((r) => r.poolRate).filter((x) => x != null)),
    weightMajority: countToShare(rows.map((r) => r.weightShare), 0.5), weightThird: countToShare(rows.map((r) => r.weightShare), 1 / 3),
    weightParamsEvents: weightParams, strikesInScan: strikes.length,
  };
  for (const r of rows) r.notes = riskNotes(r, network);
  return { rows, network };
}

function topOwner(rows) {
  const m = new Map(); for (const r of rows) { const o = r.owner || r.addr; const x = m.get(o) || { owner: o, stake: 0, validators: 0 }; x.stake += r.stake; x.validators++; m.set(o, x); }
  let best = null; for (const x of m.values()) if (!best || x.stake > best.stake) best = x;
  const total = rows.reduce((a, r) => a + r.stake, 0);
  return best ? { ...best, share: total > 0 ? best.stake / total : 0, distinctOwners: m.size } : null;
}
/** Smallest number of validators whose shares together exceed `target`. */
export function countToShare(shares, target) {
  const s = shares.filter((x) => x > 0).sort((a, b) => b - a); let acc = 0;
  for (let k = 0; k < s.length; k++) { acc += s[k]; if (acc > target) return k + 1; }
  return null;
}

// ------------------------------------------------------------------------------------------------
// Risk notes: on-chain facts only, neutral wording, no judgement of the operator.
// ------------------------------------------------------------------------------------------------
const g0 = (n) => Math.round(n).toLocaleString('en-US');
export function riskNotes(r, net) {
  const out = [];
  if (r.status === 'Banned') out.push({ k: 'ban', t: r.permanentlyBanned ? 'Banned now (permanent flag set)' : `Banned now, until epoch ${r.bannedUntil}` });
  if (r.status === 'Quarantined') out.push({ k: 'status', t: 'On the quarantine list now' });
  if (r.status === 'Below minimum self-stake') out.push({ k: 'status', t: 'Self-stake below the validator minimum' });
  if (r.status === 'Not selectable yet') out.push({ k: 'status', t: 'Not in the selectable set now' });
  for (const b of r.bans) out.push({ k: 'ban', t: `Banned in epoch ${b.from} (until epoch ${b.until}), block ${g0(b.b)}` });
  for (const [ep, types] of Object.entries(r.strikesByEpoch)) out.push({ k: 'strike', t: `${types.length} idleness strike${types.length > 1 ? 's' : ''} in epoch ${ep}` });
  for (const s of r.slashes) out.push({ k: 'slash', t: `Slashed ${g0(s.self)} GEN self-stake${s.delegated > 0 ? ` and ${g0(s.delegated)} GEN delegated` : ''} (event epoch ${s.epoch})` });
  if (r.timeouts > 0) out.push({ k: 'timeout', t: `${r.timeouts} of ${r.votes} revealed votes were timeouts (network ${net.timeoutRate == null ? '–' : (net.timeoutRate * 100).toFixed(1) + '%'})` });
  if (r.ownerValidators > 1) out.push({ k: 'owner', t: `Same owner address as ${r.ownerValidators - 1} other validator${r.ownerValidators > 2 ? 's' : ''} (${(r.ownerShare * 100).toFixed(1)}% of stake together)` });
  if (!r.moniker) out.push({ k: 'identity', t: 'No on-chain moniker set' });
  if (r.status === 'Selectable' && net.epoch >= ACTIVATION_DELAY_EPOCHS && r.primesInWindow === 0) out.push({ k: 'reward', t: `No reward primed in epochs ${net.firstWindowEpoch}–${net.epoch}` });
  return out;
}

// ------------------------------------------------------------------------------------------------
// "What changes if I delegate X GEN here"
// ------------------------------------------------------------------------------------------------
export function whatIf(rows, addr, amountGen, opts = {}) {
  const x = Math.max(0, Number(amountGen) || 0);
  const r = rows.find((y) => y.addr === addr.toLowerCase());
  if (!r) return null;
  const sel = r.status === 'Selectable';
  const othersW = rows.reduce((a, y) => a + (y.addr === r.addr ? 0 : y.weight), 0);
  const newW = sel ? weightOf(r.self, r.delegated + x) : 0;
  const totalStake = rows.reduce((a, y) => a + y.stake, 0);
  const ownerStakeBefore = r.ownerShare * totalStake;
  const after = {
    delegated: r.delegated + x, weight: newW, weightShare: othersW + newW > 0 ? newW / (othersW + newW) : 0,
    stakeShare: totalStake + x > 0 ? (r.stake + x) / (totalStake + x) : 0, ownerShare: totalStake + x > 0 ? (ownerStakeBefore + x) / (totalStake + x) : 0,
  };
  const before = { delegated: r.delegated, weight: r.weight, weightShare: r.weightShare, stakeShare: r.stakeShare, ownerShare: r.ownerShare };
  const notes = [];
  if (opts.minDelegation != null && x > 0 && x < opts.minDelegation) notes.push(`Below the delegator minimum of ${g0(opts.minDelegation)} GEN: the contract would reject it.`);
  if (!sel) notes.push(`This validator is not in the selectable set now (${r.status.toLowerCase()}), so its selection weight is 0 until that changes.`);
  notes.push(`Per the staking docs a deposit becomes active ${ACTIVATION_DELAY_EPOCHS} epochs after it is made; until then nothing above changes.`);
  notes.push(`Delegated GEN counts at ${1 - WEIGHT.alpha} against ${WEIGHT.alpha} for self-stake, and weight grows with the square root, so adding stake raises weight less than proportionally.`);
  return { addr: r.addr, amount: x, before, after, weightMultiplier: r.weight > 0 ? newW / r.weight : null, notes };
}

// ------------------------------------------------------------------------------------------------
// RPC: JSON-RPC batches on top of a paced single-call client (src/consensus/core.mjs createRpc).
// ------------------------------------------------------------------------------------------------
/**
 * Send many eth_call-style requests as JSON-RPC batches of `size`, one batch at a time with a pause between them.
 * A rate-limited or failed batch is retried with growing waits; a node that does not answer batches (non-array reply)
 * makes the batcher fall back to `single(method, params)` for that batch and stop batching afterwards.
 * Returns [{ result } | { error }] in request order.
 */
export function createBatcher({ url = DEFAULT_RPC, fetchImpl, sleep, single, size = 10, pace = 300, backoff = 2500, maxAttempts = 5 } = {}) {
  const doFetch = fetchImpl || ((...a) => globalThis.fetch(...a));
  const wait = sleep || ((ms) => new Promise((r) => setTimeout(r, ms)));
  const stats = { batches: 0, items: 0, retries: 0, fallback: false, failed: 0 };
  let id = 0; let first = true;
  async function postBatch(reqs) {
    for (let attempt = 1; ; attempt++) {
      if (!first) await wait(pace); first = false;
      stats.batches++;
      let status = 0; let body = null; let netErr = null;
      try { const res = await doFetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(reqs) }); status = res.status; try { body = await res.json(); } catch { body = null; } } catch (e) { netErr = e; }
      if (!netErr && status >= 200 && status < 300 && Array.isArray(body)) return body;
      const limited = status === 429 || /rate.?limit|too many/i.test(JSON.stringify(body || ''));
      if (!netErr && status >= 200 && status < 300 && body && !Array.isArray(body) && !limited) return null; // batches not supported
      if (attempt >= maxAttempts) throw new Error(netErr ? `batch: ${netErr.message || netErr}` : `batch: http ${status}`);
      stats.retries++; await wait(backoff * attempt);
    }
  }
  async function run(calls) {
    const out = new Array(calls.length);
    for (let s = 0; s < calls.length; s += size) {
      const part = calls.slice(s, s + size);
      const reqs = part.map((c) => ({ jsonrpc: '2.0', id: ++id, method: c.method, params: c.params }));
      let body = null;
      if (!stats.fallback) { try { body = await postBatch(reqs); } catch (e) { body = undefined; } if (body === null) stats.fallback = true; }
      if (Array.isArray(body)) {
        const byId = new Map(body.map((x) => [x.id, x]));
        reqs.forEach((q, k) => { const x = byId.get(q.id); out[s + k] = x && 'result' in x && !x.error ? { result: x.result } : { error: x?.error?.message || 'no answer in batch' }; });
        const missing = reqs.map((q, k) => k).filter((k) => out[s + k].error);
        // Per-item rate-limit errors inside a batch: retry those one by one.
        for (const k of missing) { if (!single) break; try { out[s + k] = { result: await single(part[k].method, part[k].params) }; } catch (e) { out[s + k] = { error: String(e.message || e) }; } }
      } else {
        for (let k = 0; k < part.length; k++) {
          if (!single) { out[s + k] = { error: 'batch failed' }; continue; }
          try { out[s + k] = { result: await single(part[k].method, part[k].params) }; } catch (e) { out[s + k] = { error: String(e.message || e) }; }
        }
      }
      stats.items += part.length; stats.failed += out.slice(s, s + part.length).filter((x) => x.error).length;
    }
    return out;
  }
  return { run, stats };
}

/**
 * Scan [from, to] oldest first with bounded eth_getLogs ranges and an arbitrary filter ({ address?, topics }).
 * Same shrink/grow rule as scanLogs in src/consensus/core.mjs. onChunk({ from, to, logs }) may return false to stop.
 */
export async function scanRange(rpc, { from, to, filter, onChunk, size = 4000, min = 250, max = 20000 }) {
  let lo = from; let fails = 0;
  while (lo <= to) {
    const b = Math.min(to, lo + size - 1);
    let logs;
    try { logs = await rpc.call('eth_getLogs', [{ ...filter, fromBlock: '0x' + lo.toString(16), toBlock: '0x' + b.toString(16) }]); fails = 0; } catch (e) {
      if (size > min) { size = Math.max(min, Math.floor(size / 2)); continue; }
      if (++fails >= 3) throw e;
      continue;
    }
    if (!Array.isArray(logs)) throw new Error('eth_getLogs: unexpected answer');
    const keep = await onChunk({ from: lo, to: b, logs });
    lo = b + 1;
    if (keep === false) return { stoppedAt: b };
    if (logs.length > 6000) size = Math.max(min, Math.floor(size / 2)); else if (logs.length < 1500) size = Math.min(max, size * 2);
  }
  return { stoppedAt: to };
}

// ------------------------------------------------------------------------------------------------
// Cache: decoded events with bigints as strings.
// ------------------------------------------------------------------------------------------------
export const CACHE_VERSION = 1;
const BIG = ['vR', 'dR', 'feeR', 'feeP', 'vS', 'dS', 'amount', 'alphaRaw', 'betaRaw'];
export function packEvents(list) { return list.map((x) => { const y = { ...x }; for (const k of BIG) if (typeof y[k] === 'bigint') y[k] = 'n' + y[k].toString(); return y; }); }
export function unpackEvents(list) { return (Array.isArray(list) ? list : []).map((x) => { const y = { ...x }; for (const k of BIG) if (typeof y[k] === 'string' && y[k][0] === 'n') y[k] = BigInt(y[k].slice(1)); return y; }); }
export function mergeById(base, extra, key = (x) => `${x.b}:${x.i}:${x.e}:${x.src || x.dep || ''}:${x.v || ''}`) {
  const seen = new Set(base.map(key));
  for (const x of extra) { const k = key(x); if (!seen.has(k)) { seen.add(k); base.push(x); } }
  return base.sort(byChain);
}
