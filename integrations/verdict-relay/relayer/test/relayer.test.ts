// Relayer unit tests. Offline: the studionet fixture is a recorded, trimmed real transaction; the
// other states (ACCEPTED, appeal, overturn, cancel, undetermined, error, chain 4221) are derived
// from it or built by hand and are labelled as such.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { keccak256, toHex, toBytes, hashTypedData, recoverTypedDataAddress } from 'viem';
import { privateKeyToAccount, generatePrivateKey } from 'viem/accounts';
import { abi } from 'genlayer-js';
import { assess, readOnce, readStable, waitForFinal, decodeStudioReturn, studioMethod, NETWORKS, statusName } from '../src/genlayer.ts';
import type { Watch, GenLayerReader } from '../src/genlayer.ts';
import { makeVerdict, signAttestation, aggregate, digestOf, canonicalJson, canonicalResult, domainOf, VERDICT_TYPES } from '../src/verdict.ts';

const FX = JSON.parse(fs.readFileSync(new URL('./fixtures/studionet_finalized_record_balance.json', import.meta.url), 'utf8'));
const GLC = FX.to_address as string;
const W: Watch = { network: NETWORKS.studionet, glContract: GLC, method: 'record_balance' };
const FIN = FX.consensus_history.latestDecision.appealDeadline as number;
const LATER = FIN + 3600;
const clone = (o: any) => JSON.parse(JSON.stringify(o));
const DOMAIN = { chainId: 31337, verifyingContract: '0x5FbDB2315678afecb367f032d93F642f64180aa3' as const };

/** builds a studio-shaped transaction whose leader returns `value` (GenVM calldata, kind byte 0) */
function studioTx(value: unknown, patch: Record<string, unknown> = {}) {
  const tx = clone(FX);
  const raw = Buffer.from(new Uint8Array([0, ...abi.calldata.encode(value as any)])).toString('base64');
  tx.consensus_data.leader_receipt = [{ mode: 'leader', result: { raw, status: 'return' } }];
  return Object.assign(tx, patch);
}

// ---------------------------------------------------------------- reading the real fixture

test('real studionet FINALIZED transaction yields an attestation', () => {
  const a = assess(FX, W, LATER);
  assert.equal(a.state, 'final');
  if (a.state !== 'final') return;
  assert.equal(a.attestation.verdict.finalizedAt, BigInt(FIN));
  assert.equal(a.attestation.verdict.glChainId, 61999n);
  assert.equal(a.attestation.verdict.method, 'record_balance');
  assert.equal(a.attestation.verdict.txId, FX.tx_id.toLowerCase());
  assert.equal(a.attestation.resultText, '{"address":"0x4200000000000000000000000000000000000006","block":"65824525","chain":"base","wei":"296202488468821269074238"}');
  assert.equal(a.attestation.verdict.resultHash, keccak256(a.attestation.result));
});

test('method is decoded from GenVM calldata', () => {
  assert.equal(studioMethod(FX), 'record_balance');
});

test('leader return value decodes and matches the studio readable payload', () => {
  const v: any = decodeStudioReturn(FX.consensus_data.leader_receipt[0].result.raw);
  const get = (k: string) => (v instanceof Map ? v.get(k) : v[k]);
  assert.equal(get('chain'), 'base');
  assert.equal(BigInt(get('block')), 65824525n);
});

// ---------------------------------------------------------------- the finality rule

test('ACCEPTED is never signed: the appeal window is open', () => {
  const a = assess({ ...clone(FX), status: 5, statusName: 'ACCEPTED', lifecycle: { state: 'decided', outcome: 'accepted' } }, W, LATER);
  assert.equal(a.state, 'waiting');
  assert.match((a as any).reason, /ACCEPTED is not final/);
});

for (const s of ['PENDING', 'PROPOSING', 'COMMITTING', 'REVEALING', 'APPEAL_COMMITTING', 'APPEAL_REVEALING', 'LEADER_TIMEOUT', 'VALIDATORS_TIMEOUT', 'UNDETERMINED']) {
  test(`${s} waits`, () => {
    const a = assess({ ...clone(FX), statusName: s }, W, LATER);
    assert.equal(a.state, 'waiting');
  });
}

test('numeric status codes are understood (5 = ACCEPTED, 7 = FINALIZED)', () => {
  assert.equal(statusName({ status: 5 }), 'ACCEPTED');
  assert.equal(statusName({ status: 7 }), 'FINALIZED');
});

test('FINALIZED but inside the relayer safety margin waits', () => {
  const a = assess(FX, W, FIN + 2);
  assert.equal(a.state, 'waiting');
  assert.match((a as any).reason, /safety margin/);
  assert.equal(assess(FX, W, FIN + NETWORKS.studionet.safetyMarginSeconds).state, 'final');
});

test('CANCELED, undetermined and error outcomes are refused, never signed', () => {
  assert.equal(assess({ ...clone(FX), statusName: 'CANCELED' }, W, LATER).state, 'refused');
  assert.equal(assess({ ...clone(FX), lifecycle: { state: 'finalized', outcome: 'undetermined' } }, W, LATER).state, 'refused');
  assert.equal(assess({ ...clone(FX), result_name: 'NO_MAJORITY', lifecycle: { state: 'finalized' } }, W, LATER).state, 'refused');
  assert.equal(assess({ ...clone(FX), txExecutionResult: 2, txExecutionResultName: 'FINISHED_WITH_ERROR' }, W, LATER).state, 'refused');
});

test('wrong contract or wrong method is refused', () => {
  assert.equal(assess(FX, { ...W, glContract: '0x0000000000000000000000000000000000000001' }, LATER).state, 'refused');
  assert.equal(assess(FX, { ...W, method: 'judge' }, LATER).state, 'refused');
});

test('a leader receipt that is not a return is refused', () => {
  const tx = clone(FX);
  tx.consensus_data.leader_receipt[0].result.status = 'rollback';
  assert.equal(assess(tx, W, LATER).state, 'refused');
});

// ---------------------------------------------------------------- appeal and overturn (synthetic sequence)

test('appealed then overturned before finality: the relayer waits through it and signs only the final value', async () => {
  const wJ: Watch = { ...W, method: 'judge' };
  const asJudge = (tx: any) => { tx.data.calldata.base64 = Buffer.from(abi.calldata.encode({ method: 'judge', args: ['order-7', 'x'] } as any)).toString('base64'); return tx; };
  const seq = [
    asJudge(studioTx('order-7:approved', { statusName: 'ACCEPTED' })),
    asJudge(studioTx('order-7:approved', { statusName: 'APPEAL_COMMITTING', appealed: true })),
    asJudge(studioTx('order-7:approved', { statusName: 'APPEAL_REVEALING', appealed: true })),
    asJudge(studioTx('order-7:rejected', { statusName: 'ACCEPTED', appealed: true })), // overturned, new window
    asJudge(studioTx('order-7:rejected', { statusName: 'FINALIZED', appealed: true })),
  ];
  let i = 0;
  const reader: GenLayerReader = { getTransaction: async () => seq[Math.min(i++, seq.length - 1)] };
  const states: string[] = [];
  const out = await waitForFinal(reader, wJ, FX.tx_id, { gapMs: 0, log: (a) => states.push(a.status) });
  assert.equal(out.state, 'final');
  if (out.state !== 'final') return;
  assert.equal(out.attestation.resultText, 'order-7:rejected');
  assert.deepEqual(states.slice(0, 3), ['ACCEPTED', 'APPEAL_COMMITTING', 'APPEAL_REVEALING']);
  assert.ok(!states.includes('UNKNOWN'));
});

test('two reads that disagree on a FINALIZED value are refused', async () => {
  const seq = [studioTx('order-7:approved'), studioTx('order-7:rejected')];
  let i = 0;
  const reader: GenLayerReader = { getTransaction: async () => seq[i++] };
  const wJ: Watch = { ...W, method: 'record_balance' };
  const a = await readStable(reader, wJ, FX.tx_id, 0, () => LATER);
  assert.equal(a.state, 'refused');
});

test('a second read that falls back to ACCEPTED (lagging replica) waits', async () => {
  const seq = [clone(FX), { ...clone(FX), statusName: 'ACCEPTED' }];
  let i = 0;
  const reader: GenLayerReader = { getTransaction: async () => seq[i++] };
  const a = await readStable(reader, W, FX.tx_id, 0, () => LATER);
  assert.equal(a.state, 'waiting');
});

// ---------------------------------------------------------------- chain 4221 code path (offline)

const CHAIN_W: Watch = { network: NETWORKS.bradbury, glContract: GLC, method: 'judge', viewMethod: 'get_verdict', viewArgs: ['order-7'] };
const chainTx = (status: number, lastVoteTimestamp = '1796000000') => ({
  txId: FX.tx_id, recipient: GLC, status, statusName: ['', '', '', '', '', 'ACCEPTED', '', 'FINALIZED'][status],
  lifecycle: status === 7 ? { state: 'finalized', outcome: 'accepted' } : { state: 'decided', outcome: 'accepted' },
  resultName: 'MAJORITY_AGREE', txExecutionResult: 1, lastVoteTimestamp,
});

test('chain 4221: finalizedAt = last vote + 1,800 s appeal window; value read from latest-final state', async () => {
  const calls: any[] = [];
  const reader: GenLayerReader = {
    getTransaction: async () => chainTx(7),
    readContract: async (a: any) => { calls.push(a); return 'order-7:approved'; },
  };
  const a = await readOnce(reader, CHAIN_W, FX.tx_id, 1796000000 + 1800 + 120);
  assert.equal(a.state, 'final');
  if (a.state !== 'final') return;
  assert.equal(a.attestation.verdict.finalizedAt, 1796001800n);
  assert.equal(a.attestation.verdict.glChainId, 4221n);
  assert.equal(a.attestation.verdict.method, 'get_verdict');
  assert.equal(calls[0].transactionHashVariant, 'latest-final');
  assert.equal(calls[0].functionName, 'get_verdict');
});

test('chain 4221: ACCEPTED is not read and not signed', async () => {
  let reads = 0;
  const reader: GenLayerReader = { getTransaction: async () => chainTx(5), readContract: async () => { reads++; return 'x'; } };
  const a = await readOnce(reader, CHAIN_W, FX.tx_id, 1796999999);
  assert.equal(a.state, 'waiting');
  assert.equal(reads, 0);
});

test('chain 4221: safety margin of 120 s after the derived finality time', () => {
  assert.equal(assess(chainTx(7), CHAIN_W, 1796001800 + 119, 'order-7:approved').state, 'waiting');
  assert.equal(assess(chainTx(7), CHAIN_W, 1796001800 + 120, 'order-7:approved').state, 'final');
});

test('chain 4221 without a view method is refused (receipts carry no return value)', () => {
  assert.equal(assess(chainTx(7), { ...CHAIN_W, viewMethod: undefined }, 1797000000).state, 'refused');
});

// ---------------------------------------------------------------- encoding and signatures

test('canonical JSON sorts keys and stringifies bigints', () => {
  assert.equal(canonicalJson({ b: 1n, a: [true, null, 'x'] }), '{"a":[true,null,"x"],"b":"1"}');
  assert.equal(canonicalJson(new Map<string, unknown>([['z', 1], ['a', 2]])), '{"a":2,"z":1}');
  assert.equal(canonicalResult('order-7:approved').bytes, toHex(toBytes('order-7:approved')));
});

test('EIP-712 digest matches a hand-built encoding of the Solidity struct', () => {
  const a = makeVerdict({ glChainId: 61999, glContract: GLC, txId: FX.tx_id, method: 'judge', value: 'order-7:approved', finalizedAt: 123 });
  const d = digestOf(a.verdict, DOMAIN);
  assert.equal(d, hashTypedData({ domain: domainOf(DOMAIN), types: VERDICT_TYPES, primaryType: 'Verdict', message: a.verdict }));
  // the same verdict for another inbox or EVM chain has a different digest (no cross-deployment replay)
  assert.notEqual(d, digestOf(a.verdict, { ...DOMAIN, chainId: 8453 }));
  assert.notEqual(d, digestOf(a.verdict, { ...DOMAIN, verifyingContract: '0x0000000000000000000000000000000000000001' }));
});

test('signatures recover to the relayer and are low-s', async () => {
  const acct = privateKeyToAccount(generatePrivateKey());
  const a = makeVerdict({ glChainId: 61999, glContract: GLC, txId: FX.tx_id, method: 'judge', value: 'order-7:approved', finalizedAt: 123 });
  const s = await signAttestation(acct, a, DOMAIN);
  assert.equal(await recoverTypedDataAddress({ domain: domainOf(DOMAIN), types: VERDICT_TYPES, primaryType: 'Verdict', message: a.verdict, signature: s.signature }), acct.address);
  const sHalf = BigInt('0x' + s.signature.slice(66, 130));
  assert.ok(sHalf <= 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0n);
  assert.equal(s.signature.length, 132);
});

test('signing refuses result bytes that do not match the hash', async () => {
  const acct = privateKeyToAccount(generatePrivateKey());
  const a = makeVerdict({ glChainId: 61999, glContract: GLC, txId: FX.tx_id, method: 'judge', value: 'order-7:approved', finalizedAt: 1 });
  await assert.rejects(signAttestation(acct, { ...a, result: toHex(toBytes('order-7:rejected')) }, DOMAIN));
});

// ---------------------------------------------------------------- aggregation (threshold)

async function quorum(n: number, value = 'order-7:approved') {
  const accts = Array.from({ length: n }, () => privateKeyToAccount(generatePrivateKey()));
  const a = makeVerdict({ glChainId: 61999, glContract: GLC, txId: FX.tx_id, method: 'judge', value, finalizedAt: 99 });
  const sigs = await Promise.all(accts.map((x) => signAttestation(x, a, DOMAIN)));
  return { accts, a, sigs };
}

test('aggregate sorts by signer address and meets the threshold', async () => {
  const { accts, sigs } = await quorum(3);
  const out = await aggregate(sigs, accts.map((a) => a.address), 2, DOMAIN);
  assert.equal(out.signatures.length, 3);
  const ord = out.signers.map((s) => BigInt(s));
  assert.ok(ord[0] < ord[1] && ord[1] < ord[2]);
});

test('aggregate refuses below threshold, outsiders and deduplicates repeats', async () => {
  const { accts, sigs } = await quorum(2);
  await assert.rejects(aggregate([sigs[0]], accts.map((a) => a.address), 2, DOMAIN), /only 1 of 2/);
  await assert.rejects(aggregate([sigs[0], sigs[0]], accts.map((a) => a.address), 2, DOMAIN), /only 1 of 2/);
  await assert.rejects(aggregate(sigs, [accts[0].address], 1, DOMAIN), /not in the relayer set/);
});

test('aggregate reports a relayer that signed a different verdict as a conflict', async () => {
  const { accts, sigs } = await quorum(2);
  const odd = privateKeyToAccount(generatePrivateKey());
  const b = makeVerdict({ glChainId: 61999, glContract: GLC, txId: FX.tx_id, method: 'judge', value: 'order-7:rejected', finalizedAt: 99 });
  const bad = await signAttestation(odd, b, DOMAIN);
  const out = await aggregate([...sigs, bad], [...accts, odd].map((a) => a.address), 2, DOMAIN);
  assert.equal(out.conflicts.length, 1);
  assert.equal(out.attestation.resultText, 'order-7:approved');
});

test('a signature whose claimed signer differs from the recovered one is rejected', async () => {
  const { accts, sigs } = await quorum(2);
  const swapped = [{ ...sigs[0], signer: accts[1].address }, sigs[1]];
  await assert.rejects(aggregate(swapped, accts.map((a) => a.address), 2, DOMAIN), /does not recover/);
});
