// Public API: build, sign and verify decision records; fetch them live (studionet) or from chain 4221.
import * as A from '../vendor/dash/src/autopsy/core.mjs';
import * as K from '../vendor/dash/src/contracts/core.mjs';
import { fromStudio, fromChainModel, recordDigest, rawDigest, addMonths, MIN_RETENTION_MONTHS, sha256, canonical } from './record.mjs';
import { evaluate } from './mapping.mjs';

export { canonical, sha256, recordDigest, rawDigest } from './record.mjs';
export const RISK_CLASSES = ['not-assessed', 'high-risk-annex-iii', 'high-risk-annex-i', 'limited-risk-art-50', 'minimal-risk', 'out-of-scope'];

/** Fill context, retention, compliance and the digest. `now` is an ISO string (tests pin it). */
export function finish(core, { now = new Date().toISOString(), deployer = null, purpose = null, risk = 'not-assessed', notice = null } = {}) {
  if (!RISK_CLASSES.includes(risk)) throw new Error(`risk must be one of ${RISK_CLASSES.join(', ')}`);
  const rec = { ...core, generatedAt: now, context: { deployer, intendedPurpose: purpose, riskClassification: risk, affectedPersonsNotice: notice } };
  rec.source = { ...rec.source, readAt: rec.source.readAt || now };
  rec.retention = { ...rec.retention, keepUntil: addMonths(now, MIN_RETENTION_MONTHS) };
  rec.compliance = evaluate(rec);
  rec.integrity = { ...rec.integrity, recordDigest: null };
  rec.integrity.recordDigest = recordDigest(rec);
  return rec;
}

/** Offline: raw studionet transaction (+ source) -> finished record. */
export function recordFromStudioRaw(raw, { code = null, ...opts } = {}) {
  if (!raw || typeof raw !== 'object' || !(raw.hash || raw.tx_id)) throw new Error('Not a studionet transaction object (no hash / tx_id).');
  return finish(fromStudio(raw, { code, readAt: opts.readAt ?? null }), opts);
}
/** Offline: autopsy model from analyzeChain/autopsyChain -> finished record. */
export function recordFromChainModel(model, { code = null, ...opts } = {}) { return finish(fromChainModel(model, { code, readAt: opts.readAt ?? null }), opts); }

/**
 * Live read. studionet: eth_getTransactionByHash + gen_getContractCode (2 reads, paced by createRpc).
 * Chain 4221: autopsyChain (record + bounded event scan + block headers). Returns { record, raw, code }.
 */
export async function fetchRecord(hash, { net = 'studionet', rpcUrl = null, fetchImpl, ...opts } = {}) {
  const p = A.parseInput(hash); if (p.error) throw new Error(p.error);
  const order = A.lookupOrder(net === 'auto' ? (p.net || 'auto') : net);
  for (const n of order) {
    if (n === 'studionet') {
      const rpc = A.createRpc({ url: rpcUrl || A.STUDIO_RPC, ...(fetchImpl ? { fetchImpl } : {}) });
      const raw = await A.fetchStudio(rpc, p.hash);
      if (!raw) continue;
      const deploy = !!raw?.data?.contract_code || raw?.type === 1;
      const code = deploy ? (raw.data?.contract_code ? Buffer.from(raw.data.contract_code, 'base64').toString('utf8') : null) : await A.fetchStudioCode(rpc, raw.to_address);
      const record = recordFromStudioRaw(raw, { code, ...opts });
      record.source.rpc = rpcUrl || A.STUDIO_RPC;
      record.integrity.recordDigest = recordDigest(record);
      return { record, raw, code };
    }
  }
  const chainDeps = order.filter((n) => n !== 'studionet');
  if (chainDeps.length) {
    const rpc = A.createRpc({ url: rpcUrl || A.DEFAULT_RPC, ...(fetchImpl ? { fetchImpl } : {}) });
    const m = await A.autopsyChain(rpc, p.hash, chainDeps);
    if (m) {
      let code = null;
      if (m.contract && m.kind === 'call') { try { code = K.decodeCodeB64(await rpc.call('gen_getContractCode', [{ address: m.contract }])); } catch { code = null; } }
      return { record: recordFromChainModel(m, { code, ...opts }), raw: null, code, model: m };
    }
  }
  return null;
}

export const REVIEW_DECISIONS = ['confirmed', 'overridden', 'escalated', 'noted'];
/**
 * Human oversight hook: append a review and re-seal. The previous digest is kept so a chain of reviews can be
 * checked; editing an earlier review breaks verify().
 */
export function sign(rec, { reviewer, role = null, decision, note = null, at = new Date().toISOString() }) {
  if (!reviewer) throw new Error('reviewer is required');
  if (!REVIEW_DECISIONS.includes(decision)) throw new Error(`decision must be one of ${REVIEW_DECISIONS.join(', ')}`);
  const check = verify(rec); if (!check.ok) throw new Error(`refusing to sign a record that does not verify: ${check.problems.join('; ')}`);
  const out = JSON.parse(JSON.stringify(rec));
  out.oversight.reviews.push({ reviewer, role, decision, note, at, signsDigest: rec.integrity.recordDigest });
  out.compliance = evaluate(out);
  out.integrity.previousDigest = rec.integrity.recordDigest;
  out.integrity.recordDigest = recordDigest(out);
  return out;
}

/** Recompute the digest and check each review signs the digest that came before it. Optional raw: re-check rawSha256. */
export function verify(rec, { raw = null } = {}) {
  const problems = [];
  if (!rec?.integrity?.recordDigest) problems.push('no recordDigest');
  else if (recordDigest(rec) !== rec.integrity.recordDigest) problems.push('recordDigest does not match the content (the record was changed after sealing)');
  const reviews = rec?.oversight?.reviews || [];
  if (reviews.length && rec.integrity.previousDigest !== reviews[reviews.length - 1].signsDigest) problems.push('the last review does not sign the previous digest');
  if (raw) { const d = rawDigest(raw); if (d !== rec.source?.rawSha256) problems.push(`raw digest differs: record ${rec.source?.rawSha256}, re-read ${d}`); }
  return { ok: problems.length === 0, problems };
}
