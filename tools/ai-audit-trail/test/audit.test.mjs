// Tests for the AI decision audit trail. Run: npm test (node --test; no network).
// Studionet: 19 real transactions recorded in full from https://studio.genlayer.com/api by scripts/capture-fixtures.mjs
// (test/fixtures/studionet.json.gz). Every expected value below was read by hand from those raw answers or from the
// documents named next to it. Chain 4221: the RPC is not reachable from the build machine, so the Bradbury/Clarke case is a
// SYNTHETIC node (same construction as clarke-network-dashboard test/autopsy.test.mjs) driven through the vendored autopsyChain.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import zlib from 'node:zlib';
import { createHash } from 'node:crypto';
import Ajv2020 from 'ajv/dist/2020.js';
import addFormats from 'ajv-formats';
import { encodeEventTopics, encodeAbiParameters, encodeFunctionResult, decodeFunctionData, toHex, pad, parseEther } from 'viem';
import { abi as GLABI } from 'genlayer-js';
import { testnetBradbury, testnetClarke } from 'genlayer-js/chains';
import * as A from '../vendor/dash/src/autopsy/core.mjs';
import * as K from '../vendor/dash/src/contracts/core.mjs';
import { recordFromStudioRaw, recordFromChainModel, fetchRecord, sign, verify, finish } from '../src/audit.mjs';
import { rawDigest, recordDigest, sourceTargets, addMonths, canonical, fromStudio } from '../src/record.mjs';
import { CONTROLS, RECOMMENDATIONS, SOURCES } from '../src/mapping.mjs';
import { renderHtml } from '../src/html.mjs';
import { renderPdf, wrap, pdfText } from '../src/pdf.mjs';

const here = (p) => new URL(p, import.meta.url);
const FX = JSON.parse(zlib.gunzipSync(fs.readFileSync(here('./fixtures/studionet.json.gz'))));
const NOW = '2026-12-04T12:00:00.000Z';
const sha = (b) => createHash('sha256').update(b).digest('hex');
const codeFor = (t) => (t.data?.contract_code ? Buffer.from(t.data.contract_code, 'base64').toString('utf8') : FX.codes[t.to_address] ? Buffer.from(FX.codes[t.to_address], 'base64').toString('utf8') : null);
const build = (h, opts = {}) => { const t = FX.txs[h]; return recordFromStudioRaw(t, { code: codeFor(t), now: NOW, ...opts }); };
const ajv = new Ajv2020({ allErrors: true, strict: false }); addFormats(ajv);
const validate = ajv.compile(JSON.parse(fs.readFileSync(here('../schema/audit-record.schema.json'), 'utf8')));
const schemaOk = (rec) => { const ok = validate(rec); assert.ok(ok, JSON.stringify(validate.errors?.slice(0, 5), null, 1)); };

const TX = {
  stalled: '0x2318af5be292cb88d6f9f29011a427fec6512f476a2fffef051980948061ed36',
  accepted: '0x6f3f7153ac8cece18840429357b47081c7d34f172f8126d446ee19ca01c86f64',
  rotated: '0x34c4586cd46a96482b3a3a4dd19c90bdc2d8fe782423990fb86dc30dce3303c2',
  overturned: '0xe748d7d39bfe2b74e508ea7efffae6c1f69661ad35cda677c7d92e1abf0219f9',
  upheld: '0xc30c2a95e14230bf5b48d96c744eb929cb7e9a23a2084bee837c05156a40395d',
  rescued: '0x327471189473e4bf4d562b488914a115da953ca22568f876c188830135d8071c',
  timeout: '0x5967ee9d933c3f4ee5b9e0cbfd9a81b4bb62e893a23191a342e4ba45b2d823cd',
  rollback: '0x22565a583d58ad94e9dfebe77ad9bddde9e5df80101dbec8a8a7c978f20bf202',
  raDeploy: '0x9c0b3c8fd4ee5a78f9051ecff7459e7141a9d234bb8ce9e9b6c419ddcbef8f80',
  raDissent: '0x62ce271037aace34e6a1fccf1638a5307df5e28ff3a15f359c40cdf5d86a6f6b',
  raControl: '0x87b6017d71580a26dbb3eb97825afa07b04e4d95f9491e9332da2763d97f4086',
};

// ------------------------------------------------------------------------------------------------
test('vendored Transaction Autopsy core is unchanged (hashes in vendor/VENDORED.md)', () => {
  const md = fs.readFileSync(here('../vendor/VENDORED.md'), 'utf8');
  const rows = [...md.matchAll(/\| `(src\/\w+\/core\.mjs)` \| `([0-9a-f]{64})` \|/g)];
  assert.equal(rows.length, 6);
  for (const [, f, h] of rows) assert.equal(sha(fs.readFileSync(here(`../vendor/dash/${f}`))), h, f);
});

test('fixtures: 19 full studionet answers, none missing, 6 contract sources', () => {
  assert.equal(Object.keys(FX.txs).length, 19); assert.equal(FX.missing.length, 0); assert.equal(Object.keys(FX.codes).length, 6);
  for (const t of Object.values(FX.txs)) assert.ok(t.consensus_history && t.hash);
});

test('every captured transaction becomes a schema-valid, self-verifying record', () => {
  for (const h of Object.keys(FX.txs)) {
    const r = build(h);
    schemaOk(r);
    assert.equal(r['@id'], `urn:genlayer:studionet:tx:${h}`);
    assert.ok(verify(r).ok, h);
    assert.equal(r.integrity.recordDigest, recordDigest(r));
    assert.equal(r.source.rawSha256, rawDigest(FX.txs[h]));
    assert.equal(canonical(build(h)), canonical(r), 'deterministic for a pinned time');
  }
});

test('verdicts come from the vendored autopsy rules (same codes the Autopsy page shows)', () => {
  const want = { stalled: 'STALLED_FREE_TEXT', accepted: 'ACCEPTED', rotated: 'ROTATED_THEN_ACCEPTED', overturned: 'APPEAL_OVERTURNED', upheld: 'APPEAL_KEPT', rescued: 'APPEAL_OVERTURNED', timeout: 'LEADER_TIMEOUT', rollback: 'AGREED_ON_ERROR' };
  for (const [k, v] of Object.entries(want)) assert.equal(build(TX[k]).outcome.verdict.code, v, k);
});

test('ReleaseAttest attest("node","v0.6.1"): the two dissenting validators, their models and the block they rejected', () => {
  // contracts/release-attest/docs/LIVE_EVIDENCE.md: "3 agree, 2 disagree". Raw: validator_results[1] (0xE74a…) and [3]
  // (0x88E1…) vote disagree with nondet_disagree = 1; every result field equals the leader's.
  const r = build(TX.raDissent);
  const [round] = r.deliberation.rounds;
  assert.equal(r.deliberation.rounds.length, 1); assert.equal(round.votes.length, 5);
  const dis = round.votes.filter((v) => v.vote === 'disagree');
  assert.deepEqual(dis.map((v) => v.address), ['0xe74a9088ad4d6dbf3c8cabcc0b91072d2a8c8afa', '0x88e148da14d45c5a5dd2db25e776ebcbce0df539']);
  assert.deepEqual(dis.map((v) => v.nondetDisagreeBlock), [1, 1]);
  assert.deepEqual(dis.map((v) => v.modelsBilled[0]), ['policy:prd-gemini-3.5-flash-lite', 'policy:prd-gpt-oss-120b']);
  assert.ok(round.votes.every((v) => v.resultMatchesLeader === true && v.stateHashMatchesLeader === true), 'same result bytes: they disagreed inside block 1, not on the result');
  assert.equal(round.leader.modelsBilled[0], 'policy:prd-gemini-3.5-flash-lite');
  assert.deepEqual(r.deliberation.signals.map((s) => s.code), ['DISSENT', 'NONDET_DISAGREE']);
  assert.match(r.deliberation.signals[1].text, /nondet_disagree = 1/);
  assert.deepEqual(r.subject.args, ['node', 'v0.6.1']); assert.equal(r.subject.method, 'attest');
  assert.equal(r.oversight.appealWindowSeconds, 30); // latestDecision: appealDeadline 1796352160 - materializedAt 1796352130
  assert.equal(r.outcome.timestamps.finalized, '2026-12-04T02:46:55.111Z');
  const m = r.compliance.mappings.find((x) => x.id === 'AIA-12-2a');
  assert.equal(m.status, 'evidenced'); assert.match(m.note, /DISSENT/);
});

test('evidence hashes are SHA-256 of the exact receipt bytes (recomputed independently from the raw answer)', () => {
  for (const h of Object.keys(FX.txs)) {
    const t = FX.txs[h]; const r = build(h);
    for (const e of r.evidence.items) {
      const L = t.consensus_history.consensus_results[e.round].leader_result.find((x) => x.mode === 'leader');
      const b64 = e.kind === 'leader-result' ? L.result : L.eq_outputs[String(e.block)];
      assert.equal(e.sha256, sha(Buffer.from(b64, 'base64')), `${h} ${e.id}`);
      assert.equal(e.bytes, Buffer.from(b64, 'base64').length);
    }
  }
  const ra = build(TX.raDissent).evidence.items;
  assert.deepEqual(ra.map((e) => e.id), ['r0-eq0', 'r0-eq1', 'r0-result']);
});

test('deploy record: deployed code hash = source hash = contracts/release-attest file (LIVE_EVIDENCE 53f8583d…)', () => {
  const r = build(TX.raDeploy);
  assert.equal(r.subject.kind, 'deploy'); assert.equal(r.subject.method, '__init__');
  assert.equal(r.subject.contractCodeSha256, '53f8583dad597e362223aeafce6a0034163ed67bb703bab51fcfd5902d793f9f');
  assert.equal(r.system.contractSourceSha256, r.subject.contractCodeSha256);
  const local = here('../../../contracts/release-attest/contracts/release_attest.py');
  if (fs.existsSync(local)) assert.equal(sha(fs.readFileSync(local)), r.subject.contractCodeSha256);
});

test('declared web targets and AI calls are read from the ReleaseAttest source', () => {
  const src = codeFor(FX.txs[TX.raDissent]);
  const s = sourceTargets(src);
  assert.ok(s.webCalls.some((c) => /gl\.nondet\.web\.get\(url/.test(c.code)));
  assert.ok(s.aiCalls.some((c) => /exec_prompt/.test(c.code)));
  const hosts = new Set(s.urls.map((u) => new URL(u.url.replace(/\{[^}]*\}/g, 'x')).host));
  for (const h of ['api.github.com', 'hub.docker.com', 'storage.googleapis.com']) assert.ok(hosts.has(h), h);
  assert.ok(s.urls.some((u) => u.template), 'f-string URLs are kept as templates');
  const r = build(TX.raDissent);
  assert.ok(r.evidence.sources.filter((x) => x.provenance === 'contract-source').length >= 3);
  assert.equal(r.system.equivalence.methodName, 'attest'); assert.equal(r.system.equivalence.usesWeb, true); assert.equal(r.system.equivalence.usesLLM, true);
});

test('raw digest ignores only current_timestamp (proved stable across two live reads ten minutes apart)', () => {
  const t = FX.txs[TX.accepted];
  assert.equal(rawDigest({ ...t, current_timestamp: '1' }), rawDigest({ ...t, current_timestamp: '2' }));
  assert.notEqual(rawDigest({ ...t, status: 'ACCEPTED' }), rawDigest(t));
});

test('tampering breaks verify; signing chains reviews; signing a tampered record is refused', () => {
  const r = build(TX.rotated);
  const bad = JSON.parse(JSON.stringify(r)); bad.outcome.verdict.headline = 'Accepted in round 1';
  assert.equal(verify(bad).ok, false); assert.match(verify(bad).problems[0], /changed after sealing/);
  assert.throws(() => sign(bad, { reviewer: 'A', decision: 'confirmed' }), /does not verify/);
  assert.equal(r.compliance.mappings.find((m) => m.id === 'AIA-26-2').status, 'deployer');
  const s1 = sign(r, { reviewer: 'Dana Reviewer', role: 'Compliance officer', decision: 'escalated', note: 'two rotations', at: '2026-12-05T09:00:00.000Z' });
  schemaOk(s1); assert.ok(verify(s1).ok);
  assert.equal(s1.integrity.previousDigest, r.integrity.recordDigest); assert.equal(s1.oversight.reviews[0].signsDigest, r.integrity.recordDigest);
  assert.equal(s1.compliance.mappings.find((m) => m.id === 'AIA-26-2').status, 'evidenced');
  const s2 = sign(s1, { reviewer: 'Lee Lead', decision: 'confirmed', at: '2026-12-05T10:00:00.000Z' });
  assert.ok(verify(s2).ok); assert.equal(s2.oversight.reviews.length, 2); assert.equal(s2.oversight.reviews[1].signsDigest, s1.integrity.recordDigest);
  const forged = JSON.parse(JSON.stringify(s2)); forged.oversight.reviews[0].decision = 'confirmed'; forged.integrity.recordDigest = recordDigest(forged);
  assert.equal(verify(forged).ok, true, 'a re-sealed forgery verifies on its own...');
  assert.notEqual(forged.integrity.recordDigest, s2.integrity.recordDigest, '...but its digest no longer matches the one filed');
  assert.throws(() => sign(r, { reviewer: 'x', decision: 'maybe' }), /decision must be/);
});

test('verify --raw: a re-read raw answer is compared with rawSha256', () => {
  const r = build(TX.upheld);
  assert.ok(verify(r, { raw: { ...FX.txs[TX.upheld], current_timestamp: '9' } }).ok);
  assert.equal(verify(r, { raw: { ...FX.txs[TX.upheld], status: 'CANCELED' } }).ok, false);
});

test('retention: keep-until is generation date + 6 months (Art. 19(1), 26(6)), month ends clamp', () => {
  assert.equal(build(TX.accepted).retention.keepUntil, '2027-06-04');
  assert.equal(addMonths('2026-08-31T00:00:00Z', 6), '2027-02-28');
  assert.equal(addMonths('2027-08-31T00:00:00Z', 6), '2028-02-29');
});

test('control catalogue: official sources, short quotes, no ISO text, unique ids, every status explained', () => {
  const urls = new Set(Object.values(SOURCES).map((s) => s.url));
  assert.equal(new Set(CONTROLS.map((c) => c.id)).size, CONTROLS.length);
  for (const c of CONTROLS) {
    assert.ok(urls.has(SOURCES[c.fw].url));
    if (c.quote) assert.ok(c.quote.length <= 140 && c.quote.split(' ').length <= 20, c.id);
    if (c.fw === 'iso') assert.equal(c.quote, null, 'no ISO text');
  }
  assert.ok(CONTROLS.some((c) => c.ref === 'Art. 12(1)') && CONTROLS.some((c) => c.ref === 'Art. 13(1)') && CONTROLS.some((c) => c.ref === 'Art. 14(4)(e)') && CONTROLS.some((c) => c.ref === 'Art. 26(6)'));
  assert.equal(new Set(RECOMMENDATIONS.map((r) => r.id)).size, RECOMMENDATIONS.length);
  for (const h of Object.keys(FX.txs)) {
    const r = build(h);
    for (const m of r.compliance.mappings) { assert.ok(m.note.length > 10, m.id); assert.ok(m.fields.length, m.id); }
    const s = r.compliance.summary; assert.equal(s.evidenced + s.partial + s.gap + s.deployer + s.context, CONTROLS.length);
    for (const rec of [...r.compliance.recommendations.genlayer, ...r.compliance.recommendations.deployer]) for (const id of rec.closes) assert.ok(CONTROLS.some((c) => c.id === id));
  }
});

test('mapping reacts to the record: leader-only, no source, deployer context', () => {
  const t = { ...FX.txs[TX.accepted], leader_only: true };
  const r = recordFromStudioRaw(t, { code: null, now: NOW, deployer: 'Acme', purpose: 'Price check', risk: 'minimal-risk' });
  assert.ok(r.deliberation.signals.some((s) => s.code === 'LEADER_ONLY'));
  assert.equal(r.system.contractSourceAvailable, false); assert.equal(r.system.equivalence, null);
  assert.ok(r.gaps.some((g) => /source could not be read/.test(g)));
  assert.equal(r.context.riskClassification, 'minimal-risk'); assert.equal(r.context.deployer, 'Acme');
  assert.throws(() => recordFromStudioRaw(FX.txs[TX.accepted], { now: NOW, risk: 'spicy' }), /risk must be/);
});

test('model substitution: configured primary vs model actually billed (ReleaseAttest v0.6.0, validator 0x6dc6…)', () => {
  // Raw: node_config.primary_model.model = "policy:prd-gpt-6.1-sol", execution_stats.llm.tokens key ".../openai/gpt-6.1-sol".
  const r = build('0x3c3a4081b020ff062657d4e4a2ee05102580eeca29d71dfa168d27ff0dd18c1e');
  const v = r.deliberation.rounds[0].votes.find((x) => x.address === '0x6dc61b906f74f44612c5545b0b79486133b3556d');
  assert.equal(v.model, 'policy:prd-gpt-6.1-sol'); assert.deepEqual(v.modelsBilled, ['openai/gpt-6.1-sol']);
  const s = r.deliberation.signals.find((x) => x.code === 'MODEL_SUBSTITUTED'); assert.ok(s); assert.match(s.text, /policy:prd-gpt-6\.1-sol -> openai\/gpt-6\.1-sol/);
  assert.ok(r.system.modelsObserved.includes('openai/gpt-6.1-sol'));
});

test('appeal and timeout records: appeals, panels and signals', () => {
  const o = build(TX.overturned);
  assert.equal(o.deliberation.appeals.length, 1); assert.equal(o.deliberation.appeals[0].outcome, 'overturned');
  assert.ok(o.deliberation.signals.some((s) => s.code === 'APPEAL'));
  assert.ok(!o.deliberation.signals.some((s) => s.code === 'ROTATION'), 'a re-proposal after an appeal is not a rotation');
  const t = build(TX.timeout);
  assert.deepEqual(t.deliberation.signals.map((s) => s.code), ['LEADER_TIMEOUT']);
  const st = build(TX.stalled);
  assert.ok(st.deliberation.signals.some((s) => s.code === 'NO_AGREEMENT'));
  assert.equal(st.deliberation.rounds.length, 4);
});

test('HTML report: self-contained, escaped, every provision and the disclaimer present', () => {
  const r = build(TX.raDissent);
  const html = renderHtml(r);
  assert.match(html, /^<!DOCTYPE html>/); assert.ok(!/<script/i.test(html)); assert.ok(!/<link\b|\bsrc=|@import/i.test(html), 'no external assets');
  assert.ok(html.includes('Not legal advice')); assert.ok(html.includes(r.integrity.recordDigest));
  for (const m of r.compliance.mappings) assert.ok(html.includes(m.ref.replace(/&/g, '&amp;')), m.ref);
  const evil = JSON.parse(JSON.stringify(r)); evil.outcome.verdict.headline = '<img src=x onerror=alert(1)>';
  assert.ok(!renderHtml(evil).includes('<img src=x'));
});

test('PDF: valid structure (xref offsets), deterministic bytes, several pages, page footers', () => {
  const r = build(TX.overturned);
  const a = renderPdf(r); const b = renderPdf(r);
  assert.ok(a.equals(b), 'byte-for-byte deterministic');
  const s = a.toString('latin1');
  assert.ok(s.startsWith('%PDF-1.4')); assert.ok(s.trimEnd().endsWith('%%EOF'));
  const startxref = Number(s.match(/startxref\n(\d+)/)[1]); assert.equal(s.slice(startxref, startxref + 4), 'xref');
  const offs = [...s.slice(startxref).matchAll(/^(\d{10}) 00000 n $/gm)].map((m) => Number(m[1]));
  offs.forEach((o, i) => assert.equal(s.slice(o, o + `${i + 1} 0 obj`.length), `${i + 1} 0 obj`));
  const pages = Number(s.match(/\/Count (\d+)/)[1]); assert.ok(pages >= 4, `pages ${pages}`);
  assert.ok(s.includes(`(Page ${pages} of ${pages}) Tj`)); assert.ok(s.includes('Not legal advice'));
  assert.equal(pdfText('a … b → c × d'), 'a ... b -> c x d');
  assert.ok(wrap('x'.repeat(300), 'M', 8, 100).length > 1, 'long hashes are broken across lines');
});

// ------------------------------------------------------------------------------------------------
// Live-read code path with a fake transport (no network): exactly two studionet reads.
test('fetchRecord(studionet): eth_getTransactionByHash + gen_getContractCode, then a record', async () => {
  const calls = [];
  const fetchImpl = async (url, init) => { const q = JSON.parse(init.body); calls.push(q.method); const result = q.method === 'eth_getTransactionByHash' ? FX.txs[q.params[0]] ?? null : q.method === 'gen_getContractCode' ? FX.codes[q.params[0]] : null; return { status: 200, json: async () => ({ jsonrpc: '2.0', id: q.id, result }) }; };
  const res = await fetchRecord(`https://explorer-studio.genlayer.com/tx/${TX.raDissent}`, { net: 'auto', fetchImpl, now: NOW });
  assert.deepEqual(calls, ['eth_getTransactionByHash', 'gen_getContractCode']);
  assert.equal(res.record.subject.txId, TX.raDissent); schemaOk(res.record); assert.ok(verify(res.record).ok);
  assert.equal(res.record.system.contractSourceSha256, '53f8583dad597e362223aeafce6a0034163ed67bb703bab51fcfd5902d793f9f');
});

// ------------------------------------------------------------------------------------------------
// Chain 4221, offline (synthetic node; construction follows clarke-network-dashboard test/autopsy.test.mjs)
const MAIN_ABI = testnetBradbury.consensusMainContract.abi;
const evAbi = (name) => MAIN_ABI.find((i) => i.type === 'event' && i.name === name);
const addr = (s) => `0x${s.toLowerCase().padStart(40, 'b2')}`;
const TXC = pad('0xa11ce', { size: 32, dir: 'right' }).toLowerCase();
const L1 = addr('1ead01'); const L2 = addr('1ead02'); const AP = addr('a99e11');
const V = Array.from({ length: 13 }, (_, k) => addr(`0a1${k.toString(16)}`));
const C = addr('c0ffee'); const SENDER = addr('5e0d'); const O = 800000; const TS0 = 1796000000; const tsOf = (b) => TS0 + (b - O) * 5;
const MAINS = { bradbury: testnetBradbury.consensusMainContract.address.toLowerCase(), clarke: testnetClarke.consensusMainContract.address.toLowerCase() };
let li = 0;
function rawLog(name, args, block) {
  const item = evAbi(name); const indexed = Object.fromEntries(item.inputs.filter((i) => i.indexed).map((i) => [i.name, args[i.name]]));
  const plainIn = item.inputs.filter((i) => !i.indexed);
  return { address: MAINS.clarke, topics: encodeEventTopics({ abi: [item], eventName: name, args: indexed }), data: plainIn.length ? encodeAbiParameters(plainIn, plainIn.map((i) => args[i.name])) : '0x', blockNumber: toHex(block), logIndex: toHex(li++), transactionHash: pad(toHex(block * 100 + li), { size: 32 }), blockTimestamp: toHex(tsOf(block)) };
}
function scenario() {
  li = 0; const logs = []; const E = (n, a, b) => logs.push(rawLog(n, { txId: TXC, ...a }, b));
  E('NewTransaction', { recipient: C, activator: V[12] }, O + 1000);
  E('TransactionActivated', { leader: L1 }, O + 1001);
  const c0 = [L1, V[0], V[1], V[2], V[3]];
  E('TransactionReceiptProposed', { validators: c0 }, O + 1002);
  c0.forEach((v, k) => E('VoteCommitted', { validator: v, isLastVote: k === 4 }, O + 1003));
  [[L1, 1], [V[0], 1], [V[1], 1], [V[2], 4], [V[3], 1]].forEach(([v, vt], k) => E('VoteRevealed', { validator: v, voteType: vt, isLastVote: k === 4, result: k === 4 ? 1 : 0 }, O + 1004));
  E('TransactionAccepted', {}, O + 1004);
  const panel = V.slice(4, 11);
  E('AppealStarted', { appellant: AP, bond: parseEther('7'), validators: panel }, O + 1010);
  panel.forEach((v, k) => E('VoteCommitted', { validator: v, isLastVote: k === 6 }, O + 1011));
  panel.forEach((v, k) => E('VoteRevealed', { validator: v, voteType: k === 0 ? 1 : 4, isLastVote: k === 6, result: k === 6 ? 2 : 0 }, O + 1012));
  E('TransactionActivated', { leader: L2 }, O + 1013);
  const c2 = [L2, V[0], V[1], V[4], V[5]];
  E('TransactionReceiptProposed', { validators: c2 }, O + 1014);
  c2.forEach((v, k) => E('VoteRevealed', { validator: v, voteType: 1, isLastVote: k === 4, result: k === 4 ? 1 : 0 }, O + 1016));
  E('TransactionAccepted', {}, O + 1016);
  E('TransactionFinalized', {}, O + 1500);
  return logs;
}
const callData = (method, args = []) => GLABI.transactions.serialize([GLABI.calldata.encode(GLABI.calldata.makeCalldataObject(method, args, undefined)), false]);
function light({ sender = SENDER, recipient = C, status = 7, result = 1, created, method = 'decide' }) {
  return encodeFunctionResult({ abi: K.ABI.rounds, functionName: 'getStoredTransactionDataLight', result: {
    observedAt: 0n, sender, recipient, initialRotations: 2n, txSlot: 0n, createdTimestamp: BigInt(created), lastVoteTimestamp: BigInt(created + 20), randomSeed: pad('0x01', { size: 32 }),
    result, txExecutionHash: pad('0x02', { size: 32 }), txCalldata: method ? callData(method, ['x']) : '0x', eqBlocksOutputs: '0x', messages: [], queueType: 0, queuePosition: 0n, activator: V[12], lastLeader: L2,
    status, txId: TXC, readStateBlockRange: { activationBlock: BigInt(O + 1001), processingBlock: 0n, proposalBlock: 0n }, numOfRounds: 3n,
    lastRound: { round: 2n, leaderIndex: 0n, votesCommitted: 5n, votesRevealed: 5n, appealBond: 0n, rotationsLeft: 0n, result, validatorsCount: 5n }, consumedValidatorsCount: 0n } });
}
const SRC = 'class C(gl.Contract):\n    @gl.public.write\n    def decide(self, x):\n        page = gl.nondet.web.get("https://example.org/policy")\n        self.v = gl.eq_principle.prompt_comparative(lambda: gl.nondet.exec_prompt(x), principle="same decision")\n';
function fakeChain() {
  const logs = scenario(); const head = O + 5000; const calls = [];
  const AM = { bradbury: addr('a3a301'), clarke: addr('a3a302') }; const BR = { bradbury: addr('b1601'), clarke: addr('b1602') };
  const DATA = { [K.DEPLOYMENTS.bradbury.data]: 'bradbury', [K.DEPLOYMENTS.clarke.data]: 'clarke' };
  const ZERO = '0x0000000000000000000000000000000000000000';
  const answer = (method, params) => {
    calls.push(method);
    switch (method) {
      case 'eth_blockNumber': return toHex(head);
      case 'eth_getBlockByNumber': { const b = parseInt(params[0], 16); return { number: params[0], timestamp: toHex(tsOf(b)) }; }
      case 'eth_call': {
        const to = params[0].to.toLowerCase();
        if (DATA[to]) return encodeFunctionResult({ abi: K.ABI.data, functionName: 'addressManager', result: AM[DATA[to]] });
        const amDep = Object.keys(AM).find((k) => AM[k] === to); if (amDep) return encodeFunctionResult({ abi: K.ABI.am, functionName: 'getAddress', result: BR[amDep] });
        const brDep = Object.keys(BR).find((k) => BR[k] === to);
        if (brDep) { const id = decodeFunctionData({ abi: K.ABI.rounds, data: params[0].data }).args[0].toLowerCase(); return brDep === 'clarke' && id === TXC ? light({ created: tsOf(O + 1000) }) : light({ sender: ZERO, recipient: ZERO, status: 0, result: 0, created: 0, method: null }); }
        throw Object.assign(new Error('execution reverted'), { code: 3 });
      }
      case 'eth_getTransactionReceipt': return null;
      case 'eth_getLogs': { const f = params[0]; const from = parseInt(f.fromBlock, 16); const to = parseInt(f.toBlock, 16); const addrs = [].concat(f.address).map((x) => x.toLowerCase()); const [t0, t1] = f.topics; return logs.filter((l) => { const b = parseInt(l.blockNumber, 16); return b >= from && b <= to && addrs.includes(l.address) && (!t0 || t0.includes(l.topics[0])) && (!t1 || t1.includes(l.topics[1])); }); }
      case 'gen_getContractCode': return K.encodeCodeB64(SRC);
      default: throw new Error(`unexpected ${method}`);
    }
  };
  const fetchImpl = async (url, init) => { const q = JSON.parse(init.body); let body; try { body = { jsonrpc: '2.0', id: q.id, result: answer(q.method, q.params) }; } catch (e) { body = { jsonrpc: '2.0', id: q.id, error: { code: e.code ?? -32000, message: e.message } }; } return { status: 200, json: async () => body }; };
  return { fetchImpl, calls, rpc: A.createRpc({ url: 'https://rpc.test', fetchImpl, sleep: async () => {} }) };
}

test('chain 4221 (offline, synthetic Clarke node): autopsyChain model -> schema-valid record with honest gaps', async () => {
  const node = fakeChain();
  const m = await A.autopsyChain(node.rpc, TXC, ['clarke']);
  assert.equal(m.net, 'clarke');
  const r = recordFromChainModel(m, { code: SRC, now: NOW });
  schemaOk(r); assert.ok(verify(r).ok);
  assert.equal(r.source.network, 'clarke'); assert.equal(r.source.chainId, 4221); assert.equal(r.source.rawSha256, null);
  assert.deepEqual(r.deliberation.rounds.map((x) => x.kind), ['first', 'appeal', 'reproposal']);
  assert.deepEqual(r.deliberation.rounds[0].votes.map((v) => v.vote), ['agree', 'agree', 'agree', 'disagree', 'agree']);
  assert.equal(r.deliberation.rounds[0].startedAt, new Date(tsOf(O + 1002) * 1000).toISOString());
  assert.equal(r.outcome.verdict.code, 'APPEAL_OVERTURNED');
  assert.equal(r.evidence.items.length, 0);
  assert.deepEqual(r.evidence.sources.map((s) => s.url), ['https://example.org/policy']);
  assert.ok(r.gaps.some((g) => /Chain 4221 events carry votes but not leader outputs/.test(g)));
  assert.equal(r.compliance.mappings.find((x) => x.id === 'AIA-12-2c').status, 'partial');
  assert.equal(r.compliance.mappings.find((x) => x.id === 'NIST-GV-6.1').status, 'gap');
  assert.ok(r.deliberation.signals.some((s) => s.code === 'APPEAL'));
  renderPdf(r); renderHtml(r);
});

test('fetchRecord(clarke) runs the vendored chain lookup end to end on the synthetic node', async () => {
  const node = fakeChain();
  const res = await fetchRecord(TXC, { net: 'clarke', fetchImpl: node.fetchImpl, now: NOW, rpcUrl: 'https://rpc.test' });
  assert.ok(res); assert.equal(res.record.subject.method, 'decide'); assert.equal(res.record.system.equivalence.method[0], 'comparative');
  assert.ok(node.calls.includes('eth_getLogs')); assert.ok(!node.calls.some((c) => /send|sign/i.test(c)), 'reads only');
});

test('finish() refuses unknown risk classes and records deployer context', () => {
  const core = fromStudio(FX.txs[TX.raControl], { code: codeFor(FX.txs[TX.raControl]) });
  const r = finish(core, { now: NOW, risk: 'high-risk-annex-iii', deployer: 'Validator operator', purpose: 'Decide whether to upgrade' });
  assert.equal(r.context.riskClassification, 'high-risk-annex-iii'); schemaOk(r);
  assert.throws(() => finish(core, { now: NOW, risk: 'nope' }));
});
