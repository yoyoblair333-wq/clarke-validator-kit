// Every tool on Studionet answers recorded live (test/fixtures/studionet.json, scripts/record-studionet.mjs).
// Two kinds of checks: (1) the replay reproduces exactly what the tools returned live at recording time
// (test/fixtures/studionet-expected.json), which also proves the size-trimming of the recording dropped nothing used;
// (2) facts cross-checked against independent evidence: the glfx live run (integrations/glfx/docs/live/run.json)
// that created this contract and these transactions, and the raw recorded answers.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { fixtureCtx, studioRec, T } from '../helpers/ctx.mjs';
import { STUDIO, STUDIO_CASES } from '../helpers/cases.mjs';
import { loadJson } from '../helpers/mock-node.mjs';

const EXPECTED = loadJson('studionet-expected.json').results;
const GLFX = new URL('../../../glfx/docs/live/run.json', import.meta.url);
const glfx = existsSync(GLFX) ? JSON.parse(readFileSync(GLFX)) : null;
const lc = (s) => s.toLowerCase();

for (const c of STUDIO_CASES) {
  test(`studionet replay: ${c.name} (${c.fn}) matches the live result`, async () => {
    const { ctx } = fixtureCtx();
    const r = await T[c.fn](ctx, c.args);
    const norm = (o) => { const x = JSON.parse(JSON.stringify(o)); if (x && 'rpc' in x) delete x.rpc; return x; }; // the RPC URL is the fixture's in the replay
    assert.deepEqual(norm(r), norm(EXPECTED[c.name]));
  });
}

test('studionet network_status and list_validators match the recorded validator set', async () => {
  const { ctx } = fixtureCtx();
  const raw = studioRec.entries['sim_getAllValidators []'];
  const s = await T.networkStatus(ctx, { network: 'studionet' });
  assert.equal(s.chainId, 61999); assert.equal(s.validators.count, raw.length);
  const l = await T.listValidators(ctx, { network: 'studionet', limit: 100 });
  assert.deepEqual(l.validators.map((v) => v.address).sort(), raw.map((v) => lc(v.address)).sort());
  assert.ok(l.validators.every((v) => !('plugin_config' in v) && !('config' in v)), 'node configs are not passed through');
});

test('studionet get_transaction: decoded call, votes and result agree with the raw answer and the glfx run', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.getTransaction(ctx, { network: 'studionet', tx_id: STUDIO.callTx });
  const raw = studioRec.entries[`eth_getTransactionByHash ${JSON.stringify([STUDIO.callTx])}`];
  assert.equal(r.method, 'record_rate'); assert.deepEqual(r.args, ['USD', 'JPY', '2026-11-27', 0]);
  assert.equal(r.result, raw.result_name); assert.equal(r.status, raw.status);
  assert.deepEqual(r.finalVotes, Object.fromEntries(raw.last_round.round_validators.map((a, i) => [lc(a), raw.last_round.validator_votes_name[i]])));
  assert.deepEqual(r.rounds[0].voteTally, { agree: 4, idle: 1 });
  assert.equal(r.rounds[0].leader, lc(raw.last_leader));
  assert.equal(r.returned.status, 'return'); assert.equal(r.returned.value.rate_e9, 159541845396);
  if (glfx) {
    const step = glfx.steps.find((s) => s.tx === STUDIO.callTx);
    assert.equal(r.result, step.result); assert.equal(r.execution === 'FINISHED_WITH_RETURN' ? 'SUCCESS' : r.execution, step.execution);
    assert.equal(r.method, step.method); assert.equal(r.returned.value.rate_e9, JSON.parse(step.returned).rate_e9);
  }
  assert.match(r.explain, /called record_rate\("USD", "JPY", "2026-11-27", 0\)/); assert.match(r.explain, /votes: 4 agree, 1 idle/);
});

test('studionet get_transaction: deploy and not-found', async () => {
  const { ctx } = fixtureCtx();
  const d = await T.getTransaction(ctx, { network: 'studionet', tx_id: STUDIO.deployTx });
  assert.equal(d.type, 'deploy'); assert.equal(d.contract, lc(STUDIO.contract)); assert.match(d.explain, /deployed an Intelligent Contract at 0xbc29/);
  const m = await T.getTransaction(ctx, { network: 'studionet', tx_id: STUDIO.missingTx });
  assert.equal(m.found, false);
});

test('studionet get_contract: source hash equals the glfx deploy evidence; schema and deploy tx found', async () => {
  const { ctx } = fixtureCtx();
  const r = await T.getContract(ctx, { network: 'studionet', address: STUDIO.contract, max_source_chars: 400 });
  assert.equal(r.sourceFrom, 'gen_getContractCode'); assert.equal(r.sourceMatchesDeploy, true);
  assert.equal(r.deploy.txId, STUDIO.deployTx);
  if (glfx) assert.equal(r.sourceSha256, glfx.steps[0].source_sha256);
  assert.deepEqual(r.methods.map((m) => m.name), ['convert', 'indicator', 'rate', 'record_indicator', 'record_rate', 'refresh_indicator']);
  assert.equal(r.source.length, 400); assert.ok(r.features.web);
});

test('studionet get_validator and recent activity: votes counted over the named address only', async () => {
  const { ctx } = fixtureCtx();
  const v = await T.getValidator(ctx, { network: 'studionet', address: STUDIO.leader, sample_address: STUDIO.contract });
  assert.equal(v.found, true); assert.equal(v.sample.transactionsRead, 8);
  const a = await T.recentConsensus(ctx, { network: 'studionet', address: STUDIO.contract });
  assert.equal(a.transactionsRead, 8); assert.equal(a.byStatus.FINALIZED, 8);
  const total = Object.values(a.votes).reduce((s, n) => s + n, 0);
  const per = Object.values(a.perValidator).reduce((s, m) => s + Object.values(m).reduce((x, y) => x + y, 0), 0);
  assert.equal(total, per);
});

test('studionet estimate_fees: SDK local fee math from sim_getFeeConfig; write_call uses sim_estimateTransactionFees', async () => {
  const { ctx, studio } = fixtureCtx();
  const f = await T.estimateFees(ctx, { network: 'studionet' });
  assert.equal(f.policy.genPerTimeUnit, Number(studioRec.entries['sim_getFeeConfig []'].policy.genPerTimeUnit));
  assert.ok(BigInt(f.feeValueWei) > 0n);
  const w = await T.estimateFees(ctx, { network: 'studionet', write_call: { address: STUDIO.contract, function_name: 'record_rate', args: ['USD', 'JPY', '2026-11-27', 0] } });
  assert.equal(w.sdkMethod, 'estimateTransactionFeesForWrite'); assert.ok(w.observed);
  assert.ok(studio.calls.includes('sim_estimateTransactionFees'));
});
