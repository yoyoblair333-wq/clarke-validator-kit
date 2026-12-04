// Tool implementations. Each takes the context and validated arguments and returns a JSON-safe object.
// They only read: no private keys, no signing, no transaction submission.
import { createClient } from 'genlayer-js';
import { buildNetworks, NETWORK_KEYS, type ChainNetwork, type Network, type NetworkKey, type StudioNetwork } from './networks.js';
import { Limiter, TtlCache, makeRpc, pacedFetch, installSdkFetch, type FetchLike, type Rpc } from './transport.js';
import * as C from './chain.js';
import * as S from './studio.js';
import { explainTransaction, explainValidator, tally, short, duration } from './explain.js';
import { addrTopic, T as TOPIC } from './vendor/dash/validator/core.mjs';
import { encodeCodeB64 } from './vendor/dash/contracts/core.mjs';
import { createHash } from 'node:crypto';
import { getAddress } from 'viem';

export interface Ctx { nets: Record<NetworkKey, Network>; rpc: Record<NetworkKey, Rpc>; limiter: Limiter; cache: TtlCache; now: () => number }

export interface CtxOptions { fetch?: FetchLike; paceMs?: number; backoffMs?: number; sleep?: (ms: number) => Promise<void>; rpcUrls?: Partial<Record<NetworkKey, string>>; now?: () => number; installSdk?: boolean }
export function createContext(o: CtxOptions = {}): Ctx {
  const nets = buildNetworks(o.rpcUrls);
  const envPace = Number(process.env.GENLAYER_RPC_PACE_MS);
  const limiter = new Limiter(o.paceMs ?? (Number.isFinite(envPace) && envPace >= 0 ? envPace : 250), o.backoffMs ?? 2500, o.sleep);
  const base = o.fetch || ((globalThis as any).__genlayerMcpOriginalFetch as FetchLike) || globalThis.fetch.bind(globalThis);
  const paced = pacedFetch(limiter, base);
  const cache = new TtlCache(3000);
  const rpc = Object.fromEntries(NETWORK_KEYS.map((k) => [k, makeRpc({ url: nets[k].rpcUrl, fetch: paced, cache, sleep: o.sleep, backoffMs: o.backoffMs })])) as Record<NetworkKey, Rpc>;
  if (o.installSdk !== false) installSdkFetch([...new Set(NETWORK_KEYS.map((k) => nets[k].rpcUrl))], paced);
  return { nets, rpc, limiter, cache, now: o.now || (() => Date.now()) };
}

export class ToolError extends Error {}
const chainNet = (ctx: Ctx, k: NetworkKey): ChainNetwork => { const n = ctx.nets[k]; if (n.kind !== 'chain') throw new ToolError(`${n.name} has no staking contract or event logs; use bradbury or clarke for this tool`); return n; };
const lc = (s: string) => s.toLowerCase();
const isHash = (s: string) => /^0x[0-9a-fA-F]{64}$/.test(s);
const requireAddr = (a: string) => { if (!C.isAddress(a)) throw new ToolError(`not an address: ${a}`); return lc(a); };
const nowSec = (ctx: Ctx) => Math.floor(ctx.now() / 1000);
const sha256 = (s: string) => createHash('sha256').update(s).digest('hex');

// ------------------------------------------------------------------------------------------------
// network_status
// ------------------------------------------------------------------------------------------------
export async function networkStatus(ctx: Ctx, a: { network: NetworkKey }) {
  const net = ctx.nets[a.network]; const rpc = ctx.rpc[a.network];
  if (net.kind === 'studio') {
    const s = await S.studioStatus(rpc);
    const byProvider: Record<string, number> = {}; for (const v of s.validators) byProvider[v.provider || 'unknown'] = (byProvider[v.provider || 'unknown'] || 0) + 1;
    return {
      network: net.key, name: net.name, chainId: s.chainId, rpc: net.rpcUrl, blockNumber: s.head,
      validators: { count: s.count, listed: s.validators.length, byProvider }, feesEnabled: s.feesEnabled,
      notes: ['Studionet is a hosted GenLayer Studio. It has no staking contract and no epochs; validators are Studio-managed LLM nodes (sim_getAllValidators).'],
    };
  }
  const head = await C.headBlock(rpc); const blk = await C.blockInfo(rpc, head); const st = await C.stakingState(rpc, net);
  return {
    network: net.key, name: net.name, chainId: net.chainId, rpc: net.rpcUrl, headBlock: head, headTimestamp: blk?.timestamp ?? null,
    headAgeSeconds: blk ? Math.max(0, nowSec(ctx) - blk.timestamp) : null, epoch: st.epoch,
    validators: { joined: st.joined, selectable: st.selectable?.length ?? null, banned: st.banned?.length ?? null, quarantined: st.quarantined?.length ?? null },
    minimums: { validatorSelfStakeGen: st.minValidatorStakeGen, delegatorStakeGen: st.minDelegatorStakeGen },
    contracts: { consensusMain: net.main, consensusData: net.data, staking: net.staking, slashing: net.slashing },
    errors: st.errors,
  };
}

// ------------------------------------------------------------------------------------------------
// list_validators
// ------------------------------------------------------------------------------------------------
export async function listValidators(ctx: Ctx, a: { network: NetworkKey; limit?: number; offset?: number; include_identity?: boolean }) {
  const limit = Math.max(1, Math.min(100, a.limit ?? 20)); const offset = Math.max(0, a.offset ?? 0);
  const net = ctx.nets[a.network]; const rpc = ctx.rpc[a.network];
  if (net.kind === 'studio') {
    const vals = await S.studioValidators(rpc);
    return { network: net.key, total: vals.length, offset, validators: vals.slice(offset, offset + limit) };
  }
  const st = await C.stakingState(rpc, net);
  if (st.joined == null) throw new ToolError(`validatorsJoinedCount failed: ${st.errors.join('; ')}`);
  const addrs = await C.joinedValidators(rpc, net, st.joined);
  const viewsAll = await C.validatorViews(rpc, net, addrs, false);
  const sorted = viewsAll.map((v) => ({ v, total: (v.selfStakeGen ?? 0) + (v.delegatedStakeGen ?? 0) })).sort((x, y) => y.total - x.total || (x.v.address < y.v.address ? -1 : 1));
  const page = sorted.slice(offset, offset + limit);
  const ids = a.include_identity === false ? [] : await C.validatorViews(rpc, net, page.map((p) => p.v.address), true);
  return {
    network: net.key, epoch: st.epoch, total: addrs.length, offset, sortedBy: 'self + delegated stake, descending',
    validators: page.map((p, i) => ({
      rank: offset + i + 1, address: p.v.address, moniker: ids[i]?.identity?.moniker || null, status: C.statusOf(p.v.address, st, p.v.isValidator),
      selfStakeGen: p.v.selfStakeGen, delegatedStakeGen: p.v.delegatedStakeGen, delegators: p.v.delegators, owner: ids[i]?.owner ?? null,
    })),
    errors: st.errors,
  };
}

// ------------------------------------------------------------------------------------------------
// get_validator
// ------------------------------------------------------------------------------------------------
export async function getValidator(ctx: Ctx, a: { network: NetworkKey; address: string; blocks?: number; sample_address?: string; sample_size?: number }) {
  const addr = requireAddr(a.address); const net = ctx.nets[a.network]; const rpc = ctx.rpc[a.network];
  if (net.kind === 'studio') return getStudioValidator(ctx, net, rpc, addr, a);
  const head = await C.headBlock(rpc); const w = C.windowOf(head, a.blocks, 5000);
  const st = await C.stakingState(rpc, net);
  const [view] = await C.validatorViews(rpc, net, [addr], true);
  const own = await C.ownConsensusEvents(rpc, net, addr, w.from, w.to);
  const stk = await C.stakingEvents(rpc, net, w.from, w.to);
  const mine = stk.events.filter((x: any) => x.v === addr);
  const strikes = stk.strikes.filter((x: any) => x.e === 'Strike' && x.v === addr);
  const votes: Record<string, number> = {}; const classes: Record<string, number> = { agree: 0, disagree: 0, timeout: 0, other: 0 };
  let commits = 0; let leaderActivations = 0; let replacedOut = 0; let replacedIn = 0; const txs = new Set<string>(); const recent: any[] = [];
  for (const ev of own) {
    if (ev.tx) txs.add(ev.tx);
    if (ev.e === 'Revealed' && ev.a === addr) { const n = C.voteName(ev.d[0]); votes[n] = (votes[n] || 0) + 1; classes[C.voteClass(ev.d[0])]++; recent.push({ block: ev.b, txId: ev.tx, vote: n, class: C.voteClass(ev.d[0]), closedRound: !!ev.d[1], roundResult: ev.d[1] ? C.resultName(ev.d[2]) : null }); }
    else if (ev.e === 'Committed' && ev.a === addr) commits++;
    else if (ev.e === 'Activated' && ev.a === addr) leaderActivations++;
    else if (ev.e === 'ValRepl') { if (ev.a === addr) replacedOut++; if (ev.c === addr) replacedIn++; }
  }
  const votesTotal = Object.values(votes).reduce((s, n) => s + n, 0);
  const bannedNow = st.banned?.find((b) => b.validator === addr) || null;
  const status = C.statusOf(addr, st, view.isValidator);
  const bans = mine.filter((x: any) => x.e === 'Ban');
  const block0 = await C.blockInfo(rpc, w.from); const blockN = await C.blockInfo(rpc, w.to);
  const windowText = `the last ${w.blocks.toLocaleString('en-US')} blocks (${w.from}–${w.to}${block0 && blockN ? `, about ${duration(blockN.timestamp - block0.timestamp)}` : ''})`;
  return {
    network: net.key, address: addr, status, epoch: st.epoch, identity: view.identity, owner: view.owner, operator: view.operator,
    stake: { selfGen: view.selfStakeGen, delegatedGen: view.delegatedStakeGen, pendingDepositGen: view.pendingDepositGen, pendingWithdrawalGen: view.pendingWithdrawalGen, delegators: view.delegators, hasUnclaimedRewards: view.hasUnclaimedRewards, ePrimed: view.ePrimed, eBanned: view.eBanned },
    bannedNow: bannedNow ? { untilEpoch: bannedNow.untilEpoch, permanent: bannedNow.permanent } : null,
    window: { fromBlock: w.from, toBlock: w.to, blocks: w.blocks, fromTimestamp: block0?.timestamp ?? null, toTimestamp: blockN?.timestamp ?? null },
    activity: {
      transactionsTouched: txs.size, votesRevealed: votesTotal, votesByType: votes, votesByClass: classes, commits, leaderActivations, replacedOutOfCommittee: replacedOut, replacedIntoCommittee: replacedIn,
      timeoutRate: votesTotal ? classes.timeout / votesTotal : null, recentVotes: recent.slice(-10).reverse(),
    },
    strikes: strikes.map(C.stakingEventJson), bans: bans.map(C.stakingEventJson), stakingEvents: mine.filter((x: any) => x.e !== 'Ban').slice(-25).map(C.stakingEventJson),
    explain: explainValidator({ networkName: net.name, address: addr, moniker: view.identity?.moniker || null, status, selfStakeGen: view.selfStakeGen, delegatedStakeGen: view.delegatedStakeGen, window: windowText, votes, votesTotal, leaderActivations, replacedOut, strikes: strikes.length, bans: bans.length, bannedNow: !!bannedNow }),
    notes: [
      'Vote types are genlayer-js voteTypeNumberToName; classes follow the dashboard: FINISHED_WITH_RETURN/ERROR = agree, TIMEOUT = timeout, NONDET_DISAGREE = disagree.',
      strikes.length ? 'Strike type names are a reading from 24 Bradbury strikes (clarke-validator-kit research/idleness-bans), not documented by GenLayer.' : null,
      view.errors.length ? `Calls that failed: ${view.errors.join(', ')}.` : null,
    ].filter(Boolean),
  };
}

async function getStudioValidator(ctx: Ctx, net: StudioNetwork, rpc: Rpc, addr: string, a: { sample_address?: string; sample_size?: number }) {
  const vals = await S.studioValidators(rpc);
  const v = vals.find((x) => x.address === addr) || null;
  let sample: any = null;
  if (a.sample_address) {
    const n = Math.max(1, Math.min(100, a.sample_size ?? 25));
    const txs = (await S.studioTxsFor(rpc, requireAddr(a.sample_address))).slice(0, n);
    const votes: Record<string, number> = {}; let seated = 0; let led = 0;
    for (const t of txs) {
      for (const r of S.studioRounds(t)) { if (r.committee.includes(addr)) seated++; if (r.leader === addr) led++; if (r.votes[addr]) votes[r.votes[addr]] = (votes[r.votes[addr]] || 0) + 1; }
    }
    sample = { address: lc(a.sample_address), transactionsRead: txs.length, roundsSeated: seated, roundsLed: led, votes };
  }
  return {
    network: net.key, address: addr, found: !!v, validator: v,
    sample,
    explain: v ? `${addr} is one of ${vals.length} Studionet validators (${v.provider || 'unknown provider'}, model ${v.model || 'unknown'}, stake ${v.stake ?? 'unknown'}).${sample ? ` Across the ${sample.transactionsRead} most recent transactions of ${short(sample.address)} it sat in ${sample.roundsSeated} round(s), led ${sample.roundsLed}, votes: ${Object.entries(sample.votes).map(([k, n]) => `${n} ${k}`).join(', ') || 'none'}.` : ''}`
      : `${addr} is not in Studionet's validator list (sim_getAllValidators returned ${vals.length}).`,
    notes: ['Studionet keeps no per-validator history or event logs. Vote statistics are only computed over the transactions of `sample_address` when you pass one.'],
  };
}

// ------------------------------------------------------------------------------------------------
// get_transaction
// ------------------------------------------------------------------------------------------------
export async function getTransaction(ctx: Ctx, a: { network: NetworkKey; tx_id: string; span_blocks?: number }) {
  if (!isHash(a.tx_id)) throw new ToolError('tx_id must be a 32-byte hex GenLayer transaction id (0x + 64 hex characters)');
  const txId = lc(a.tx_id); const net = ctx.nets[a.network]; const rpc = ctx.rpc[a.network];
  return net.kind === 'studio' ? studioTransaction(ctx, net, rpc, txId) : chainTransaction(ctx, net, rpc, txId, a.span_blocks);
}

async function chainTransaction(ctx: Ctx, net: ChainNetwork, rpc: Rpc, txId: string, spanBlocks?: number) {
  const { rec, raw } = await C.storedTx(rpc, net, txId);
  if (rec.kind === 'missing') {
    const other = net.key === 'bradbury' ? 'clarke' : 'bradbury';
    let elsewhere = false; try { elsewhere = (await C.storedTx(ctx.rpc[other], ctx.nets[other] as ChainNetwork, txId)).rec.kind !== 'missing'; } catch { /* ignore */ }
    return { network: net.key, txId, found: false, explain: `No transaction ${txId} is stored on ${net.name} (getStoredTransactionDataLight returned an empty record).${elsewhere ? ` It does exist on ${ctx.nets[other].name}; ask again with network "${other}".` : ''}` };
  }
  const head = await C.headBlock(rpc);
  const span = Math.max(500, Math.min(C.MAX_SCAN_BLOCKS, Math.floor(spanBlocks ?? 20000)));
  const activation = Number(raw.readStateBlockRange?.activationBlock ?? 0n);
  const from = activation > 0 ? Math.max(0, activation - 200) : Math.max(0, head - span + 1);
  const to = Math.min(head, from + span - 1);
  const evs = await C.consensusEvents(rpc, net, from, to).then((list) => list.filter((e: any) => e.tx === txId));
  const rb = C.rebuildRounds(evs);
  const call = C.decodeCall(raw.txCalldata, rec.recipient);
  const ts = async (b: number | null) => (b == null ? null : (await C.blockInfo(rpc, b))?.timestamp ?? null);
  const tNew = await ts(rb.newB); const tAcc = await ts(rb.accB); const tFin = await ts(rb.finB);
  const t0 = tNew ?? (rec.created || null);
  const rounds = rb.rounds.map((r) => ({
    index: r.index, kind: r.kind, block: r.block, leader: r.leader, appellant: r.appellant ?? undefined, committee: r.committee, committeeSize: r.committee.length,
    votes: Object.fromEntries(Object.entries(r.votes).map(([k, v]) => [k, v.vote])), voteTally: tally(Object.fromEntries(Object.entries(r.votes).map(([k, v]) => [k, v.class]))),
    committed: r.committed.length, replaced: r.replaced, outcome: r.resultName,
  }));
  const gaps: string[] = [];
  if (rb.newB == null) gaps.push(`the NewTransaction event was not inside the scanned blocks ${from}–${to}; rounds before the window are missing.`);
  if (rec.statusName !== 'FINALIZED' && rb.finB == null && to === head) gaps.push('not finalized yet at the current head.');
  if (rec.statusName === 'FINALIZED' && rb.finB == null) gaps.push(`finalization happened after block ${to}; pass a larger span_blocks to time it.`);
  const appeals = rounds.filter((r) => r.kind === 'appeal').length;
  const out = {
    network: net.key, txId, found: true, type: rec.kind, contract: rec.kind === 'deploy' ? rec.recipient : rb.contract || rec.recipient, sender: rec.sender,
    method: call.method ?? rec.method, args: S.plain(call.args), kwargs: S.plain(call.kwargs), leaderOnly: rec.leaderOnly,
    status: rec.statusName, result: rec.resultName, numOfRounds: rec.rounds,
    lastRound: raw.lastRound ? { round: Number(raw.lastRound.round), votesCommitted: Number(raw.lastRound.votesCommitted), votesRevealed: Number(raw.lastRound.votesRevealed), validatorsCount: Number(raw.lastRound.validatorsCount), rotationsLeft: Number(raw.lastRound.rotationsLeft), appealBondWei: String(raw.lastRound.appealBond), result: C.resultName(Number(raw.lastRound.result)) } : null,
    activator: String(raw.activator || '').toLowerCase() || null, lastLeader: String(raw.lastLeader || '').toLowerCase() || null,
    rounds, appeals, leaderTimeouts: rb.leaderTimeouts, timeline: rb.timeline.slice(0, 60),
    timing: { basis: 'block timestamps', submittedAt: t0, acceptedAt: tAcc, finalizedAt: tFin, secondsToAccept: t0 != null && tAcc != null ? tAcc - t0 : null, secondsToFinalize: t0 != null && tFin != null ? tFin - t0 : null, createdTimestamp: rec.created || null, lastVoteTimestamp: rec.lastVote || null },
    scanned: { fromBlock: from, toBlock: to, events: evs.length },
    explain: '',
  };
  out.explain = explainTransaction({ networkName: net.name, type: out.type, contract: out.contract, sender: out.sender, method: out.method, args: out.args as unknown[] | null, status: out.status, result: out.result, rounds: rounds.map((r) => ({ kind: r.kind, leader: r.leader, committeeSize: r.committeeSize, voteTally: r.voteTally, outcome: r.outcome })), appeals, leaderTimeouts: rb.leaderTimeouts, timing: { secondsToAccept: out.timing.secondsToAccept, secondsToFinalize: out.timing.secondsToFinalize, basis: 'block timestamps' }, gaps });
  return out;
}

async function studioTransaction(ctx: Ctx, net: StudioNetwork, rpc: Rpc, txId: string) {
  const t = await S.studioTx(rpc, txId);
  if (!t) return { network: net.key, txId, found: false, explain: `Studionet has no transaction ${txId} (eth_getTransactionByHash: not found).` };
  const deploy = !!t.data?.contract_code || t.type === 1;
  const call = deploy ? { method: null, args: null, kwargs: null } : S.decodeStudioCalldata(t.data?.calldata);
  const ctorArgs = deploy ? S.decodeStudioCalldata(t.data?.calldata) : null;
  const rounds = S.studioRounds(t).map((r) => ({ index: r.index, kind: r.label ? `round "${r.label}"` : 'round', label: r.label, leader: r.leader, committee: r.committee, committeeSize: r.committee.length, votes: r.votes, voteTally: tally(r.votes), executionErrors: r.executionErrors, outcome: r.label }));
  const lr = t.last_round || null;
  const finalVotes = lr && Array.isArray(lr.round_validators) ? Object.fromEntries(lr.round_validators.map((a: string, i: number) => [lc(a), (lr.validator_votes_name || [])[i] ?? null])) : t.consensus_data?.votes ? Object.fromEntries(Object.entries(t.consensus_data.votes).map(([k, v]) => [lc(k), v])) : null;
  const leaderReceipt = (t.consensus_data?.leader_receipt || []).find((x: any) => x?.mode === 'leader') || (t.consensus_data?.leader_receipt || [])[0];
  const returned = leaderReceipt ? S.decodeStudioResult(leaderReceipt.result) : null;
  const created = S.createdSeconds(t);
  const res0 = (t.consensus_history?.consensus_results || [])[0];
  const accepted = res0?.monitoring?.ACCEPTED ?? (t.consensus_history?.latestDecision?.status === 'ACCEPTED' ? Number(t.consensus_history.latestDecision.materializedAt) : null);
  const finalized = t.consensus_history?.current_monitoring?.FINALIZED ?? null;
  const appeals = (t.appealed ? 1 : 0);
  const gaps: string[] = [];
  if (t.appealed) gaps.push('Studionet marks the transaction as appealed; the number of appeal rounds is the number of rounds after the first.');
  const out = {
    network: net.key, txId, found: true, type: deploy ? 'deploy' : 'call', contract: lc(deploy ? (t.data?.contract_address || t.to_address || '') : (t.to_address || '')) || null,
    sender: t.from_address ? lc(t.from_address) : null, method: call.method, args: call.args, kwargs: call.kwargs, constructorArgs: ctorArgs ? { args: ctorArgs.args, kwargs: ctorArgs.kwargs } : undefined,
    leaderOnly: !!t.leader_only, status: t.status ?? null, result: t.result_name ?? null, execution: t.txExecutionResultName ?? null,
    rounds, finalVotes, appealed: !!t.appealed, appeals: Math.max(appeals, Math.max(0, rounds.length - 1)), rotationCount: t.rotation_count ?? null,
    leaderTimeoutValidators: t.leader_timeout_validators ?? [],
    returned,
    fees: t.data?.fee_accounting ? { paidFeeValueWei: String(t.data.fee_accounting.paid_fee_value ?? ''), totalRefundedWei: String(t.data.fee_accounting.total_refunded ?? ''), primaryFeeSpentWei: String(t.data.fee_accounting.primary_fee_spent ?? ''), settlement: t.data.fee_accounting.settlement_reason ?? null } : null,
    timing: { basis: 'Studionet clock (created_timestamp and consensus monitoring timestamps)', submittedAt: created, acceptedAt: accepted, finalizedAt: finalized, secondsToAccept: created != null && accepted != null ? Math.round((accepted - created) * 10) / 10 : null, secondsToFinalize: created != null && finalized != null ? Math.round((finalized - created) * 10) / 10 : null, createdAt: t.created_at ?? null },
    explain: '',
  };
  out.explain = explainTransaction({ networkName: net.name, type: out.type, contract: out.contract, sender: out.sender, method: out.method, args: out.args, status: out.status, result: out.result, execution: out.execution, rounds: rounds.map((r) => ({ kind: r.kind, leader: r.leader, committeeSize: r.committeeSize, voteTally: r.voteTally, outcome: r.outcome })), appeals: out.appeals, timing: { secondsToAccept: out.timing.secondsToAccept, secondsToFinalize: out.timing.secondsToFinalize, basis: 'Studionet clock' }, returned, gaps });
  return out;
}

// ------------------------------------------------------------------------------------------------
// get_contract
// ------------------------------------------------------------------------------------------------
export async function getContract(ctx: Ctx, a: { network: NetworkKey; address: string; blocks?: number; max_source_chars?: number }) {
  const addr = requireAddr(a.address); const net = ctx.nets[a.network]; const rpc = ctx.rpc[a.network];
  const maxChars = Math.max(0, Math.min(200_000, a.max_source_chars ?? 20_000));
  const clip = (s: string | null) => (s == null ? null : s.length > maxChars ? s.slice(0, maxChars) : s);
  if (net.kind === 'studio') {
    let code: string | null = null; let codeErr: string | null = null;
    // Studionet looks contracts up case-sensitively: send the EIP-55 checksummed form.
    const cs = getAddress(addr);
    try { code = C.decodeCodeB64(await rpc.call('gen_getContractCode', [cs], 60_000)); } catch (e: any) { codeErr = String(e.message || e); }
    let schema: any = null; let schemaErr: string | null = null;
    try { schema = await rpc.call('gen_getContractSchema', [cs], 60_000); } catch (e: any) { schemaErr = String(e.message || e); }
    const txs = await S.studioTxsFor(rpc, addr);
    const deploy = [...txs].reverse().find((t) => t?.data?.contract_code && lc(t.data.contract_address || t.to_address || '') === addr) || null;
    const deploySource = deploy ? C.decodeCodeB64(deploy.data.contract_code) : null;
    const calls: Record<string, number> = {}; const statuses: Record<string, number> = {};
    for (const t of txs) { statuses[t.status] = (statuses[t.status] || 0) + 1; if (t?.data?.contract_code) continue; const m = S.decodeStudioCalldata(t?.data?.calldata).method || '(undecoded)'; calls[m] = (calls[m] || 0) + 1; }
    const src = code ?? deploySource;
    return {
      network: net.key, address: addr, found: !!(code || schema || txs.length),
      deploy: deploy ? { txId: deploy.hash, sender: lc(deploy.from_address || ''), createdAt: deploy.created_at ?? null, status: deploy.status } : null,
      sourceFrom: code ? 'gen_getContractCode' : deploySource ? 'deploy transaction' : null,
      sourceMatchesDeploy: code && deploySource ? sha256(code) === sha256(deploySource) : null, sourceSha256: src ? sha256(src) : null, sourceChars: src?.length ?? 0, source: clip(src),
      methods: C.schemaMethods(schema), methodsFromSource: src ? C.publicMethods(src) : null, features: src ? C.features(src) : null,
      transactions: { count: txs.length, byStatus: statuses, callsByMethod: calls },
      errors: [codeErr && `gen_getContractCode: ${codeErr}`, schemaErr && `gen_getContractSchema: ${schemaErr}`].filter(Boolean),
    };
  }
  // chain 4221: current code and schema through the SDK's own non-Studio requests, deploy record if the first tx in the window is it.
  let code: string | null = null; let codeErr: string | null = null; let schema: any = null; let schemaErr: string | null = null;
  try { const b64 = await rpc.call('gen_getContractCode', [{ address: addr }], 60_000); code = C.decodeCodeB64(b64); try { schema = await rpc.call('gen_getContractSchema', [{ code: b64 }], 60_000); } catch (e: any) { schemaErr = String(e.message || e); } } catch (e: any) { codeErr = C.isMethodMissing(e) ? 'gen_getContractCode is not served by this RPC' : String(e.message || e); }
  const head = await C.headBlock(rpc); const w = C.windowOf(head, a.blocks, 20000);
  const raw = await C.getLogs(rpc, { address: net.main, topics: [[TOPIC.New], null, addrTopic(addr)] }, w.from, w.to);
  const ids = [...new Set(raw.map((l: any) => lc(l.topics[1])))];
  let deploy: any = null; let deploySource: string | null = null;
  if (ids.length) {
    const first = await C.storedTx(rpc, net, ids[0] as string);
    if (first.rec.kind === 'deploy') { deploy = { txId: ids[0], sender: first.rec.sender, block: parseInt(raw[0].blockNumber, 16) }; deploySource = first.rec.code ?? null; }
  }
  const src = code ?? deploySource;
  return {
    network: net.key, address: addr, found: !!(code || ids.length),
    deploy, sourceFrom: code ? 'gen_getContractCode' : deploySource ? 'deploy transaction' : null,
    sourceMatchesDeploy: code && deploySource ? sha256(code) === sha256(deploySource) : null, sourceSha256: src ? sha256(src) : null, sourceChars: src?.length ?? 0, source: clip(src),
    methods: C.schemaMethods(schema), methodsFromSource: src ? C.publicMethods(src) : null, features: src ? C.features(src) : null,
    transactions: { inWindow: ids.length, window: { fromBlock: w.from, toBlock: w.to } },
    errors: [codeErr && `gen_getContractCode: ${codeErr}`, schemaErr && `gen_getContractSchema: ${schemaErr}`].filter(Boolean),
    notes: ['Transactions are found by the NewTransaction recipient topic. Deploys can carry a zero recipient in that event, so a deploy transaction is only identified when the earliest transaction in the window is the deploy.'],
  };
}

// ------------------------------------------------------------------------------------------------
// staking_events
// ------------------------------------------------------------------------------------------------
export async function stakingEventsTool(ctx: Ctx, a: { network: NetworkKey; blocks?: number; validator?: string; events?: string[]; limit?: number }) {
  const net = chainNet(ctx, a.network); const rpc = ctx.rpc[a.network];
  const who = a.validator ? requireAddr(a.validator) : null; const limit = Math.max(1, Math.min(500, a.limit ?? 100));
  const head = await C.headBlock(rpc); const w = C.windowOf(head, a.blocks, 5000);
  const r = await C.stakingEvents(rpc, net, w.from, w.to);
  const want = a.events?.length ? new Set(a.events.map((e) => e.toLowerCase())) : null;
  const all = [...r.events, ...r.strikes].filter((x: any) => (!who || x.v === who) && (!want || want.has(String(C.STAKING_EVENT_NAMES[x.e] || x.e).toLowerCase()) || want.has(String(x.e).toLowerCase())))
    .sort((x: any, y: any) => y.b - x.b || (y.i ?? 0) - (x.i ?? 0));
  const counts: Record<string, number> = {}; for (const x of all) { const n = C.STAKING_EVENT_NAMES[x.e] || x.e; counts[n] = (counts[n] || 0) + 1; }
  return {
    network: net.key, window: { fromBlock: w.from, toBlock: w.to, blocks: w.blocks }, validator: who, counts, total: all.length, returned: Math.min(limit, all.length),
    events: all.slice(0, limit).map((x: any) => ({ name: C.STAKING_EVENT_NAMES[x.e] || x.e, ...C.stakingEventJson(x) })),
    notes: [net.slashing ? 'Idleness strikes (SlashedFromIdleness) are read from Bradbury\'s slashing contract.' : 'No slashing contract address is known for Clarke, so no strikes are scanned.'],
  };
}

// ------------------------------------------------------------------------------------------------
// recent_consensus_activity
// ------------------------------------------------------------------------------------------------
export async function recentConsensus(ctx: Ctx, a: { network: NetworkKey; blocks?: number; address?: string; limit?: number }) {
  const net = ctx.nets[a.network]; const rpc = ctx.rpc[a.network];
  if (net.kind === 'studio') {
    if (!a.address) throw new ToolError('Studionet has no event logs; pass `address` (a contract or a sender) to summarise its recent transactions.');
    const addr = requireAddr(a.address); const n = Math.max(1, Math.min(100, a.limit ?? 25));
    const txs = (await S.studioTxsFor(rpc, addr)).slice(0, n);
    const byStatus: Record<string, number> = {}; const byResult: Record<string, number> = {}; const byExecution: Record<string, number> = {}; const votes: Record<string, number> = {}; const perValidator: Record<string, Record<string, number>> = {}; let appealed = 0; const fin: number[] = [];
    for (const t of txs) {
      byStatus[t.status] = (byStatus[t.status] || 0) + 1; if (t.result_name) byResult[t.result_name] = (byResult[t.result_name] || 0) + 1; if (t.txExecutionResultName) byExecution[t.txExecutionResultName] = (byExecution[t.txExecutionResultName] || 0) + 1; if (t.appealed) appealed++;
      for (const r of S.studioRounds(t)) for (const [v, x] of Object.entries(r.votes)) { votes[x] = (votes[x] || 0) + 1; (perValidator[v] ||= {})[x] = (perValidator[v][x] || 0) + 1; }
      const f = t.consensus_history?.current_monitoring?.FINALIZED; const c0 = S.createdSeconds(t); if (f != null && c0 != null) fin.push(f - c0);
    }
    fin.sort((x, y) => x - y);
    return { network: net.key, address: addr, transactionsRead: txs.length, byStatus, byResult, byExecution, appealed, votes, perValidator,
      secondsToFinalize: fin.length ? { n: fin.length, median: Math.round(fin[Math.floor((fin.length - 1) / 2)] * 10) / 10, max: Math.round(fin[fin.length - 1] * 10) / 10 } : null,
      recent: txs.slice(0, 10).map((t) => ({ txId: t.hash, status: t.status, result: t.result_name ?? null, execution: t.txExecutionResultName ?? null, method: t?.data?.contract_code ? '(deploy)' : S.decodeStudioCalldata(t?.data?.calldata).method, createdAt: t.created_at ?? null })) };
  }
  const head = await C.headBlock(rpc); const w = C.windowOf(head, a.blocks, 1000, 20000);
  const evs = await C.consensusEvents(rpc, net, w.from, w.to);
  const counts: Record<string, number> = {}; const voteTypes: Record<string, number> = {}; const voteClasses: Record<string, number> = { agree: 0, disagree: 0, timeout: 0, other: 0 };
  const perV = new Map<string, { votes: number; agree: number; disagree: number; timeout: number; other: number; leader: number }>(); const contracts = new Map<string, number>(); const appeals: any[] = []; const results: Record<string, number> = {}; const txs = new Set<string>();
  const V = (x: string) => { let r = perV.get(x); if (!r) { r = { votes: 0, agree: 0, disagree: 0, timeout: 0, other: 0, leader: 0 }; perV.set(x, r); } return r; };
  for (const e of evs) {
    counts[e.e] = (counts[e.e] || 0) + 1; if (e.tx) txs.add(e.tx);
    if (e.e === 'Revealed') { const n = C.voteName(e.d[0]); const c = C.voteClass(e.d[0]) as 'agree'; voteTypes[n] = (voteTypes[n] || 0) + 1; voteClasses[c]++; const r = V(e.a); r.votes++; r[c]++; if (e.d[1]) { const rn = C.resultName(e.d[2]) || String(e.d[2]); results[rn] = (results[rn] || 0) + 1; } }
    else if (e.e === 'Activated') V(e.a).leader++;
    else if (e.e === 'New' && e.a && !/^0x0{40}$/.test(e.a)) contracts.set(e.a, (contracts.get(e.a) || 0) + 1);
    else if (e.e === 'Appeal') appeals.push({ txId: e.tx, block: e.b, committeeSize: (e.d || []).length });
  }
  const b0 = await C.blockInfo(rpc, w.from); const b1 = await C.blockInfo(rpc, w.to);
  const totalVotes = Object.values(voteClasses).reduce((s, n) => s + n, 0);
  const named: Record<string, string> = { New: 'NewTransaction', Activated: 'TransactionActivated', Proposed: 'TransactionReceiptProposed', Committed: 'VoteCommitted', Revealed: 'VoteRevealed', AllCommitted: 'AllVotesCommitted', Accepted: 'TransactionAccepted', Finalized: 'TransactionFinalized', Undetermined: 'TransactionUndetermined', Cancelled: 'TransactionCancelled', LeaderTimeout: 'TransactionLeaderTimeout', LeaderRot: 'TransactionLeaderRotated', LeaderRepl: 'TransactionLeaderReplaced', LeaderIdle: 'LeaderIdlenessProcessed', ValRepl: 'ValidatorReplaced', ActRepl: 'ActivatorReplaced', Appeal: 'AppealStarted', IdleAccepted: 'ProcessIdlenessAccepted', TribReveal: 'TribunalAppealVoteRevealed', Undecoded: 'undecoded' };
  return {
    network: net.key, window: { fromBlock: w.from, toBlock: w.to, blocks: w.blocks, fromTimestamp: b0?.timestamp ?? null, toTimestamp: b1?.timestamp ?? null, seconds: b0 && b1 ? b1.timestamp - b0.timestamp : null },
    transactionsTouched: txs.size, events: Object.fromEntries(Object.entries(counts).map(([k, n]) => [named[k] || k, n])),
    votes: { total: totalVotes, byType: voteTypes, byClass: voteClasses, timeoutRate: totalVotes ? voteClasses.timeout / totalVotes : null }, roundResults: results,
    leaderTimeoutRate: counts.Activated ? (counts.LeaderTimeout || 0) / counts.Activated : null,
    appeals: appeals.slice(-20),
    topValidators: [...perV.entries()].sort((x, y) => y[1].votes - x[1].votes).slice(0, Math.max(1, Math.min(50, a.limit ?? 15))).map(([addr, r]) => ({ address: addr, ...r })),
    topContracts: [...contracts.entries()].sort((x, y) => y[1] - x[1]).slice(0, 10).map(([addr, n]) => ({ address: addr, newTransactions: n })),
  };
}

// ------------------------------------------------------------------------------------------------
// estimate_fees (genlayer-js)
// ------------------------------------------------------------------------------------------------
export async function estimateFees(ctx: Ctx, a: { network: NetworkKey; leader_timeunits?: number; validator_timeunits?: number; appeal_rounds?: number; rotations?: number[]; execution_budget_per_round_wei?: string; write_call?: { address: string; function_name: string; args?: unknown[] } }) {
  const net = ctx.nets[a.network];
  const client: any = createClient({ chain: net.sdkChain as any, endpoint: net.rpcUrl });
  const opts: Record<string, unknown> = {};
  if (a.leader_timeunits != null) opts.leaderTimeunitsAllocation = BigInt(a.leader_timeunits);
  if (a.validator_timeunits != null) opts.validatorTimeunitsAllocation = BigInt(a.validator_timeunits);
  if (a.appeal_rounds != null) opts.appealRounds = BigInt(a.appeal_rounds);
  if (a.rotations) opts.rotations = a.rotations.map((n) => BigInt(n));
  if (a.execution_budget_per_round_wei != null) opts.executionBudgetPerRound = BigInt(a.execution_budget_per_round_wei);
  let est: any; let method: string;
  const quiet = async <T>(f: () => Promise<T>) => { const e = console.error; const w = console.warn; console.error = () => {}; console.warn = () => {}; try { return await f(); } finally { console.error = e; console.warn = w; } };
  try {
    if (a.write_call) {
      if (net.kind !== 'studio') throw new ToolError('write_call simulation is only offered on studionet (it uses Studio\'s sim_estimateTransactionFees).');
      method = 'estimateTransactionFeesForWrite';
      est = await quiet(() => client.estimateTransactionFeesForWrite({ address: getAddress(requireAddr(a.write_call!.address)), functionName: a.write_call!.function_name, args: a.write_call!.args || [], ...opts }));
    } else { method = 'estimateTransactionFees'; est = await quiet(() => client.estimateTransactionFees(opts)); }
  } catch (e: any) {
    if (e instanceof ToolError) throw e;
    throw new ToolError(`genlayer-js ${a.write_call ? 'estimateTransactionFeesForWrite' : 'estimateTransactionFees'} failed: ${e?.message || e?.shortMessage || JSON.stringify(e)}`);
  }
  const fee = BigInt(est.feeValue ?? 0n);
  return {
    network: net.key, sdkMethod: method, feeValueWei: fee.toString(), feeValueGen: Number(fee / 10n ** 9n) / 1e9,
    distribution: S.plain(est.distribution), policy: S.plain(est.policy), observed: S.plain(est.observed ?? null),
    notes: [
      net.kind === 'studio' ? 'Studio has no on-chain FeeManager; genlayer-js computes the fee value locally from sim_getFeeConfig (Studio trusted mode).' : 'Computed by genlayer-js through the chain\'s FeeManager contract (calculateRoundFees).',
      'The fee value is the amount a sender would attach; unused budget is refunded after settlement. Nothing was submitted.',
    ],
  };
}

export { encodeCodeB64 };
