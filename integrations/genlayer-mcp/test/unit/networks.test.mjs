// Addresses and ABIs: everything the server uses still matches genlayer-js and the dashboard it was taken from.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { testnetBradbury, testnetClarke, studionet } from 'genlayer-js/chains';
import { buildNetworks } from '../../dist/src/networks.js';
import { networksDoc, consensusDoc, limitsDoc } from '../../dist/src/docs.js';

test('network addresses match the genlayer-js 2.2.0 chain configs', () => {
  const n = buildNetworks();
  for (const [k, c] of [['bradbury', testnetBradbury], ['clarke', testnetClarke]]) {
    assert.equal(n[k].main, c.consensusMainContract.address.toLowerCase(), `${k} main`);
    assert.equal(n[k].data, c.consensusDataContract.address.toLowerCase(), `${k} data`);
    assert.equal(n[k].staking, c.stakingContract.address.toLowerCase(), `${k} staking`);
    assert.equal(n[k].rpcUrl, c.rpcUrls.default.http[0]);
    assert.equal(c.id, 4221);
  }
  assert.equal(n.studionet.rpcUrl, studionet.rpcUrls.default.http[0]); assert.equal(studionet.id, 61999);
  assert.equal(n.bradbury.slashing, '0x3927c3a6ced5de740f02f29c59eb9c253c735b6d'); assert.equal(n.clarke.slashing, null);
  assert.deepEqual(testnetBradbury.stakingContract.abi, testnetClarke.stakingContract.abi, 'one staking ABI serves both deployments');
});

test('RPC URLs can be overridden', () => {
  const n = buildNetworks({ studionet: 'http://x/api', bradbury: 'http://y' });
  assert.equal(n.studionet.rpcUrl, 'http://x/api'); assert.equal(n.bradbury.rpcUrl, 'http://y');
});

test('vendored dashboard cores are byte-identical to the dashboard sources (when the dashboard is checked out)', (t) => {
  const dash = process.env.GENLAYER_DASH_DIR || '/home/claude/dash';
  if (!existsSync(`${dash}/src/consensus/core.mjs`)) { t.skip('dashboard checkout not found'); return; }
  for (const d of ['consensus', 'chooser', 'validator', 'contracts']) {
    assert.equal(readFileSync(new URL(`../../src/vendor/dash/${d}/core.mjs`, import.meta.url), 'utf8'), readFileSync(`${dash}/src/${d}/core.mjs`, 'utf8'), d);
  }
});

test('resources are generated from the constants in use', () => {
  const n = buildNetworks();
  const doc = networksDoc(n);
  for (const k of ['bradbury', 'clarke']) for (const a of [n[k].main, n[k].staking, n[k].data]) assert.ok(doc.includes(a));
  const c = consensusDoc();
  assert.match(c, /\| 3 \| TIMEOUT \| timeout \|/); assert.match(c, /\| 4 \| NONDET_DISAGREE \| disagree \|/); assert.match(c, /\| 1 \| MAJORITY_AGREE \|/);
  assert.match(limitsDoc(), /250 ms apart/);
});
