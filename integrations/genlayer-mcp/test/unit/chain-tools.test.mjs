// Every tool on the chain-4221 fixture (synthetic, encoded from the dashboard scenario; see scripts/make-chain-fixture.mjs).
// Expected numbers are the dashboard's hand-worked values (test/fixtures/dash/validator-scenario.json "expected") where
// they exist, otherwise counted by hand from the scenario logs listed in the fixture generator.
import test from 'node:test';
import assert from 'node:assert/strict';
import { fixtureCtx, chainFx, T, NOW } from '../helpers/ctx.mjs';
import { loadJson } from '../helpers/mock-node.mjs';

const SC = loadJson('dash/validator-scenario.json');
const CX = loadJson('dash/contracts.json');
const V = chainFx.ids.validator; const O = chainFx.ids.others; const TX = chainFx.ids.tx;

test('network_status (bradbury): head, epoch, validator counts, minimums, contract addresses', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.networkStatus(ctx, { network: 'bradbury' });
  assert.equal(r.headBlock, 704000); assert.equal(r.epoch, 3);
  assert.deepEqual(r.validators, { joined: 5, selectable: 4, banned: 1, quarantined: 0 });
  assert.deepEqual(r.minimums, { validatorSelfStakeGen: 42000, delegatorStakeGen: 42 });
  assert.equal(r.headTimestamp, chainFx.timestamps.t0 + (704000 - chainFx.timestamps.b0) * 2);
  assert.equal(r.headAgeSeconds, Math.floor(NOW / 1000) - r.headTimestamp);
  assert.equal(r.contracts.consensusMain, '0x0f4f0e05475723790e4a2ed0598370783c300926');
  assert.deepEqual(r.errors, []);
});

test('list_validators (bradbury): sorted by stake, statuses from the staking sets, identities, paging', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.listValidators(ctx, { network: 'bradbury' });
  assert.equal(r.total, 5);
  assert.deepEqual(r.validators.map((v) => v.address), [O[0], V, O[1], O[3], O[2]]);
  const mine = r.validators[1];
  assert.equal(mine.moniker, 'Test Node'); assert.equal(mine.selfStakeGen, SC.expected.self); assert.equal(mine.delegatedStakeGen, SC.expected.delegated); assert.equal(mine.delegators, 2);
  assert.equal(r.validators.find((v) => v.address === O[3]).status, 'banned');
  const p = await T.listValidators(ctx, { network: 'bradbury', limit: 2, offset: 2, include_identity: false });
  assert.deepEqual(p.validators.map((v) => v.rank), [3, 4]); assert.equal(p.validators[0].moniker, null);
});

test('get_validator (bradbury): stake, identity, votes, leader slots, replacements, strikes, bans', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.getValidator(ctx, { network: 'bradbury', address: V.toUpperCase().replace('0X', '0x') });
  assert.equal(r.address, V); assert.equal(r.status, 'selectable'); assert.equal(r.identity.moniker, 'Test Node'); assert.equal(r.operator, SC.operator); assert.equal(r.owner, SC.owners[1]);
  assert.equal(r.stake.selfGen, SC.expected.self); assert.equal(r.stake.delegatedGen, SC.expected.delegated);
  const a = r.activity;
  assert.equal(a.votesRevealed, SC.expected.votes);
  assert.deepEqual(a.votesByClass, { agree: SC.expected.agree, disagree: SC.expected.disagree, timeout: SC.expected.timeout, other: 0 });
  assert.deepEqual(a.votesByType, { FINISHED_WITH_RETURN: 1, NONDET_DISAGREE: 1, TIMEOUT: 1, FINISHED_WITH_ERROR: 1 });
  assert.equal(a.leaderActivations, SC.expected.leaderSlots); assert.equal(a.replacedOutOfCommittee, SC.expected.replaced); assert.equal(a.commits, 2);
  assert.equal(a.timeoutRate, 0.25);
  assert.equal(r.strikes.length, SC.expected.strikes); assert.equal(r.strikes[0].strikeType, 2); assert.equal(r.strikes[0].strikeTypeReading, 'leader idle');
  assert.equal(r.bans.length, SC.expected.bans); assert.equal(r.bans[0].bannedUntilEpoch, 5);
  assert.match(r.explain, /Test Node/); assert.match(r.explain, /4 revealed votes/); assert.match(r.explain, /2 leader activations/); assert.match(r.explain, /1 idleness strike,/);
  assert.equal(r.window.blocks, 5000); assert.equal(r.window.fromBlock, 699001);
});

test('get_validator: a narrow window only counts what is inside it', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.getValidator(ctx, { network: 'bradbury', address: V, blocks: 500 }); // blocks 703501..704000: only tx5's reveal
  assert.equal(r.activity.votesRevealed, 1); assert.deepEqual(r.activity.votesByType, { FINISHED_WITH_ERROR: 1 }); assert.equal(r.strikes.length, 0);
});

test('log scans shrink their range when the node refuses large ranges', async () => {
  const { ctx, chain } = fixtureCtx({ maxRange: 1200 });
  const r = await T.getValidator(ctx, { network: 'bradbury', address: V });
  assert.equal(r.activity.votesRevealed, SC.expected.votes);
  assert.ok(chain.calls.filter((m) => m === 'eth_getLogs').length > 8);
});

test('get_transaction (bradbury): call, one round, votes per validator, timing from block timestamps', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.getTransaction(ctx, { network: 'bradbury', tx_id: TX[0] });
  assert.equal(r.found, true); assert.equal(r.type, 'call'); assert.equal(r.method, 'update_storage'); assert.deepEqual(r.args, ['hello']);
  assert.equal(r.contract, SC.contracts[0]); assert.equal(r.status, 'FINALIZED'); assert.equal(r.result, 'MAJORITY_AGREE');
  assert.equal(r.rounds.length, 1); const [x] = r.rounds;
  assert.equal(x.kind, 'proposal'); assert.equal(x.leader, V); assert.deepEqual(x.committee, [V, O[0], O[1]]);
  assert.deepEqual(x.votes, { [V]: 'FINISHED_WITH_RETURN', [O[0]]: 'FINISHED_WITH_RETURN', [O[1]]: 'NONDET_DISAGREE' }); assert.equal(x.outcome, 'Majority agree');
  assert.equal(r.timing.secondsToAccept, (701305 - 701290) * 2); assert.equal(r.timing.secondsToFinalize, (701900 - 701290) * 2);
  assert.equal(r.appeals, 0);
  assert.equal(r.explain, [
    'This transaction on Testnet Bradbury called update_storage("hello") on contract 0xc0c1…0c01, sent by 0x4444…4444.',
    'Consensus took 1 round:',
    '  1. proposal, leader 0xaaaa…aaaa, 3 validators; votes: 2 agree, 1 disagree; outcome: Majority agree.',
    'No appeal was started.',
    'Current status: FINALIZED (consensus result MAJORITY_AGREE).',
    'Timing (block timestamps): accepted 30 s after submission, finalized 20 min 20 s after submission.',
  ].join('\n'));
});

test('get_transaction (bradbury): appeal round with appellant and changed outcome', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.getTransaction(ctx, { network: 'bradbury', tx_id: TX[1] });
  assert.equal(r.rounds.length, 2); assert.equal(r.appeals, 1);
  const ap = r.rounds[1];
  assert.equal(ap.kind, 'appeal'); assert.equal(ap.appellant, O[3]); assert.deepEqual(ap.committee, [V, O[2], O[3]]); assert.equal(ap.outcome, 'Majority disagree');
  assert.deepEqual(ap.voteTally, { timeout: 1, disagree: 2 });
  assert.match(r.explain, /It was appealed 1 time\./); assert.match(r.explain, /2\. appeal, 3 validators; votes: 2 disagree, 1 timeout; outcome: Majority disagree\./);
  assert.match(r.explain, /Note: not finalized yet at the current head\./);
  assert.equal(r.lastRound.appealBondWei, '1');
});

test('get_transaction (bradbury): leader timeout and missing data are reported, not invented', async () => {
  const { ctx } = fixtureCtx();
  const short = await T.getTransaction(ctx, { network: 'bradbury', tx_id: TX[0], span_blocks: 500 }); // 701100..701599: finalization (701900) outside
  assert.equal(short.timing.secondsToFinalize, null); assert.match(short.explain, /finalization happened after block 701599/);
  const missing = await T.getTransaction(ctx, { network: 'bradbury', tx_id: TX[5] });
  assert.equal(missing.found, false); assert.match(missing.explain, /No transaction .* is stored on Testnet Bradbury/);
  await assert.rejects(T.getTransaction(ctx, { network: 'bradbury', tx_id: '0x1234' }), /32-byte/);
});

test('get_contract (bradbury): source, schema methods, source methods, transactions in window', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.getContract(ctx, { network: 'bradbury', address: SC.contracts[0] });
  assert.equal(r.source, CX.sources.storage); assert.equal(r.sourceFrom, 'gen_getContractCode');
  assert.deepEqual(r.methods.map((m) => `${m.name}:${m.kind}`), ['get_storage:view', 'tip:write (payable)', 'update_storage:write']);
  assert.deepEqual(r.methodsFromSource.map((m) => m.name), ['get_storage', 'update_storage']);
  assert.equal(r.features.classes[0], 'Storage'); assert.equal(r.transactions.inWindow, 2); assert.equal(r.deploy, null);
  const meta = await T.getContract(ctx, { network: 'bradbury', address: SC.contracts[0], max_source_chars: 0 });
  assert.equal(meta.source, ''); assert.equal(meta.sourceChars, CX.sources.storage.length);
  const none = await T.getContract(ctx, { network: 'bradbury', address: SC.contracts[1] });
  assert.equal(none.source, null); assert.ok(none.errors.length === 1);
});

test('staking_events (bradbury): decoded events, GEN amounts, filters', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.stakingEventsTool(ctx, { network: 'bradbury', validator: V });
  assert.equal(r.total, SC.staking.length + 1); // 14 staking events + 1 strike for this validator
  assert.equal(r.events[0].name, 'ValidatorClaim'); assert.equal(r.events[0].amountGen, 500);
  const primes = await T.stakingEventsTool(ctx, { network: 'bradbury', events: ['ValidatorPrime'] });
  assert.deepEqual(primes.events.map((e) => [e.epoch, e.validatorRewardsGen, e.delegatorRewardsGen]), [[3, 110, 25], [2, 100, 20]]);
  const all = await T.stakingEventsTool(ctx, { network: 'bradbury' });
  assert.equal(all.counts.EpochAdvance, 3); assert.equal(all.counts.SlashedFromIdleness, 2);
  const cl = await T.stakingEventsTool(ctx, { network: 'clarke' });
  assert.equal(cl.total, 0); assert.match(cl.notes[0], /No slashing contract/);
  await assert.rejects(T.stakingEventsTool(ctx, { network: 'studionet' }), /no staking contract/);
});

test('recent_consensus_activity (bradbury): counts, votes, results, appeals, leader-timeout rate', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.recentConsensus(ctx, { network: 'bradbury', blocks: 5000 });
  assert.equal(r.events.VoteRevealed, 12); assert.equal(r.events.NewTransaction, 4); assert.equal(r.events.AppealStarted, 1);
  assert.deepEqual(r.votes.byClass, { agree: 7, disagree: 4, timeout: 1, other: 0 });
  assert.deepEqual(r.roundResults, { MAJORITY_AGREE: 5, MAJORITY_DISAGREE: 1 });
  assert.equal(r.leaderTimeoutRate, 1 / 5); assert.equal(r.transactionsTouched, 5);
  assert.deepEqual(r.topContracts, [{ address: SC.contracts[0], newTransactions: 2 }, { address: SC.contracts[1], newTransactions: 2 }]);
  assert.equal(r.window.seconds, 4999 * 2);
  await assert.rejects(T.recentConsensus(ctx, { network: 'studionet' }), /pass `address`/);
});

test('estimate_fees (bradbury): genlayer-js goes through the FeeManager contract via the paced transport', async () => {
  const { ctx, chain } = fixtureCtx();
  const r = await T.estimateFees(ctx, { network: 'bradbury' });
  assert.equal(r.sdkMethod, 'estimateTransactionFees');
  assert.equal(r.feeValueWei, BigInt(chainFx.feeManager.otherwise).toString()); // FeeManager.calculateRoundFees answer + 0 message fees
  assert.equal(r.policy.genPerTimeUnit, 1); assert.equal(r.policy.receiptGasPrice, 250000000);
  assert.ok(chain.calls.includes('eth_gasPrice'));
  await assert.rejects(T.estimateFees(ctx, { network: 'bradbury', write_call: { address: SC.contracts[0], function_name: 'update_storage', args: ['x'] } }), /only offered on studionet/);
});

test('bad addresses are rejected before any request', async () => {
  const { ctx, chain } = fixtureCtx();
  await assert.rejects(T.getValidator(ctx, { network: 'bradbury', address: '0x12' }), /not an address/);
  assert.equal(chain.calls.length, 0);
});
