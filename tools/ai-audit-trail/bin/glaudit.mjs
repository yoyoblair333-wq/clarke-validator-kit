#!/usr/bin/env node
// glaudit: GenLayer AI decision audit trail.
//   glaudit <tx hash | explorer URL> [--net studionet|bradbury|clarke|chain|auto] [--out DIR] [--format json,html,pdf]
//           [--deployer NAME] [--purpose TEXT] [--risk CLASS] [--rpc URL]
//   glaudit --raw tx.json [--code contract.py] [...same options]          offline: from a saved eth_getTransactionByHash answer
//   glaudit verify record.json [--refetch] [--raw tx.json]
//   glaudit sign record.json --reviewer NAME --decision confirmed|overridden|escalated|noted [--role R] [--note N] [--out DIR]
//   glaudit render record.json [--out DIR] [--format html,pdf]
//   glaudit controls                                                        print the control catalogue as Markdown
// Reads only. Studionet: 2 RPC reads per record. Never sends a transaction.
import fs from 'node:fs';
import path from 'node:path';
import { fetchRecord, recordFromStudioRaw, verify, sign, RISK_CLASSES, REVIEW_DECISIONS } from '../src/audit.mjs';
import { renderHtml } from '../src/html.mjs';
import { renderPdf } from '../src/pdf.mjs';
import { CONTROLS, SOURCES } from '../src/mapping.mjs';
import * as A from '../vendor/dash/src/autopsy/core.mjs';

const HELP = fs.readFileSync(new URL(import.meta.url), 'utf8').split('\n').slice(1, 11).map((l) => l.replace(/^\/\/ ?/, '')).join('\n');
function parse(argv) {
  const o = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) { const k = a.slice(2); const nxt = argv[i + 1]; if (nxt == null || nxt.startsWith('--')) o[k] = true; else { o[k] = nxt; i++; } } else o._.push(a);
  }
  return o;
}
const die = (msg, code = 2) => { process.stderr.write(`glaudit: ${msg}\n`); process.exit(code); };

function write(rec, o) {
  const out = o.out || 'out'; fs.mkdirSync(out, { recursive: true });
  const fmts = String(o.format || 'json,html,pdf').split(',').map((s) => s.trim());
  const base = path.join(out, `decision-${rec.source.network}-${rec.subject.txId.slice(0, 12)}`);
  const files = [];
  if (fmts.includes('json')) { fs.writeFileSync(`${base}.json`, `${JSON.stringify(rec, null, 2)}\n`); files.push(`${base}.json`); }
  if (fmts.includes('html')) { fs.writeFileSync(`${base}.html`, renderHtml(rec)); files.push(`${base}.html`); }
  if (fmts.includes('pdf')) { fs.writeFileSync(`${base}.pdf`, renderPdf(rec)); files.push(`${base}.pdf`); }
  return files;
}
function summary(rec, files) {
  const s = rec.compliance.summary;
  return [
    `${rec.outcome.verdict.headline}: ${rec.outcome.verdict.text}`,
    `signals: ${rec.deliberation.signals.map((x) => x.code).join(', ') || 'none'}`,
    `mapping: ${s.evidenced} evidenced, ${s.partial} partial, ${s.gap} gap, ${s.deployer} deployer duty, ${s.context} context-specific`,
    `keep until ${rec.retention.keepUntil}; digest ${rec.integrity.recordDigest}`,
    ...files.map((f) => `wrote ${f}`),
  ].join('\n');
}
const readJson = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch (e) { return die(`cannot read ${f}: ${e.message}`); } };

async function main() {
  const o = parse(process.argv.slice(2));
  const cmd = o._[0];
  if (o.help || o.h || !cmd && !o.raw) { process.stdout.write(`${HELP}\n`); return; }
  const ctx = { deployer: o.deployer || null, purpose: o.purpose || null, risk: o.risk || 'not-assessed', notice: o.notice || null };
  if (ctx.risk && !RISK_CLASSES.includes(ctx.risk)) die(`--risk must be one of ${RISK_CLASSES.join(', ')}`);

  if (cmd === 'controls') {
    const rows = CONTROLS.map((c) => `| ${SOURCES[c.fw].short} | ${c.ref} | ${c.title} | ${c.quote ? `"${c.quote}"` : ''} |`);
    process.stdout.write(`| Framework | Provision | Title | Short quote |\n|---|---|---|---|\n${rows.join('\n')}\n`); return;
  }
  if (cmd === 'verify') {
    const rec = readJson(o._[1] || die('verify needs a record file'));
    let raw = o.raw ? readJson(o.raw) : null;
    if (o.refetch) {
      if (rec.source.network !== 'studionet') die('--refetch re-reads studionet records only; chain records are re-built with glaudit <txId> --net <deployment>');
      raw = await A.fetchStudio(A.createRpc({ url: o.rpc || rec.source.rpc }), rec.subject.txId);
      if (!raw) die('studionet no longer returns this transaction: keep this record, it is now the only copy (Art. 19 / 26(6) retention).', 3);
    }
    const r = verify(rec, { raw });
    process.stdout.write(r.ok ? `OK: digest ${rec.integrity.recordDigest} matches${raw ? '; raw answer re-read and matches rawSha256' : ''}${rec.oversight.reviews.length ? `; ${rec.oversight.reviews.length} review(s) chained` : ''}\n` : `FAILED:\n- ${r.problems.join('\n- ')}\n`);
    process.exit(r.ok ? 0 : 1);
  }
  if (cmd === 'sign') {
    const file = o._[1] || die('sign needs a record file');
    if (!REVIEW_DECISIONS.includes(o.decision)) die(`--decision must be one of ${REVIEW_DECISIONS.join(', ')}`);
    const signed = sign(readJson(file), { reviewer: o.reviewer, role: o.role || null, decision: o.decision, note: o.note || null });
    const files = write(signed, { ...o, out: o.out || path.dirname(file) });
    process.stdout.write(`${summary(signed, files)}\n`); return;
  }
  if (cmd === 'render') {
    const rec = readJson(o._[1] || die('render needs a record file'));
    const v = verify(rec); if (!v.ok) die(`record does not verify: ${v.problems.join('; ')}`, 1);
    const files = write(rec, { ...o, format: o.format || 'html,pdf' });
    process.stdout.write(`${files.map((f) => `wrote ${f}`).join('\n')}\n`); return;
  }
  if (o.raw) {
    const raw = readJson(o.raw); const t = raw && raw.jsonrpc ? raw.result : raw;
    let code = o.code ? fs.readFileSync(o.code, 'utf8') : null;
    if (!code && t?.data?.contract_code) code = Buffer.from(t.data.contract_code, 'base64').toString('utf8');
    const rec = recordFromStudioRaw(t, { code, ...ctx });
    process.stdout.write(`${summary(rec, write(rec, o))}\n`); return;
  }
  const res = await fetchRecord(cmd, { net: o.net || 'auto', rpcUrl: o.rpc || null, ...ctx });
  if (!res) die(`transaction ${cmd} not found on ${o.net || 'studionet, Bradbury or Clarke'}`, 3);
  process.stdout.write(`${summary(res.record, write(res.record, o))}\n`);
}
main().catch((e) => die(e.stack || String(e), 1));
