import test from 'node:test';
import assert from 'node:assert/strict';
import { explainTransaction, explainValidator, duration, callSig, tally } from '../../dist/src/explain.js';

test('duration and call signatures', () => {
  assert.equal(duration(19.4), '19 s'); assert.equal(duration(1220), '20 min 20 s'); assert.equal(duration(7300), '2 h 1 min'); assert.equal(duration(null), null); assert.equal(duration(-1), null);
  assert.equal(callSig('f', ['a', 1, { x: 2 }]), 'f("a", 1, {"x":2})'); assert.equal(callSig(null, []), null);
  assert.deepEqual(tally({ a: 'agree', b: 'agree', c: 'idle' }), { agree: 2, idle: 1 });
});

test('explainTransaction states only what it is given and names the gaps', () => {
  const s = explainTransaction({ networkName: 'Testnet Clarke', type: 'call', contract: null, sender: null, method: null, args: null, status: null, result: null, rounds: [], appeals: 0, timing: { secondsToAccept: null, secondsToFinalize: null, basis: 'block timestamps' }, gaps: ['the NewTransaction event was not inside the scanned blocks.'] });
  assert.equal(s, [
    'This transaction on Testnet Clarke called a method that could not be decoded on contract (unknown).',
    'No consensus round was found in the data read.',
    'No appeal was started.',
    'Current status: unknown.',
    'Note: the NewTransaction event was not inside the scanned blocks.',
  ].join('\n'));
  assert.doesNotMatch(s, /Timing/);
});

test('explainValidator', () => {
  const s = explainValidator({ networkName: 'Testnet Bradbury', address: '0xabc', moniker: null, status: 'banned', selfStakeGen: 1000, delegatedStakeGen: 0, window: 'the last 10 blocks', votes: {}, votesTotal: 0, leaderActivations: 1, replacedOut: 0, strikes: 3, bans: 1, bannedNow: true });
  assert.match(s, /^0xabc on Testnet Bradbury: status banned\./); assert.match(s, /0 revealed votes, 1 leader activation,/); assert.match(s, /3 idleness strikes, 1 ban event\./); assert.match(s, /banned right now/);
});
