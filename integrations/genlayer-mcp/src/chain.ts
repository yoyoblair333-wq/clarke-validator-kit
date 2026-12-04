// Chain 4221 (Bradbury and Clarke) readers. Decoding is the vendored dashboard code; this file only issues the
// requests (bounded log ranges, batched views) and shapes the answers.
import { encodeFunctionData, decodeFunctionResult, type Abi } from 'viem';
import { abi as SDK_ABI, decodeInputData } from 'genlayer-js';
import { voteTypeNumberToName, transactionsStatusNumberToName, transactionResultNumberToName } from 'genlayer-js/types';
import { VOTE_CLASS, RESULT_NAME, STRIKE_TYPE } from './vendor/dash/consensus/core.mjs';
import { scanRange, toGen, STAKING_EVENTS, decodeStrikeLog, STRIKE_TOPIC, byChain } from './vendor/dash/chooser/core.mjs';
import { decodeMainLog, decodeProfileStakingLog, PROFILE_STAKING_TOPICS, ownFilters, contextFilter, CONTEXT_TOPICS, isAddress } from './vendor/dash/validator/core.mjs';
import { ABI as CABI, BIG_ROUNDS_KEY, encodeLight, encodeAddressManager, encodeGetAddress, decodeAddressResult, decodeLight, FINAL_STATUS, decodeCodeB64, schemaMethods, publicMethods, features, isMethodMissing } from './vendor/dash/contracts/core.mjs';
import type { ChainNetwork } from './networks.js';
import { TTL, type Rpc } from './transport.js';

export { VOTE_CLASS, RESULT_NAME, STRIKE_TYPE, toGen, isAddress };
export const WALLET_ABI = SDK_ABI.VALIDATOR_WALLET_ABI as Abi;
const ZERO = '0x0000000000000000000000000000000000000000';
export const MAX_SCAN_BLOCKS = 50_000;
const hex = (n: number | bigint) => '0x' + n.toString(16);
const lc = (s: unknown) => String(s || '').toLowerCase();
const num = (v: unknown): number | null => (v == null ? null : Number(v));

/** genlayer-js 2.2.0 STAKING_ABI (identical for Bradbury and Clarke; asserted in the tests). */
export const stakingAbi = (net: ChainNetwork): Abi => net.sdkChain.stakingContract!.abi as Abi;

// ------------------------------------------------------------------------------------------------
// Basics
// ------------------------------------------------------------------------------------------------
export async function headBlock(rpc: Rpc): Promise<number> { return parseInt(await rpc.call('eth_blockNumber', [], TTL.head), 16); }
export async function blockInfo(rpc: Rpc, n: number | 'latest'): Promise<{ number: number; timestamp: number } | null> {
  const b = await rpc.call('eth_getBlockByNumber', [n === 'latest' ? 'latest' : hex(n), false], n === 'latest' ? TTL.head : TTL.immutable);
  return b ? { number: parseInt(b.number, 16), timestamp: parseInt(b.timestamp, 16) } : null;
}

export interface ViewCall { to: string; abi: Abi; fn: string; args?: unknown[] }
/** Batched eth_calls -> [{ value } | { error }]. */
export async function views(rpc: Rpc, calls: ViewCall[], ttlMs = TTL.view): Promise<({ value: any } | { error: string })[]> {
  const reqs = calls.map((c) => ({ method: 'eth_call', params: [{ to: c.to, data: encodeFunctionData({ abi: c.abi, functionName: c.fn, args: c.args || [] } as any) }, 'latest'] }));
  const res = await rpc.many(reqs, ttlMs);
  return res.map((r, k) => {
    if ('error' in r) return { error: String(r.error) };
    try { return { value: decodeFunctionResult({ abi: calls[k].abi, functionName: calls[k].fn, data: r.result } as any) }; } catch (e: any) { return { error: String(e?.shortMessage || e?.message || e) }; }
  });
}
const val = <T>(r: { value: any } | { error: string }, f: (v: any) => T): T | null => ('value' in r ? f(r.value) : null);

/** Bounded log scan, oldest first. Throws if the range is larger than MAX_SCAN_BLOCKS. */
export async function getLogs(rpc: Rpc, filter: Record<string, unknown>, from: number, to: number, ttlMs = TTL.stable): Promise<any[]> {
  if (to - from + 1 > MAX_SCAN_BLOCKS) throw new Error(`log range of ${to - from + 1} blocks is above the ${MAX_SCAN_BLOCKS}-block limit`);
  const out: any[] = [];
  const cached = { call: (m: string, p: unknown[]) => rpc.call(m, p, ttlMs) };
  await scanRange(cached, { from, to, filter, size: 5000, max: 10000, onChunk: ({ logs }: { logs: any[] }) => { out.push(...logs); } });
  return out;
}

export function windowOf(head: number, blocks: number | undefined, def: number, max = MAX_SCAN_BLOCKS): { from: number; to: number; blocks: number } {
  const n = Math.max(1, Math.min(max, Math.floor(blocks ?? def)));
  return { from: Math.max(0, head - n + 1), to: head, blocks: Math.min(n, head + 1) };
}

// ------------------------------------------------------------------------------------------------
// Staking state
// ------------------------------------------------------------------------------------------------
export interface StakingState { epoch: number | null; joined: number | null; selectable: string[] | null; banned: { validator: string; untilEpoch: number; permanent: boolean }[] | null; quarantined: string[] | null; minValidatorStakeGen: number | null; minDelegatorStakeGen: number | null; errors: string[] }
export async function stakingState(rpc: Rpc, net: ChainNetwork): Promise<StakingState> {
  const S = stakingAbi(net); const st = net.staking;
  const names = ['epoch', 'validatorsJoinedCount', 'selectableValidators', 'getAllBannedValidators', 'getValidatorQuarantineList', 'validatorMinStake', 'delegatorMinStake'];
  const r = await views(rpc, names.map((fn) => ({ to: st, abi: S, fn, args: fn === 'getAllBannedValidators' ? [0n, 1000n] : [] })));
  const errors = names.flatMap((n, k) => ('error' in r[k] ? [`${n}: ${(r[k] as { error: string }).error}`] : []));
  return {
    epoch: val(r[0], Number), joined: val(r[1], Number),
    selectable: val(r[2], (v: string[]) => v.map(lc)),
    banned: val(r[3], (v: any[]) => v.map((b) => ({ validator: lc(b.validator), untilEpoch: Number(b.untilEpochBanned), permanent: !!b.permanentlyBanned }))),
    quarantined: val(r[4], (v: string[]) => v.map(lc)),
    minValidatorStakeGen: val(r[5], toGen), minDelegatorStakeGen: val(r[6], toGen), errors,
  };
}

export function statusOf(addr: string, s: StakingState, isValidator: boolean | null): string {
  const a = lc(addr);
  if (s.banned?.some((b) => b.validator === a)) return 'banned';
  if (s.quarantined?.includes(a)) return 'quarantined';
  if (s.selectable?.includes(a)) return 'selectable';
  if (isValidator === false) return 'not a validator on this deployment';
  return 'joined, not selectable';
}

const cleanIdentity = (v: any) => (v ? { moniker: String(v.moniker || '').slice(0, 80), website: String(v.website || '').slice(0, 200), description: String(v.description || '').slice(0, 600), twitter: String(v.twitter || '').slice(0, 120), telegram: String(v.telegram || '').slice(0, 120), github: String(v.github || '').slice(0, 120), logoUri: String(v.logoUri || '').slice(0, 300) } : null);

export interface ValidatorView { address: string; isValidator: boolean | null; selfStakeGen: number | null; delegatedStakeGen: number | null; pendingDepositGen: number | null; pendingWithdrawalGen: number | null; eBanned: number | null; ePrimed: number | null; hasUnclaimedRewards: boolean | null; delegators: number | null; identity: ReturnType<typeof cleanIdentity>; owner: string | null; operator: string | null; errors: string[] }
export async function validatorViews(rpc: Rpc, net: ChainNetwork, addrs: string[], withWallet = true): Promise<ValidatorView[]> {
  const S = stakingAbi(net); const per = withWallet ? 6 : 3;
  const calls: ViewCall[] = [];
  for (const a of addrs) {
    calls.push({ to: net.staking, abi: S, fn: 'validatorView', args: [a] }, { to: net.staking, abi: S, fn: 'validatorDelegatorCount', args: [a] }, { to: net.staking, abi: S, fn: 'isValidator', args: [a] });
    if (withWallet) calls.push({ to: a, abi: WALLET_ABI, fn: 'getIdentity' }, { to: a, abi: WALLET_ABI, fn: 'owner' }, { to: a, abi: WALLET_ABI, fn: 'operator' });
  }
  const r = await views(rpc, calls);
  return addrs.map((a, i) => {
    const x = r.slice(i * per, i * per + per); const v = 'value' in x[0] ? x[0].value : null;
    const errors = ['validatorView', 'validatorDelegatorCount', 'isValidator', 'getIdentity', 'owner', 'operator'].slice(0, per).filter((_, k) => 'error' in x[k]);
    return {
      address: lc(a), isValidator: val(x[2], Boolean),
      selfStakeGen: v ? toGen(v.vStake) : null, delegatedStakeGen: v ? toGen(v.dStake) : null, pendingDepositGen: v ? toGen(v.vDeposit) : null, pendingWithdrawalGen: v ? toGen(v.vWithdrawal) : null,
      eBanned: v ? Number(v.eBanned) : null, ePrimed: v ? Number(v.ePrimed) : null, hasUnclaimedRewards: v ? !!v.hasUnclaimedRewards : null,
      delegators: val(x[1], Number),
      identity: withWallet ? val(x[3], cleanIdentity) : null, owner: withWallet ? val(x[4], lc) : null, operator: withWallet ? val(x[5], lc) : null,
      errors,
    };
  });
}

export async function joinedValidators(rpc: Rpc, net: ChainNetwork, count: number): Promise<string[]> {
  const S = stakingAbi(net); const pages: ViewCall[] = [];
  for (let s = 0; s < count; s += 100) pages.push({ to: net.staking, abi: S, fn: 'getValidatorsJoined', args: [BigInt(s), 100n] });
  const r = await views(rpc, pages);
  return r.flatMap((x) => ('value' in x ? (x.value as string[]).map(lc) : []));
}

// ------------------------------------------------------------------------------------------------
// Events
// ------------------------------------------------------------------------------------------------
export const voteName = (vt: number) => voteTypeNumberToName[String(vt) as keyof typeof voteTypeNumberToName] || `vote type ${vt}`;
export const voteClass = (vt: number): string => (VOTE_CLASS as Record<number, string>)[vt] || 'other';
export const resultName = (r: number | null | undefined) => (r == null ? null : (transactionResultNumberToName as Record<string, string>)[String(r)] || `result ${r}`);

/** All staking events (plus idleness strikes on Bradbury's slashing contract) in [from, to], decoded, oldest first. */
export async function stakingEvents(rpc: Rpc, net: ChainNetwork, from: number, to: number) {
  const raw = await getLogs(rpc, { address: net.staking, topics: [PROFILE_STAKING_TOPICS] }, from, to);
  const evs = raw.map(decodeProfileStakingLog).filter(Boolean) as any[];
  let strikes: any[] = [];
  if (net.slashing) strikes = (await getLogs(rpc, { address: net.slashing, topics: [[STRIKE_TOPIC]] }, from, to)).map(decodeStrikeLog).filter(Boolean) as any[];
  return { events: evs.sort(byChain), strikes: strikes.sort(byChain), rawCount: raw.length };
}

/** Plain JSON view of one decoded staking / strike event (amounts in GEN). */
export function stakingEventJson(x: any): Record<string, unknown> {
  const o: Record<string, unknown> = { block: x.b, logIndex: x.i, event: x.e };
  if (x.v) o.validator = x.v;
  switch (x.e) {
    case 'Prime': Object.assign(o, { epoch: x.epoch, validatorRewardsGen: toGen(x.vR), delegatorRewardsGen: toGen(x.dR), feeRewardsGen: toGen(x.feeR), feePenaltiesGen: toGen(x.feeP) }); break;
    case 'Slash': Object.assign(o, { epoch: x.epoch, selfSlashedGen: toGen(x.vS), delegatedSlashedGen: toGen(x.dS) }); break;
    case 'Ban': Object.assign(o, { txId: x.tx, bannedAtEpoch: x.from, bannedUntilEpoch: x.until }); break;
    case 'Epoch': Object.assign(o, { epoch: x.epoch }); break;
    case 'DJoin': case 'DExit': Object.assign(o, { delegator: x.who, amountGen: toGen(x.amount) }); break;
    case 'VJoin': Object.assign(o, { operator: x.who, amountGen: toGen(x.amount) }); break;
    case 'VDeposit': case 'VExit': case 'VClaim': Object.assign(o, { amountGen: toGen(x.amount) }); break;
    case 'Quarantined': Object.assign(o, { quarantinedAt: x.at }); break;
    case 'WeightParams': Object.assign(o, { alphaRaw: String(x.alphaRaw), betaRaw: String(x.betaRaw) }); break;
    case 'Strike': Object.assign(o, { txId: x.tx, epochField: x.epochField, strikeType: x.type, strikeTypeReading: (STRIKE_TYPE as Record<number, string>)[x.type] || null, contract: x.src }); break;
    case 'Undecoded': Object.assign(o, { why: x.why }); break;
    default: break;
  }
  return o;
}
export const STAKING_EVENT_NAMES: Record<string, string> = {
  Prime: 'ValidatorPrime', Slash: 'ValidatorSlash', Ban: 'ValidatorBannedIdleness', Epoch: 'EpochAdvance', DJoin: 'DelegatorJoin', DExit: 'DelegatorExit',
  VJoin: 'ValidatorJoin', VDeposit: 'ValidatorDeposit', VExit: 'ValidatorExit', WeightParams: 'SetValidatorWeightParams', Quarantined: 'ValidatorQuarantined',
  QuarantineRemoved: 'ValidatorQuarantineRemoved', BanRemoved: 'ValidatorBanRemoved', AllBansRemoved: 'AllValidatorBansRemoved', VClaim: 'ValidatorClaim',
  Strike: 'SlashedFromIdleness', Undecoded: 'undecoded',
};
export const KNOWN_STAKING_TOPICS = Object.keys(STAKING_EVENTS).length;

/** Consensus events naming `addr` in an indexed topic (the dashboard's two address filters). */
export async function ownConsensusEvents(rpc: Rpc, net: ChainNetwork, addr: string, from: number, to: number): Promise<any[]> {
  const out: any[] = [];
  for (const f of ownFilters(net, addr)) out.push(...(await getLogs(rpc, f, from, to)));
  const seen = new Set<string>();
  return out.map(decodeMainLog).filter((e: any) => e && !seen.has(`${e.b}:${e.i}`) && seen.add(`${e.b}:${e.i}`)).sort(byChain);
}

/** Every ConsensusMain event of the deployment in [from, to]. */
export async function consensusEvents(rpc: Rpc, net: ChainNetwork, from: number, to: number) {
  const raw = await getLogs(rpc, { address: net.main, topics: [CONTEXT_TOPICS] }, from, to);
  return raw.map(decodeMainLog).filter(Boolean).sort(byChain) as any[];
}

// ------------------------------------------------------------------------------------------------
// Transactions
// ------------------------------------------------------------------------------------------------
export async function bigRoundsAddress(rpc: Rpc, net: ChainNetwork): Promise<string> {
  const am = decodeAddressResult(CABI.data, 'addressManager', await rpc.call('eth_call', [{ to: net.data, data: encodeAddressManager() }, 'latest'], TTL.stable));
  return decodeAddressResult(CABI.am, 'getAddress', await rpc.call('eth_call', [{ to: am, data: encodeGetAddress(BIG_ROUNDS_KEY) }, 'latest'], TTL.stable));
}

export interface StoredTx { rec: any; raw: any }
export async function storedTx(rpc: Rpc, net: ChainNetwork, txId: string): Promise<StoredTx> {
  const to = await bigRoundsAddress(rpc, net);
  const data = await rpc.call('eth_call', [{ to, data: encodeLight(txId) }, 'latest'], TTL.head);
  const rec = decodeLight(data);
  const raw = decodeFunctionResult({ abi: CABI.rounds, functionName: 'getStoredTransactionDataLight', data } as any) as any;
  return { rec, raw };
}

/** Method name and arguments of a call, or the deploy constructor arguments, via genlayer-js decodeInputData. */
export function decodeCall(calldata: string, recipient: string): { kind: string; method: string | null; args: unknown[] | null; kwargs: Record<string, unknown> | null } {
  if (!calldata || calldata === '0x') return { kind: 'empty', method: null, args: null, kwargs: null };
  let d: any = null; const w = console.warn; const e = console.error;
  try { console.warn = () => {}; console.error = () => {}; d = decodeInputData(calldata as `0x${string}`, recipient as `0x${string}`); } catch { d = null; } finally { console.warn = w; console.error = e; }
  if (!d) return { kind: 'unknown', method: null, args: null, kwargs: null };
  const cd = d.type === 'deploy' ? d.constructorArgs ?? d.callData : d.callData;
  const get = (k: string) => (cd instanceof Map ? cd.get(k) : cd?.[k]);
  const kw: Record<string, unknown> = {};
  if (cd instanceof Map) for (const [k, v] of cd) if (k !== '' && k !== 'args') kw[k] = v;
  return { kind: d.type, method: d.type === 'call' ? (typeof get('') === 'string' ? get('') : null) : null, args: Array.isArray(get('args')) ? get('args') : null, kwargs: Object.keys(kw).length ? kw : null };
}

export interface Round { index: number; kind: 'proposal' | 'appeal' | 'round'; block: number; leader: string | null; committee: string[]; votes: Record<string, { voteType: number; vote: string; class: string }>; committed: string[]; replaced: { out: string; in: string }[]; result: number | null; resultName: string | null; appellant?: string | null }

/** Rebuild the rounds of one transaction from its decoded ConsensusMain events (same replay rules as the dashboard). */
export function rebuildRounds(events: any[]) {
  const rounds: Round[] = []; let leader: string | null = null; let cur: Round | null = null;
  const leaders: string[] = []; const timeline: { block: number; event: string; detail?: string }[] = [];
  let newB: number | null = null; let accB: number | null = null; let finB: number | null = null; let contract: string | null = null; let activator: string | null = null;
  let leaderTimeouts = 0; let undetermined = false; let cancelled = false;
  const implicit = (b: number): Round => { cur = { index: rounds.length, kind: 'round', block: b, leader, committee: [], votes: {}, committed: [], replaced: [], result: null, resultName: null }; rounds.push(cur); return cur; };
  for (const ev of [...events].sort(byChain)) {
    switch (ev.e) {
      case 'New': newB ??= ev.b; contract = ev.a && ev.a !== ZERO ? ev.a : contract; activator = ev.c || null; timeline.push({ block: ev.b, event: 'submitted' }); break;
      case 'Activated': leader = ev.a; leaders.push(ev.a); timeline.push({ block: ev.b, event: 'activated', detail: `leader ${ev.a}` }); break;
      case 'Proposed': case 'Appeal': {
        const appeal = ev.e === 'Appeal';
        cur = { index: rounds.length, kind: appeal ? 'appeal' : 'proposal', block: ev.b, leader: appeal ? null : leader, committee: (ev.d || []).slice(), votes: {}, committed: [], replaced: [], result: null, resultName: null };
        if (appeal) cur.appellant = ev.a || null;
        rounds.push(cur); timeline.push({ block: ev.b, event: appeal ? 'appeal started' : 'receipt proposed', detail: `${(ev.d || []).length} validators` }); break;
      }
      case 'ValRepl': if (cur) { cur.replaced.push({ out: ev.a, in: ev.c }); cur.committee = cur.committee.map((x) => (x === ev.a ? ev.c : x)); } timeline.push({ block: ev.b, event: 'validator replaced', detail: `${ev.a} -> ${ev.c}` }); break;
      case 'Committed': (cur || implicit(ev.b)).committed.push(ev.a); break;
      case 'Revealed': {
        const [vt, isLast, result] = ev.d; const r = cur || implicit(ev.b);
        r.votes[ev.a] = { voteType: vt, vote: voteName(vt), class: voteClass(vt) };
        if (isLast) { r.result = result; r.resultName = (RESULT_NAME as Record<number, string>)[result] || resultName(result); timeline.push({ block: ev.b, event: 'round closed', detail: r.resultName || String(result) }); }
        break;
      }
      case 'LeaderTimeout': leaderTimeouts++; timeline.push({ block: ev.b, event: 'leader timeout', detail: leader || undefined }); break;
      case 'LeaderRot': case 'LeaderRepl': case 'LeaderIdle': timeline.push({ block: ev.b, event: 'leader changed', detail: ev.e === 'LeaderRot' ? ev.a : ev.c }); break;
      case 'Accepted': accB ??= ev.b; timeline.push({ block: ev.b, event: 'accepted' }); break;
      case 'Finalized': finB ??= ev.b; timeline.push({ block: ev.b, event: 'finalized' }); break;
      case 'Undetermined': undetermined = true; timeline.push({ block: ev.b, event: 'undetermined' }); break;
      case 'Cancelled': cancelled = true; timeline.push({ block: ev.b, event: 'cancelled' }); break;
      default: break;
    }
  }
  return { rounds, leaders, timeline, newB, accB, finB, contract, activator, leaderTimeouts, undetermined, cancelled };
}

export { FINAL_STATUS, decodeCodeB64, schemaMethods, publicMethods, features, isMethodMissing, transactionsStatusNumberToName, num };
