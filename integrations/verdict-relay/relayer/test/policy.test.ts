// The relayer loads the kit's settlement policy (research/settlement-safety) and runs under its
// bridge tier. These tests read the real policy file.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadPolicy, relayTier } from '../src/policy.ts';
import { NETWORKS } from '../src/genlayer.ts';

const P = loadPolicy();

test('the relay runs under T3_BRIDGE, which waits for FINALIZED', () => {
  const t = relayTier(P);
  assert.equal(t.id, 'T3_BRIDGE');
  assert.equal(t.waitFor, 'FINALIZED');
});

test('the policy default tier also waits for FINALIZED', () => {
  assert.equal(relayTier(P, P.defaultTier).waitFor, 'FINALIZED');
});

test('fast-lane and provisional tiers are refused for a relay', () => {
  assert.throws(() => relayTier(P, 'T1_FAST_REVERSIBLE'), /must wait for FINALIZED/);
  assert.throws(() => relayTier(P, 'T0_PROVISIONAL'), /must wait for FINALIZED/);
});

test('no-result verdicts are a wait in the policy, as in the relayer', () => {
  assert.ok(P.noResultVerdicts.statuses.includes('LeaderTimeout'));
  assert.match(P.noResultVerdicts.rule, /FINALIZED/);
});

test('chain 4221 appeal window in the relayer matches the policy\'s observed window', () => {
  assert.equal(NETWORKS.bradbury.appealWindowSeconds, P.network.observedAppealWindowSeconds);
});
