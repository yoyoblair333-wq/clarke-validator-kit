// AI decision audit trail: one GenLayer transaction -> one decision record (JSON-LD), with hashes a reviewer can re-check.
//
// What is reused, not rewritten:
//   * Transaction Autopsy core (clarke-network-dashboard src/autopsy/core.mjs, vendored unchanged in vendor/dash/, see
//     vendor/VENDORED.md): analyzeStudio() / analyzeChain() give the rounds, votes, appeals, outcome, timestamps and the
//     plain-English verdict; decodeCalldata() / decodeResult() / plain() decode GenVM calldata and receipt results
//     (the same rules as integrations/genlayer-mcp src/studio.ts decodeStudioCalldata / decodeStudioResult / plain);
//     principlesFrom() reads the equivalence principle from the contract source; autopsyStudio()/autopsyChain() do the
//     paced reads.
//   * This file adds only what an audit record needs and the autopsy does not keep: per-node receipt hashes (result,
//     each equivalence output, contract state hash), the model each node actually billed tokens to, where each output
//     agrees with the leader's, web targets declared in the source, stable digests, retention and review hooks.
import { createHash } from 'node:crypto';
import * as A from '../vendor/dash/src/autopsy/core.mjs';
import * as K from '../vendor/dash/src/contracts/core.mjs';

export const SCHEMA_VERSION = '1.0.0';
export const TOOL = { name: 'genlayer-ai-audit-trail', version: '1.0.0', home: 'https://github.com/yoyoblair333-wq/clarke-validator-kit/tree/main/tools/ai-audit-trail' };
export const SCHEMA_URL = `${TOOL.home}/schema/audit-record.schema.json`;
export const CONTEXT_URL = `${TOOL.home}/schema/context.jsonld`;
export const AUTOPSY_CORE = { repo: 'https://github.com/yoyoblair333-wq/clarke-network-dashboard', path: 'src/autopsy/core.mjs', commit: 'da2296ceb2a8a5ff250a7f02b68132397bc41438', version: A.VERSION };
export const DISCLAIMER = 'This record is a technical mapping of what a GenLayer transaction exposes onto record-keeping, transparency and oversight provisions. It is not legal advice and it does not establish that any system or deployer complies with any law or standard. Whether Regulation (EU) 2024/1689 applies, and in which risk class, depends on the deployer\'s use case and must be assessed by the deployer with qualified counsel.';
/** Raw-record fields that change on every read; they are left out of the raw digest so a re-fetch gives the same hash. */
export const VOLATILE_RAW_FIELDS = ['current_timestamp'];
export const MIN_RETENTION_MONTHS = 6; // Regulation (EU) 2024/1689 Art. 19(1) and Art. 26(6): "at least six months" unless other law says otherwise

// ------------------------------------------------------------------------------------------------
// Hashing
// ------------------------------------------------------------------------------------------------
/** Canonical JSON: object keys sorted at every level, no whitespace. Used for every digest in the record. */
export function canonical(v) {
  if (v === null || typeof v !== 'object') return JSON.stringify(v);
  if (Array.isArray(v)) return `[${v.map(canonical).join(',')}]`;
  return `{${Object.keys(v).filter((k) => v[k] !== undefined).sort().map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`).join(',')}}`;
}
export const sha256 = (x) => createHash('sha256').update(typeof x === 'string' ? Buffer.from(x, 'utf8') : Buffer.from(x)).digest('hex');
const b64 = (s) => { try { return Buffer.from(String(s), 'base64'); } catch { return Buffer.alloc(0); } };
const sha256b64 = (s) => (s ? sha256(b64(s)) : null);
/** Digest of a raw studionet transaction, without the fields listed in VOLATILE_RAW_FIELDS. */
export function rawDigest(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const c = { ...raw }; for (const k of VOLATILE_RAW_FIELDS) delete c[k];
  return sha256(canonical(c));
}
/** Digest of a record: canonical JSON of everything except integrity.recordDigest. */
export function recordDigest(rec) {
  const c = JSON.parse(JSON.stringify(rec));
  if (c.integrity) delete c.integrity.recordDigest;
  return sha256(canonical(c));
}

// ------------------------------------------------------------------------------------------------
// Small helpers
// ------------------------------------------------------------------------------------------------
const lc = (s) => (s ? String(s).toLowerCase() : null);
const num = (x) => { if (x == null || x === '') return null; const n = Number(x); return Number.isFinite(n) ? n : null; };
export const iso = (sec) => (sec == null || !Number.isFinite(Number(sec)) ? null : new Date(Math.round(Number(sec) * 1000)).toISOString());
const clip = (s, n = 280) => { if (s == null) return null; const t = String(s); return t.length > n ? `${t.slice(0, n - 1)}…` : t; };
const URL_RE = /https?:\/\/[^\s"'<>`)\]}\\,]+/g;
export const urlsIn = (s) => [...new Set(String(s ?? '').match(URL_RE) || [])].map((u) => u.replace(/[.;:]+$/, ''));
const uniq = (a) => [...new Set(a)];

/** Model label actually billed for an execution: execution_stats.llm.tokens keys look like "node-<address>/<model>". */
export function tokensOf(execStats) {
  const t = execStats?.llm?.tokens; if (!t || typeof t !== 'object') return [];
  return Object.entries(t).map(([k, v]) => ({ model: k.includes('/') ? k.slice(k.indexOf('/') + 1) : k, input: num(v?.input), output: num(v?.output), total: num(v?.total) }));
}

// ------------------------------------------------------------------------------------------------
// Contract source: declared web targets and AI calls
// ------------------------------------------------------------------------------------------------
const WEB_CALL = /(gl\.nondet\.web\.(get|render|post|request|delete|head|patch|put)|gl\.get_webpage|web\.render|web\.get)\s*\(/;
const AI_CALL = /(exec_prompt|prompt_comparative|prompt_non_comparative|gl\.nondet\.exec_prompt)\s*\(/;
/**
 * URLs the source can fetch: every http(s) string literal (f-strings are kept as templates, e.g.
 * "https://api.github.com/repos/{repo}/releases"), plus the lines that call the web API. These are DECLARED targets read
 * from code: the receipt does not list the URLs a validator actually requested (see limits in the README).
 */
export function sourceTargets(src) {
  const s = String(src || ''); if (!s) return { webCalls: [], aiCalls: [], urls: [] };
  const lines = s.split('\n'); const webCalls = []; const aiCalls = []; const urls = [];
  lines.forEach((line, i) => {
    const t = line.trim(); if (t.startsWith('#')) return;
    if (WEB_CALL.test(line)) webCalls.push({ line: i + 1, code: clip(t, 160) });
    if (AI_CALL.test(line)) aiCalls.push({ line: i + 1, code: clip(t, 160) });
    for (const m of line.matchAll(/(f?)(["'])(https?:\/\/[^"'\s]+)\2/g)) urls.push({ url: m[3], template: !!m[1] && /\{[^}]*\}/.test(m[3]), line: i + 1 });
  });
  const seen = new Set(); const dedup = urls.filter((u) => (seen.has(u.url) ? false : (seen.add(u.url), true)));
  return { webCalls, aiCalls, urls: dedup };
}

// ------------------------------------------------------------------------------------------------
// Studionet
// ------------------------------------------------------------------------------------------------
function nodeLabels(nc) {
  const p = nc?.primary_model || null; const s = nc?.secondary_model || null;
  return { address: lc(nc?.address), model: p?.model ?? nc?.model ?? null, provider: p?.provider ?? nc?.provider ?? null, fallbackModel: s?.model ?? null, fallbackProvider: s?.provider ?? null, stake: num(nc?.stake) };
}
function receiptFacts(x) {
  const g = x?.genvm_result && typeof x.genvm_result === 'object' ? x.genvm_result : {};
  const eq = x?.eq_outputs && typeof x.eq_outputs === 'object' ? x.eq_outputs : {};
  return {
    resultSha256: sha256b64(x?.result), resultStatus: A.decodeResult(x?.result).status,
    eqOutputSha256: Object.fromEntries(Object.entries(eq).sort(([a], [b]) => Number(a) - Number(b)).map(([k, v]) => [k, sha256b64(v)])),
    contractStateHash: x?.contract_state_hash || null,
    executionResult: x?.execution_result || null, errorCode: g.error_code || null,
    durationMs: num(x?.processing_time), tokens: tokensOf(x?.execution_stats),
    nondetDisagree: x?.nondet_disagree ?? null,
  };
}

/** One raw studionet transaction (+ contract source) -> the audit record core (before compliance mapping). */
export function fromStudio(raw, { code = null, rpc = A.STUDIO_RPC, readAt = null } = {}) {
  const m = A.analyzeStudio(raw, { code });
  const ch = raw?.consensus_history || {};
  const rawRounds = ch.consensus_results || [];
  const evidence = []; const rounds = [];
  m.rounds.forEach((r, i) => {
    const rr = rawRounds[i] || {};
    const L = (rr.leader_result || []).find((x) => x?.mode === 'leader') || null;
    const LV = (rr.leader_result || []).find((x) => x?.mode === 'validator') || null;
    const nodes = [...(LV ? [LV] : []), ...(rr.validator_results || [])];
    const leaderFacts = L ? receiptFacts(L) : null;
    if (L) {
      const eq = L.eq_outputs && typeof L.eq_outputs === 'object' ? L.eq_outputs : {};
      for (const [k, v] of Object.entries(eq).sort(([a], [b]) => Number(a) - Number(b))) {
        const d = A.decodeResult(v); const bytes = b64(v);
        evidence.push({ id: `r${i}-eq${k}`, round: i, kind: 'equivalence-output', block: Number(k), producedBy: lc(L.node_config?.address), status: d.status, sha256: sha256(bytes), bytes: bytes.length, preview: clip(d.text, 400), urls: urlsIn(d.text) });
      }
      const out = A.decodeResult(L.result);
      evidence.push({ id: `r${i}-result`, round: i, kind: 'leader-result', block: null, producedBy: lc(L.node_config?.address), status: out.status, sha256: sha256b64(L.result), bytes: b64(L.result).length, preview: clip(out.text, 400), urls: urlsIn(out.text) });
    }
    const votes = r.votes.map((v, k) => {
      const x = nodes[k] || {}; const f = receiptFacts(x); const lab = nodeLabels(x.node_config);
      const same = (a, b) => (a == null || b == null ? null : a === b);
      return {
        address: v.addr || lab.address, role: v.self ? 'leader-as-validator' : 'validator', vote: v.vote,
        stoppedEarly: !!v.cancelled, note: v.note || null,
        model: lab.model, provider: lab.provider, fallbackModel: lab.fallbackModel, modelsBilled: f.tokens.map((t) => t.model),
        tokens: f.tokens.reduce((s, t) => s + (t.total || 0), 0) || null,
        executionResult: f.executionResult, errorCode: f.errorCode, durationMs: f.durationMs,
        resultSha256: f.resultSha256, resultMatchesLeader: leaderFacts && !v.cancelled ? same(f.resultSha256, leaderFacts.resultSha256) : null,
        stateHashMatchesLeader: leaderFacts && !v.cancelled ? same(f.contractStateHash, leaderFacts.contractStateHash) : null,
        nondetDisagreeBlock: f.nondetDisagree,
      };
    });
    const lf = leaderFacts; const ll = L ? nodeLabels(L.node_config) : null;
    rounds.push({
      index: i, label: r.label, kind: r.kind, appeal: r.appeal, outcome: r.outcome.text, decision: r.decision,
      startedAt: iso(r.times.start), decidedAt: iso(r.times.decided), committee: r.seats,
      leader: L ? { address: ll.address, model: ll.model, provider: ll.provider, fallbackModel: ll.fallbackModel, modelsBilled: lf.tokens.map((t) => t.model), tokens: lf.tokens.reduce((s, t) => s + (t.total || 0), 0) || null, executionResult: lf.executionResult, errorCode: lf.errorCode, durationMs: lf.durationMs, resultStatus: lf.resultStatus, resultSha256: lf.resultSha256, eqOutputSha256: lf.eqOutputSha256, contractStateHash: lf.contractStateHash } : null,
      votes, tally: r.tally,
    });
  });

  const deploy = m.kind === 'deploy';
  const callArgs = deploy ? m.ctorArgs : m.args;
  const kw = deploy ? null : A.decodeCalldata(raw?.data?.calldata).kwargs;
  const src = sourceTargets(code);
  const inputUrls = urlsIn(JSON.stringify(callArgs ?? '') + JSON.stringify(kw ?? ''));
  const ch2 = ch.latestDecision || {};
  return assemble({
    m, net: 'studionet', chainId: A.STUDIO_CHAIN_ID, rpc, readAt,
    rawDigestHex: rawDigest(raw),
    subject: {
      txId: m.id, kind: m.kind, contract: m.contract, sender: m.sender, method: deploy ? '__init__' : m.method, args: callArgs ?? null, kwargs: kw,
      calldataSha256: sha256b64(raw?.data?.calldata), contractCodeSha256: deploy && raw?.data?.contract_code ? sha256b64(raw.data.contract_code) : null,
      leaderOnly: !!raw?.leader_only, executionMode: raw?.execution_mode || null,
    },
    code, src, inputUrls, evidence, rounds,
    times: { submitted: iso(m.times.created), firstDecision: iso(m.times.firstDecision), decided: iso(m.times.decided), appealDeadline: iso(m.times.appealDeadline), finalized: iso(m.times.finalized) },
    appealWindowSeconds: num(ch2.appealDeadline) != null && num(ch2.materializedAt) != null ? num(ch2.appealDeadline) - num(ch2.materializedAt) : null,
    resultName: raw?.result_name ?? null,
    finalStateHash: (() => { for (let i = rounds.length - 1; i >= 0; i--) if (rounds[i].leader?.contractStateHash) return rounds[i].leader.contractStateHash; return null; })(),
    initialValidators: num(raw?.num_of_initial_validators), rotationsAllowed: num(raw?.config_rotation_rounds),
  });
}

// ------------------------------------------------------------------------------------------------
// Chain 4221 (Bradbury / Clarke): from an autopsy model built by analyzeChain / autopsyChain
// ------------------------------------------------------------------------------------------------
export function fromChainModel(m, { code = null, rpc = A.DEFAULT_RPC, readAt = null } = {}) {
  const rounds = m.rounds.map((r) => ({
    index: r.index, label: r.label || (r.result != null ? A.RESULT_NAME[r.result] || `result ${r.result}` : null), kind: r.kind, appeal: r.kind === 'appeal', outcome: r.outcome?.text || null, decision: r.result != null ? A.RESULT_NAME[r.result] || String(r.result) : null,
    startedAt: null, decidedAt: null, startBlock: r.b ?? null, closeBlock: r.closeB ?? null, committee: r.seats,
    leader: r.leader ? { address: lc(r.leader), model: null, provider: null, fallbackModel: null, modelsBilled: [], tokens: null, executionResult: null, errorCode: null, durationMs: null, resultStatus: null, resultSha256: null, eqOutputSha256: {}, contractStateHash: null } : null,
    votes: r.votes.map((v) => ({ address: lc(v.addr), role: v.addr === r.leader ? 'leader-as-validator' : 'validator', vote: v.vote, stoppedEarly: false, note: null, model: null, provider: null, fallbackModel: null, modelsBilled: [], tokens: null, executionResult: null, errorCode: null, durationMs: null, resultSha256: null, resultMatchesLeader: null, stateHashMatchesLeader: null, nondetDisagreeBlock: null, block: v.b })),
    tally: r.tally,
  }));
  const ts = (b) => { const s = m.steps?.find((x) => x.block === b && x.t != null); return s ? iso(s.t) : null; };
  rounds.forEach((r) => { r.startedAt = r.startBlock != null ? ts(r.startBlock) : null; r.decidedAt = r.closeBlock != null ? ts(r.closeBlock) : null; });
  const src = sourceTargets(code);
  return assemble({
    m, net: m.net, chainId: A.CHAIN_ID, rpc, readAt, rawDigestHex: null,
    subject: { txId: m.id, evmHash: m.evmHash || null, kind: m.kind, contract: m.contract, sender: m.sender, method: m.method, args: null, kwargs: null, calldataSha256: null, contractCodeSha256: null, leaderOnly: !!m.leaderOnly, executionMode: null },
    code, src, inputUrls: [], evidence: [], rounds,
    times: { submitted: iso(m.times.created), firstDecision: iso(m.times.firstDecision), decided: iso(m.times.decided), appealDeadline: null, finalized: iso(m.times.finalized) },
    blocks: m.blocks || null, appealWindowSeconds: null, resultName: m.resultName || null, finalStateHash: null, initialValidators: null, rotationsAllowed: null,
    extraGaps: ['Chain 4221 events carry votes but not leader outputs, model labels or equivalence outputs, so the evidence section is empty for this record.'],
  });
}

// ------------------------------------------------------------------------------------------------
// Shared assembly
// ------------------------------------------------------------------------------------------------
function signals(rounds, m, subject) {
  const s = [];
  const rot = rounds.filter((r) => r.kind === 'rotation').length;
  const dis = rounds.reduce((n, r) => n + (r.tally?.disagree || 0), 0);
  const tmo = rounds.reduce((n, r) => n + (r.tally?.timeout || 0), 0);
  if (dis) s.push({ code: 'DISSENT', text: `${dis} validator vote${dis === 1 ? '' : 's'} disagreed with a proposed result.` });
  if (rot) s.push({ code: 'ROTATION', text: `The leader was rotated ${rot} time${rot === 1 ? '' : 's'} before the final decision.` });
  if ((m.appeals || []).length) s.push({ code: 'APPEAL', text: `${m.appeals.length} appeal${m.appeals.length === 1 ? ' was' : 's were'} filed.` });
  if (tmo) s.push({ code: 'TIMEOUT', text: `${tmo} validator seat${tmo === 1 ? '' : 's'} timed out.` });
  if (m.outcome === 'leader_timeout') s.push({ code: 'LEADER_TIMEOUT', text: 'The leader produced no result in time.' });
  if (m.outcome === 'undetermined') s.push({ code: 'NO_AGREEMENT', text: 'No result reached a majority.' });
  if (subject.leaderOnly) s.push({ code: 'LEADER_ONLY', text: 'Sent in leader-only mode: no independent re-execution.' });
  const fo = m.finalOutput?.status; if (fo && fo !== 'return' && m.outcome !== 'leader_timeout') s.push({ code: 'CONTRACT_STOPPED', text: `The agreed execution ended with "${fo}".` });
  const div = rounds.some((r) => r.votes.some((v) => v.resultMatchesLeader === false && v.vote === 'agree'));
  if (div) s.push({ code: 'AGREE_DIFFERENT_OUTPUT', text: 'At least one validator voted agree while its own result bytes differed from the leader\'s (allowed by non-strict equivalence).' });
  const fb = rounds.flatMap((r) => [r.leader, ...r.votes]).filter((v) => v && v.model && v.modelsBilled?.length && !v.modelsBilled.includes(v.model));
  if (fb.length) s.push({ code: 'MODEL_SUBSTITUTED', text: `${fb.length} execution${fb.length === 1 ? '' : 's'} billed a different model than the node's configured primary (${fb.map((v) => `${v.model} -> ${v.modelsBilled.join(', ')}`).join('; ')}).` });
  const nd = rounds.flatMap((r) => r.votes.filter((v) => v.nondetDisagreeBlock != null));
  if (nd.length) { const blocks = uniq(nd.map((v) => v.nondetDisagreeBlock)).sort(); s.push({ code: 'NONDET_DISAGREE', text: `${nd.length} validator${nd.length === 1 ? '' : 's'} reported a failed check inside a non-deterministic block (Studio field nondet_disagree = ${blocks.join(', ')}).` }); }
  return s;
}

function assemble(p) {
  const { m } = p;
  const models = uniq(p.rounds.flatMap((r) => [r.leader?.model, ...(r.leader?.modelsBilled || []), ...r.votes.flatMap((v) => [v.model, ...(v.modelsBilled || [])])]).filter(Boolean)).sort();
  const providers = uniq(p.rounds.flatMap((r) => [r.leader?.provider, ...r.votes.map((v) => v.provider)]).filter(Boolean)).sort();
  const P = m.principles;
  const declared = p.src.urls.map((u) => ({ url: u.url, template: u.template, provenance: 'contract-source', line: u.line }));
  const inUrls = p.inputUrls.map((u) => ({ url: u, template: false, provenance: 'call-input', line: null }));
  const outUrls = uniq(p.evidence.flatMap((e) => e.urls)).map((u) => ({ url: u, template: false, provenance: 'agreed-output', line: null }));
  const counted = (t) => (t ? (t.agree || 0) + (t.disagree || 0) + (t.timeout || 0) + (t.other || 0) : 0);
  const last = [...p.rounds].reverse().find((r) => !r.appeal) || p.rounds[p.rounds.length - 1] || null;
  const rec = {
    '@context': CONTEXT_URL,
    '@type': 'AIDecisionRecord',
    '@id': `urn:genlayer:${p.net}:tx:${p.subject.txId}`,
    schema: SCHEMA_URL, schemaVersion: SCHEMA_VERSION,
    generatedAt: null,
    generator: { ...TOOL, autopsyCore: AUTOPSY_CORE },
    disclaimer: DISCLAIMER,
    source: {
      network: p.net, chainId: p.chainId, rpc: p.rpc,
      reads: p.net === 'studionet' ? ['eth_getTransactionByHash', ...(p.code ? ['gen_getContractCode'] : [])] : ['getStoredTransactionDataLight (eth_call)', 'ConsensusMain logs (eth_getLogs)', 'eth_getBlockByNumber', ...(p.code ? ['gen_getContractCode'] : [])],
      readAt: p.readAt, rawSha256: p.rawDigestHex, rawDigestExcludes: p.rawDigestHex ? VOLATILE_RAW_FIELDS : [], blocks: p.blocks || null,
    },
    context: { deployer: null, intendedPurpose: null, riskClassification: 'not-assessed', affectedPersonsNotice: null },
    subject: { ...p.subject, inputUrls: p.inputUrls },
    system: {
      contractSourceAvailable: !!p.code, contractSourceSha256: p.code ? sha256(p.code) : null,
      equivalence: P ? { contract: P.contract, method: P.method, methodName: P.methodName, usesLLM: !!(P.llm || p.src.aiCalls.length), usesWeb: !!(P.web || p.src.webCalls.length), usesNote: 'principle tags follow the code reachable from the method (Autopsy reachableSource, 3 call levels); LLM/web flags cover the whole contract source' } : null,
      aiCalls: p.src.aiCalls, webCalls: p.src.webCalls,
      modelsObserved: models, providersObserved: providers,
      committee: { initialValidators: p.initialValidators, rotationsAllowed: p.rotationsAllowed },
    },
    evidence: { items: p.evidence, sources: [...declared, ...inUrls, ...outUrls], note: 'Hashes are SHA-256 of the exact bytes in the receipt (equivalence outputs and results as GenVM encodes them). Source URLs are what the contract code declares, the call input contains or the agreed output mentions; the receipt does not log the HTTP requests validators made, nor the bytes they fetched.' },
    deliberation: { rounds: p.rounds, appeals: (m.appeals || []).map((a) => ({ round: a.round, kind: a.kind, outcome: a.outcome, decisionBefore: a.before || null, appellant: a.appellant || null, panel: a.panel ?? null, tally: a.tally || null, bondBaseUnits: a.bond != null ? String(a.bond) : null, at: iso(a.at) })), signals: [] },
    outcome: {
      status: m.status, outcome: m.outcome, final: !!m.final, resultName: p.resultName,
      verdict: { code: m.verdict.code, headline: m.verdict.headline, text: m.verdict.text },
      output: m.finalOutput ? { status: m.finalOutput.status, value: m.finalOutput.value ?? null, text: clip(m.finalOutput.text, 2000) } : null,
      contractStateHash: p.finalStateHash,
      agreement: last ? { round: last.index, agree: last.tally?.agree || 0, counted: counted(last.tally), stoppedEarly: last.tally?.idle || 0, committee: last.committee } : null,
      timestamps: p.times,
    },
    oversight: {
      appealWindowSeconds: p.appealWindowSeconds, appealsFiled: (m.appeals || []).length,
      leaderOnly: !!p.subject.leaderOnly,
      protocolInterventions: ['appeal within the appeal window (bonded; any address)', 'leader rotation on rejection', 'cancellation before acceptance'],
      reviews: [],
    },
    retention: { minimumMonths: MIN_RETENTION_MONTHS, keepUntil: null, basis: 'Regulation (EU) 2024/1689 Art. 19(1) (providers) and Art. 26(6) (deployers): logs kept for at least six months unless other Union or national law provides otherwise.', networkPersistence: p.net === 'studionet' ? 'Studionet is a development network; its records are not guaranteed to persist. This record is the retention copy.' : 'Chain 4221 events are on a public testnet; testnets can be reset. This record is the retention copy.' },
    compliance: null,
    gaps: [...(m.gaps || []), ...(p.extraGaps || [])],
    integrity: { algorithm: 'SHA-256 over canonical JSON (keys sorted, no whitespace), excluding integrity.recordDigest', recordDigest: null, previousDigest: null },
  };
  rec.deliberation.signals = signals(p.rounds, m, p.subject);
  return rec;
}

/** Months later, same day (clamped), as an ISO date string. */
export function addMonths(isoStr, months) {
  const d = new Date(isoStr); const day = d.getUTCDate(); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + months);
  const dim = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate(); d.setUTCDate(Math.min(day, dim));
  return d.toISOString().slice(0, 10);
}
