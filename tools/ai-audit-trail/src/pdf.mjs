// Print-ready PDF of the decision record, written directly (no browser, no dependency): A4, the 14 standard PDF fonts,
// wrapped text, tables with repeated headers, "page i of n" footers carrying the record digest. Output is byte-for-byte
// deterministic for a given record (CreationDate = record.generatedAt), so the PDF itself can be hashed and filed.
const HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584];
const HELVB = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584];
const FONTS = { R: { name: 'Helvetica', w: HELV }, B: { name: 'Helvetica-Bold', w: HELVB }, M: { name: 'Courier', w: null } };
const PAGE = { w: 595.28, h: 841.89, ml: 48, mr: 48, mt: 54, mb: 58 };
const INK = '0.114 0.141 0.2'; const MUTE = '0.365 0.4 0.463'; const ACCENT = '0.141 0.231 0.42';
const STATUS_RGB = { evidenced: '0.122 0.478 0.302', partial: '0.604 0.357 0', gap: '0.702 0.149 0.118', deployer: '0.141 0.231 0.42', context: '0.365 0.4 0.463' };
const STATUS = { evidenced: 'Evidenced', partial: 'Partial', gap: 'Gap', deployer: 'Deployer duty', context: 'Context' };

/** To the PDF's single-byte (WinAnsi/Latin-1) range: typographic characters become ASCII, the rest '?'. */
export function pdfText(s) {
  return String(s ?? '').replace(/…/g, '...').replace(/[→⇒]/g, '->').replace(/×/g, 'x').replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[—–−]/g, '-').replace(/≥/g, '>=').replace(/≤/g, '<=').replace(/·/g, '|').replace(/ /g, ' ').replace(/[\r\t]/g, ' ').replace(/[^\n\x20-\x7e\xa1-\xff]/g, '?');
}
const width = (s, f, size) => { const W = FONTS[f].w; let t = 0; for (const ch of s) { const c = ch.charCodeAt(0); t += W ? (c >= 32 && c <= 126 ? W[c - 32] : 556) : 600; } return (t * size) / 1000; };
const escPdf = (s) => s.replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)');
/** Greedy word wrap; words longer than the line (hashes, URLs) are split by characters. */
export function wrap(text, f, size, maxW) {
  const out = [];
  for (const para of pdfText(text).split('\n')) {
    let line = '';
    for (const word of para.split(' ')) {
      let w = word;
      while (width(w, f, size) > maxW) { let k = w.length; while (k > 1 && width(w.slice(0, k), f, size) > maxW) k--; if (line) { out.push(line); line = ''; } out.push(w.slice(0, k)); w = w.slice(k); }
      const cand = line ? `${line} ${w}` : w;
      if (width(cand, f, size) <= maxW) line = cand; else { out.push(line); line = w; }
    }
    out.push(line);
  }
  return out;
}

class Doc {
  constructor(footer) { this.pages = []; this.footer = footer; this.newPage(); }
  newPage() { this.ops = []; this.pages.push(this.ops); this.y = PAGE.h - PAGE.mt; }
  get cw() { return PAGE.w - PAGE.ml - PAGE.mr; }
  ensure(h) { if (this.y - h < PAGE.mb) { this.newPage(); return true; } return false; }
  text(x, y, s, f = 'R', size = 10, rgb = INK) { this.ops.push(`BT ${rgb} rg /F${f} ${size} Tf ${x.toFixed(2)} ${y.toFixed(2)} Td (${escPdf(pdfText(s))}) Tj ET`); }
  rect(x, y, w, h, rgb) { this.ops.push(`${rgb} rg ${x.toFixed(2)} ${y.toFixed(2)} ${w.toFixed(2)} ${h.toFixed(2)} re f`); }
  hline(y, rgb = '0.85 0.87 0.89', lw = 0.5) { this.ops.push(`${rgb} RG ${lw} w ${PAGE.ml} ${y.toFixed(2)} m ${(PAGE.w - PAGE.mr).toFixed(2)} ${y.toFixed(2)} l S`); }
  para(s, { f = 'R', size = 9.5, rgb = INK, gap = 4, indent = 0, lh = 1.32 } = {}) {
    for (const line of wrap(s, f, size, this.cw - indent)) { this.ensure(size * lh); this.y -= size * lh; this.text(PAGE.ml + indent, this.y, line, f, size, rgb); }
    this.y -= gap;
  }
  h1(s) { this.ensure(40); this.y -= 22; this.text(PAGE.ml, this.y, s, 'B', 20, ACCENT); this.y -= 8; }
  h2(s) { this.ensure(60); this.y -= 18; this.text(PAGE.ml, this.y, s, 'B', 13, ACCENT); this.y -= 5; this.hline(this.y, ACCENT, 0.8); this.y -= 6; }
  h3(s) { this.ensure(36); this.y -= 8; this.para(s, { f: 'B', size: 10.5, gap: 2 }); }
  kv(rows, labelW = 150) {
    for (const [k, v, f = 'R'] of rows) {
      const lines = wrap(v ?? '-', f, f === 'M' ? 8.2 : 9.3, this.cw - labelW);
      const lh = 12.2; this.ensure(lh * Math.min(lines.length, 3));
      this.text(PAGE.ml, this.y - lh + 2, k, 'R', 9, MUTE);
      lines.forEach((ln, i) => { if (i) this.ensure(lh); this.y -= lh; this.text(PAGE.ml + labelW, this.y + 2, ln, f, f === 'M' ? 8.2 : 9.3); });
      this.y -= 2.5;
    }
    this.y -= 3;
  }
  /** cols: [{h, w (fraction), f}] ; rows: arrays of strings or {t, rgb, f} */
  table(cols, rows, { size = 8, head = true } = {}) {
    const W = cols.map((c) => c.w * this.cw); const pad = 3; const lh = size * 1.28;
    const drawHead = () => { const hh = lh + pad * 2; this.ensure(hh + lh * 2); this.rect(PAGE.ml, this.y - hh, this.cw, hh, '0.95 0.96 0.97'); let x = PAGE.ml; cols.forEach((c, i) => { this.text(x + pad, this.y - pad - size, c.h, 'B', size); x += W[i]; }); this.y -= hh; };
    if (head) drawHead();
    for (const row of rows) {
      const cells = row.map((c, i) => { const o = typeof c === 'object' && c !== null ? c : { t: c }; const f = o.f || cols[i].f || 'R'; return { ...o, f, lines: wrap(o.t ?? '', f, f === 'M' ? size - 0.6 : size, W[i] - pad * 2) }; });
      const h = Math.max(...cells.map((c) => c.lines.length)) * lh + pad * 2;
      if (this.ensure(Math.min(h, 400))) { if (head) drawHead(); }
      let x = PAGE.ml;
      cells.forEach((c, i) => { c.lines.forEach((ln, k) => { this.text(x + pad, this.y - pad - size - k * lh + 1, ln, c.f, c.f === 'M' ? size - 0.6 : size, c.rgb || INK); }); x += W[i]; });
      this.y -= h; this.hline(this.y);
    }
    this.y -= 6;
  }
  build({ title, author, created, subject }) {
    const n = this.pages.length;
    this.pages.forEach((ops, i) => { ops.push(`BT ${MUTE} rg /FR 7.5 Tf ${PAGE.ml} 30 Td (${escPdf(pdfText(this.footer))}) Tj ET`); const p = `Page ${i + 1} of ${n}`; ops.push(`BT ${MUTE} rg /FR 7.5 Tf ${(PAGE.w - PAGE.mr - width(p, 'R', 7.5)).toFixed(2)} 30 Td (${p}) Tj ET`); });
    const objs = []; const add = (s) => { objs.push(s); return objs.length; };
    const fontIds = {}; for (const [k, v] of Object.entries(FONTS)) fontIds[k] = add(`<< /Type /Font /Subtype /Type1 /BaseFont /${v.name} /Encoding /WinAnsiEncoding >>`);
    const res = `<< /Font << ${Object.entries(fontIds).map(([k, id]) => `/F${k} ${id} 0 R`).join(' ')} >> >>`;
    const pagesId = objs.length + 1 + n * 2 + 0; // placeholder computed below
    const pageIds = []; const contentIds = [];
    for (const ops of this.pages) { const body = ops.join('\n'); contentIds.push(add(`<< /Length ${Buffer.byteLength(body, 'latin1')} >>\nstream\n${body}\nendstream`)); pageIds.push(add(null)); }
    const pagesObj = add(`<< /Type /Pages /Kids [${pageIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${n} >>`);
    pageIds.forEach((id, i) => { objs[id - 1] = `<< /Type /Page /Parent ${pagesObj} 0 R /MediaBox [0 0 ${PAGE.w} ${PAGE.h}] /Resources ${res} /Contents ${contentIds[i]} 0 R >>`; });
    void pagesId;
    const d = new Date(created || 0); const pad2 = (x) => String(x).padStart(2, '0');
    const pdfDate = `D:${d.getUTCFullYear()}${pad2(d.getUTCMonth() + 1)}${pad2(d.getUTCDate())}${pad2(d.getUTCHours())}${pad2(d.getUTCMinutes())}${pad2(d.getUTCSeconds())}Z`;
    const info = add(`<< /Title (${escPdf(pdfText(title))}) /Author (${escPdf(pdfText(author))}) /Subject (${escPdf(pdfText(subject))}) /Producer (genlayer-ai-audit-trail) /CreationDate (${pdfDate}) >>`);
    const catalog = add(`<< /Type /Catalog /Pages ${pagesObj} 0 R >>`);
    let out = '%PDF-1.4\n%\xe2\xe3\xcf\xd3\n'; const offs = [];
    objs.forEach((o, i) => { offs.push(Buffer.byteLength(out, 'latin1')); out += `${i + 1} 0 obj\n${o}\nendobj\n`; });
    const xref = Buffer.byteLength(out, 'latin1');
    out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n${offs.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}`;
    out += `trailer\n<< /Size ${objs.length + 1} /Root ${catalog} 0 R /Info ${info} 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
    return Buffer.from(out, 'latin1');
  }
}

const sh = (a) => (a && a.length > 14 ? `${a.slice(0, 8)}...${a.slice(-4)}` : a || '-');
const ms = (x) => (x == null ? '-' : x >= 1000 ? `${(x / 1000).toFixed(1)} s` : `${x} ms`);

export function renderPdf(rec) {
  const S = rec.subject; const O = rec.outcome; const C = rec.compliance; const sys = rec.system; const ts = O.timestamps;
  const doc = new Doc(`Decision record | GenLayer ${rec.source.network} tx ${sh(S.txId)} | digest ${rec.integrity.recordDigest.slice(0, 16)}... | not legal advice`);
  doc.h1('Decision record');
  doc.para(`GenLayer ${rec.source.network} (chain ${rec.source.chainId})  |  transaction ${S.txId}`, { f: 'M', size: 8.4, rgb: MUTE, gap: 1 });
  doc.para(`Generated ${rec.generatedAt} by ${rec.generator.name} ${rec.generator.version}  |  record digest ${rec.integrity.recordDigest}`, { f: 'M', size: 7.6, rgb: MUTE, gap: 6 });
  doc.para(`Not legal advice. ${rec.disclaimer}`, { size: 8.2, rgb: '0.45 0.32 0.05', gap: 4 });

  doc.h2('1. Outcome');
  doc.para(O.verdict.headline, { f: 'B', size: 11.5, gap: 2 });
  doc.para(O.verdict.text, { size: 9.5, gap: 6 });
  doc.kv([
    ['Status / outcome', `${O.status ?? '-'} / ${O.outcome}${O.final ? ' (final)' : ' (not final)'}`],
    ['Agreed output', O.output ? `[${O.output.status}] ${(O.output.text || '').slice(0, 700)}` : 'not exposed'],
    ['Agreement (deciding round)', O.agreement ? `${O.agreement.agree} of ${O.agreement.counted} counted votes agreed; ${O.agreement.stoppedEarly} stopped early; committee ${O.agreement.committee}` : '-'],
    ['Contract state hash after', O.contractStateHash || 'not recorded', 'M'],
    ['Submitted', ts.submitted || '-'], ['First decision', ts.firstDecision || '-'], ['Last decision', ts.decided || '-'], ['Appeal deadline', ts.appealDeadline || '-'], ['Finalized', ts.finalized || '-'],
  ]);
  doc.h3('Risk signals');
  if (rec.deliberation.signals.length) rec.deliberation.signals.forEach((s) => doc.para(`${s.code}: ${s.text}`, { size: 9, indent: 8, gap: 1 })); else doc.para('None (dissent, rotation, appeal, timeout, leader-only, stopped contract, non-deterministic disagreement were checked).', { size: 9 });

  doc.h2('2. Question and inputs');
  doc.kv([
    ['Kind', `${S.kind}${S.leaderOnly ? ' (leader-only)' : ''}`], ['Contract', S.contract || '-', 'M'], ['Sender', S.sender || '-', 'M'], ['Method', S.method || '-', 'M'],
    ['Arguments', S.args == null ? 'none decoded' : JSON.stringify(S.args).slice(0, 1500), 'M'], ['Calldata SHA-256', S.calldataSha256 || '-', 'M'],
    ...(S.contractCodeSha256 ? [['Deployed code SHA-256', S.contractCodeSha256, 'M']] : []),
  ]);

  doc.h2('3. The AI system');
  const eq = sys.equivalence;
  doc.kv([
    ['Contract source', sys.contractSourceAvailable ? `read; SHA-256 ${sys.contractSourceSha256}` : 'not read'],
    ['Equivalence principle', eq ? `${(eq.method || eq.contract || []).join(', ') || 'none detected'}${eq.methodName ? ` (reachable from ${eq.methodName}())` : ''}; LLM in source ${eq.usesLLM ? 'yes' : 'no'}; web in source ${eq.usesWeb ? 'yes' : 'no'}` : 'source not read'],
    ['Models observed', sys.modelsObserved.join(', ') || 'not exposed'], ['Model providers', sys.providersObserved.join(', ') || 'not exposed'],
    ['AI calls in source', sys.aiCalls.map((c) => `line ${c.line}: ${c.code}`).join('\n') || 'none', 'M'],
    ['Web calls in source', sys.webCalls.map((c) => `line ${c.line}: ${c.code}`).join('\n') || 'none', 'M'],
  ]);

  doc.h2('4. Evidence');
  doc.para(rec.evidence.note, { size: 8.4, rgb: MUTE });
  if (rec.evidence.items.length) doc.table([{ h: 'Item', w: 0.1, f: 'M' }, { h: 'Kind', w: 0.15 }, { h: 'Status', w: 0.08 }, { h: 'Bytes', w: 0.07 }, { h: 'SHA-256', w: 0.25, f: 'M' }, { h: 'Content (start)', w: 0.35 }],
    rec.evidence.items.map((e) => [e.id, `${e.kind}${e.block != null ? ` #${e.block}` : ''} (round ${e.round + 1})`, e.status || '-', String(e.bytes), e.sha256, (e.preview || '').slice(0, 220)]));
  else doc.para('No evidence bytes are exposed for this network.', { size: 9 });
  doc.h3('Sources');
  if (rec.evidence.sources.length) doc.table([{ h: 'Source', w: 0.68, f: 'M' }, { h: 'Provenance', w: 0.2 }, { h: 'Line', w: 0.12 }], rec.evidence.sources.map((s) => [`${s.url}${s.template ? '  (template)' : ''}`, s.provenance, s.line == null ? '-' : String(s.line)]));
  else doc.para('No web sources declared or mentioned.', { size: 9 });

  doc.h2('5. Deliberation');
  for (const r of rec.deliberation.rounds) {
    doc.h3(`Round ${r.index + 1}${r.appeal ? ' (appeal)' : ''}: ${r.outcome || r.label || ''}`);
    doc.para(`Started ${r.startedAt || '-'} | decided ${r.decidedAt || '-'} | committee ${r.committee ?? '-'} | kind ${r.kind}`, { size: 8.2, rgb: MUTE, gap: 1 });
    if (r.leader) doc.para(`Leader ${r.leader.address}: model ${r.leader.model || '-'}${r.leader.modelsBilled.length ? ` (billed ${r.leader.modelsBilled.join(', ')})` : ''}, ran ${ms(r.leader.durationMs)}, result ${r.leader.resultStatus || '-'} ${r.leader.resultSha256 ? r.leader.resultSha256.slice(0, 16) + '...' : ''}`, { size: 8.4, gap: 2 });
    const VR = { agree: STATUS_RGB.evidenced, disagree: STATUS_RGB.gap, timeout: STATUS_RGB.partial };
    doc.table([{ h: 'Seat', w: 0.14, f: 'M' }, { h: 'Role', w: 0.11 }, { h: 'Vote', w: 0.08 }, { h: 'Model (configured -> billed)', w: 0.25 }, { h: 'Execution', w: 0.1 }, { h: 'Time', w: 0.07 }, { h: 'Same result', w: 0.09 }, { h: 'Note', w: 0.16 }],
      r.votes.map((v) => [sh(v.address), v.role, { t: v.vote || '-', rgb: VR[v.vote] || MUTE, f: 'B' }, `${v.model || '-'}${v.modelsBilled?.length && v.modelsBilled.join() !== v.model ? ` -> ${v.modelsBilled.join(', ')}` : ''}`, v.stoppedEarly ? 'stopped early' : `${v.executionResult || '-'}${v.errorCode ? ` ${v.errorCode}` : ''}`, ms(v.durationMs), v.resultMatchesLeader == null ? '-' : v.resultMatchesLeader ? 'same' : 'different', `${v.stoppedEarly ? 'majority already fixed' : v.note || ''}${v.nondetDisagreeBlock != null ? ` nondet_disagree=${v.nondetDisagreeBlock}` : ''}`]), { size: 7.4 });
  }
  if (rec.deliberation.appeals.length) { doc.h3('Appeals'); doc.table([{ h: 'Round', w: 0.1 }, { h: 'Kind', w: 0.15 }, { h: 'Decision before', w: 0.2 }, { h: 'Outcome', w: 0.15 }, { h: 'Appellant', w: 0.3, f: 'M' }, { h: 'Panel', w: 0.1 }], rec.deliberation.appeals.map((a) => [String(a.round + 1), a.kind, a.decisionBefore || '-', a.outcome, a.appellant || '-', String(a.panel ?? '-')])); }

  doc.h2('6. Human oversight');
  doc.kv([
    ['Appeal window', `${rec.oversight.appealWindowSeconds != null ? `${rec.oversight.appealWindowSeconds} s` : 'not exposed'}; appeals filed: ${rec.oversight.appealsFiled}`],
    ['In-protocol interventions', rec.oversight.protocolInterventions.join('; ')],
    ['Deployer', rec.context.deployer || '-'], ['Intended purpose', rec.context.intendedPurpose || '-'], ['Risk classification', rec.context.riskClassification],
  ]);
  doc.h3('Reviews');
  if (rec.oversight.reviews.length) doc.table([{ h: 'Reviewer', w: 0.18 }, { h: 'Role', w: 0.15 }, { h: 'Decision', w: 0.12 }, { h: 'At', w: 0.2 }, { h: 'Note', w: 0.2 }, { h: 'Signs digest', w: 0.15, f: 'M' }], rec.oversight.reviews.map((r) => [r.reviewer, r.role || '', r.decision, r.at, r.note || '', `${r.signsDigest.slice(0, 16)}...`]));
  else {
    doc.para('No reviewer has signed this record. Record a review with: glaudit sign record.json --reviewer "Name" --role "Role" --decision confirmed|overridden|escalated|noted --note "..."', { size: 8.6 });
    doc.ensure(60); doc.y -= 28;
    [['Reviewer', 0], ['Role', 0.27], ['Decision', 0.5], ['Date', 0.68], ['Signature', 0.8]].forEach(([l, x]) => { const X = PAGE.ml + x * doc.cw; doc.ops.push(`0.6 0.6 0.6 RG 0.5 w ${X.toFixed(2)} ${doc.y.toFixed(2)} m ${(X + doc.cw * 0.18).toFixed(2)} ${doc.y.toFixed(2)} l S`); doc.text(X, doc.y - 10, l, 'R', 7.5, MUTE); });
    doc.y -= 20;
  }

  doc.h2('7. Mapping to AI Act, NIST AI RMF and ISO/IEC 42001');
  doc.para(Object.entries(C.summary).map(([k, n]) => `${STATUS[k]}: ${n}`).join('   |   '), { f: 'B', size: 9.5 });
  doc.table([{ h: 'Provision', w: 0.15 }, { h: 'What it asks', w: 0.28 }, { h: 'Status', w: 0.11 }, { h: 'For this decision', w: 0.46 }],
    C.mappings.map((m) => [`${m.ref}\n${m.framework}`, `${m.title}${m.quote ? `\n"${m.quote}"` : ''}`, { t: STATUS[m.status], rgb: STATUS_RGB[m.status], f: 'B' }, `${m.note}\nFields: ${m.fields.join(', ')}`]), { size: 7.5 });
  doc.para(`Sources: ${C.frameworks.map((f) => `${f.name}, ${f.version}: ${f.url}`).join(' | ')}. Quotes are short phrases of the official text; ISO/IEC 42001 controls are cited by number and title only.`, { size: 7.6, rgb: MUTE });
  doc.para(`Application dates (Art. 113 as amended): ${C.applicationDates.map((d) => `${d.what}: ${d.date}`).join('; ')}.`, { size: 7.6, rgb: MUTE });

  doc.h2('8. Gaps and recommendations');
  if (C.gaps.length) C.gaps.forEach((g) => doc.para(`${g.ref}: ${g.note}`, { size: 9, indent: 8, gap: 2 }));
  if (rec.gaps.length) doc.para(`Data gaps: ${rec.gaps.join(' ')}`, { size: 8.4, rgb: MUTE });
  doc.h3('For GenLayer');
  C.recommendations.genlayer.forEach((r) => doc.para(`${r.id} ${r.title}. ${r.text}${r.closes.length ? ` (closes ${r.closes.join(', ')})` : ''}`, { size: 8.8, indent: 8, gap: 2 }));
  doc.h3('For the deployer');
  C.recommendations.deployer.forEach((r) => doc.para(`${r.id} ${r.title}. ${r.text}${r.closes.length ? ` (closes ${r.closes.join(', ')})` : ''}`, { size: 8.8, indent: 8, gap: 2 }));

  doc.h2('9. Retention and verification');
  doc.kv([
    ['Keep until (at least)', `${rec.retention.keepUntil}. ${rec.retention.basis}`], ['Network persistence', rec.retention.networkPersistence],
    ['Read from', `${rec.source.rpc} with ${rec.source.reads.join(', ')} at ${rec.source.readAt}`],
    ['Raw answer SHA-256', `${rec.source.rawSha256 || '-'}${rec.source.rawDigestExcludes.length ? ` (canonical JSON without ${rec.source.rawDigestExcludes.join(', ')})` : ''}`, 'M'],
    ['Record digest', `${rec.integrity.recordDigest}${rec.integrity.previousDigest ? `\nprevious ${rec.integrity.previousDigest}` : ''}`, 'M'],
    ['Check it', 'glaudit verify record.json --refetch', 'M'],
    ['Built on', `Transaction Autopsy core, ${rec.generator.autopsyCore.repo} ${rec.generator.autopsyCore.path} @ ${rec.generator.autopsyCore.commit.slice(0, 7)}`],
  ]);
  return doc.build({ title: `Decision record ${S.txId}`, author: rec.context.deployer || rec.generator.name, created: rec.generatedAt, subject: `GenLayer ${rec.source.network} decision record, digest ${rec.integrity.recordDigest}` });
}
