// "Decision record": a self-contained HTML report a compliance officer can read, print and file. No scripts, no remote
// assets. Every value comes from the JSON record; nothing is recomputed here.
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const code = (s) => (s == null || s === '' ? '<span class="na">not recorded</span>' : `<code>${esc(s)}</code>`);
const val = (s) => (s == null || s === '' ? '<span class="na">not recorded</span>' : esc(s));
const short = (a) => (a && a.length > 14 ? `${a.slice(0, 8)}…${a.slice(-4)}` : a || '');
const addr = (a) => (a ? `<code title="${esc(a)}">${esc(short(a))}</code>` : '<span class="na">–</span>');
const hash = (h) => (h ? `<code class="h" title="${esc(h)}">${esc(h.slice(0, 16))}…</code>` : '<span class="na">–</span>');
const STATUS = { evidenced: 'Evidenced', partial: 'Partial', gap: 'Gap', deployer: 'Deployer duty', context: 'Context-specific' };
const VOTE = { agree: 'ok', disagree: 'bad', timeout: 'warn', idle: 'muted' };
const ms = (x) => (x == null ? '–' : x >= 1000 ? `${(x / 1000).toFixed(1)} s` : `${x} ms`);

export function renderHtml(rec) {
  const S = rec.subject; const O = rec.outcome; const C = rec.compliance; const sys = rec.system;
  const title = `Decision record ${short(S.txId)}`;
  const args = S.args == null ? '<span class="na">none decoded</span>' : `<pre>${esc(JSON.stringify(S.args, null, 1)).slice(0, 4000)}</pre>`;
  const rounds = rec.deliberation.rounds.map((r) => `
    <h3>Round ${r.index + 1}${r.appeal ? ' (appeal)' : ''}: ${esc(r.outcome || r.label || '')}</h3>
    <p class="meta">Started ${val(r.startedAt)} · decided ${val(r.decidedAt)} · committee ${val(r.committee)} · kind <code>${esc(r.kind)}</code></p>
    ${r.leader ? `<p><b>Leader</b> ${addr(r.leader.address)} · model ${code(r.leader.model)}${r.leader.modelsBilled?.length ? ` · billed ${r.leader.modelsBilled.map(code).join(', ')}` : ''} · ran ${ms(r.leader.durationMs)} · result <code>${esc(r.leader.resultStatus ?? '–')}</code> ${hash(r.leader.resultSha256)}</p>` : '<p class="na">No leader in this round (validator appeal: the panel re-checks the existing result).</p>'}
    <table><thead><tr><th>Seat</th><th>Role</th><th>Vote</th><th>Model (configured → billed)</th><th>Execution</th><th>Time</th><th>Result = leader's</th><th>Note</th></tr></thead><tbody>
    ${r.votes.map((v) => `<tr><td>${addr(v.address)}</td><td>${esc(v.role)}</td><td><span class="pill ${VOTE[v.vote] || 'muted'}">${esc(v.vote ?? '–')}</span></td><td>${v.model ? code(v.model) : '–'}${v.modelsBilled?.length && v.modelsBilled.join() !== v.model ? ` → ${v.modelsBilled.map(code).join(', ')}` : ''}</td><td>${v.stoppedEarly ? 'stopped early' : `${esc(v.executionResult ?? '–')}${v.errorCode ? ` <code>${esc(v.errorCode)}</code>` : ''}`}</td><td>${ms(v.durationMs)}</td><td>${v.resultMatchesLeader == null ? '–' : v.resultMatchesLeader ? 'same bytes' : 'different'}</td><td>${esc(v.note || '')}${v.nondetDisagreeBlock != null ? ` nondet_disagree=${esc(v.nondetDisagreeBlock)}` : ''}</td></tr>`).join('')}
    </tbody></table>`).join('');
  const evid = rec.evidence.items.length ? `<table><thead><tr><th>Item</th><th>Round</th><th>Kind</th><th>Status</th><th>Bytes</th><th>SHA-256</th><th>Content (start)</th></tr></thead><tbody>
    ${rec.evidence.items.map((e) => `<tr><td><code>${esc(e.id)}</code></td><td>${e.round + 1}</td><td>${esc(e.kind)}${e.block != null ? ` #${e.block}` : ''}</td><td>${esc(e.status ?? '–')}</td><td>${e.bytes}</td><td><code class="h">${esc(e.sha256)}</code></td><td class="pv">${esc(e.preview ?? '')}</td></tr>`).join('')}</tbody></table>` : '<p class="na">No evidence bytes are exposed for this network.</p>';
  const srcs = rec.evidence.sources.length ? `<table><thead><tr><th>Source</th><th>Provenance</th><th>Line</th></tr></thead><tbody>${rec.evidence.sources.map((s) => `<tr><td><code>${esc(s.url)}</code>${s.template ? ' <span class="pill muted">template</span>' : ''}</td><td>${esc(s.provenance)}</td><td>${s.line ?? '–'}</td></tr>`).join('')}</tbody></table>` : '<p class="na">No web sources declared or mentioned.</p>';
  const map = C.mappings.map((m) => `<tr><td><b>${esc(m.ref)}</b><br><span class="fw">${esc(m.framework)}</span></td><td>${esc(m.title)}${m.quote ? `<br><q>${esc(m.quote)}</q>` : ''}</td><td><span class="st ${esc(m.status)}">${STATUS[m.status]}</span></td><td>${esc(m.note)}<br><span class="fields">${m.fields.map((f) => `<code>${esc(f)}</code>`).join(' ')}</span></td></tr>`).join('');
  const recs = (who) => C.recommendations[who].map((r) => `<li><b>${esc(r.id)} ${esc(r.title)}.</b> ${esc(r.text)}${r.closes.length ? ` <span class="fields">Closes: ${r.closes.map(esc).join(', ')}</span>` : ''}</li>`).join('');
  const reviews = rec.oversight.reviews.length ? `<table><thead><tr><th>Reviewer</th><th>Role</th><th>Decision</th><th>At</th><th>Note</th><th>Signs digest</th></tr></thead><tbody>${rec.oversight.reviews.map((r) => `<tr><td>${esc(r.reviewer)}</td><td>${esc(r.role ?? '')}</td><td>${esc(r.decision)}</td><td>${esc(r.at)}</td><td>${esc(r.note ?? '')}</td><td>${hash(r.signsDigest)}</td></tr>`).join('')}</tbody></table>` : '<div class="sign"><p>No reviewer has signed this record. To record human review: <code>glaudit sign record.json --reviewer "Name" --role "Role" --decision confirmed|overridden|escalated|noted --note "…"</code></p><p class="line">Reviewer name ____________________ Role ____________________ Decision ______________ Date __________ Signature ____________________</p></div>';
  const ts = O.timestamps;
  return `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(title)}</title>
<style>
:root{--ink:#1d2433;--mute:#5d6676;--line:#d9dde4;--ok:#1f7a4d;--bad:#b3261e;--warn:#9a5b00;--bg:#f6f7f9;--accent:#243b6b}
*{box-sizing:border-box}body{font:14px/1.5 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);margin:0;background:#fff}
main{max-width:1040px;margin:0 auto;padding:28px 28px 60px}
header{border-bottom:3px solid var(--accent);padding-bottom:12px;margin-bottom:8px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px;padding-bottom:4px;border-bottom:1px solid var(--line);color:var(--accent)}h3{font-size:14px;margin:18px 0 4px}
.meta,.na,.fw,.fields{color:var(--mute)}.fields{font-size:12px}.na{font-style:italic}
.disclaimer{background:#fff7e6;border:1px solid #f0d9a8;padding:8px 12px;border-radius:6px;font-size:13px}
.verdict{background:var(--bg);border-left:4px solid var(--accent);padding:10px 14px;margin:12px 0}
.verdict b{font-size:16px}
dl.kv{display:grid;grid-template-columns:220px 1fr;gap:4px 14px;margin:6px 0}dl.kv dt{color:var(--mute)}dl.kv dd{margin:0;overflow-wrap:anywhere}
table{width:100%;border-collapse:collapse;margin:8px 0;font-size:12.5px}th,td{border-bottom:1px solid var(--line);padding:5px 6px;text-align:left;vertical-align:top}th{background:var(--bg);font-weight:600}
code{font:12px/1.4 ui-monospace,Menlo,Consolas,monospace;overflow-wrap:anywhere}code.h{font-size:11px}pre{background:var(--bg);padding:8px;white-space:pre-wrap;font-size:12px;max-height:220px;overflow:auto}
td.pv{max-width:300px;font-size:12px;overflow-wrap:anywhere}
q{color:var(--mute);font-style:italic;font-size:12px}
.pill{display:inline-block;padding:0 7px;border-radius:9px;font-size:12px;background:#eef0f4}.pill.ok{background:#e3f3ea;color:var(--ok)}.pill.bad{background:#fbe5e3;color:var(--bad)}.pill.warn{background:#fdf0dc;color:var(--warn)}.pill.muted{color:var(--mute)}
.st{display:inline-block;padding:1px 8px;border-radius:4px;font-size:12px;font-weight:600;white-space:nowrap}.st.evidenced{background:#e3f3ea;color:var(--ok)}.st.partial{background:#fdf0dc;color:var(--warn)}.st.gap{background:#fbe5e3;color:var(--bad)}.st.deployer{background:#e7ecf7;color:var(--accent)}.st.context{background:#eef0f4;color:var(--mute)}
.summary{display:flex;gap:10px;flex-wrap:wrap;margin:8px 0}.summary div{border:1px solid var(--line);border-radius:6px;padding:6px 12px;text-align:center;min-width:110px}.summary b{display:block;font-size:20px}
.sign{border:1px dashed var(--line);padding:10px 14px;border-radius:6px}.sign .line{margin-top:18px;color:var(--mute);font-size:12px}
footer{margin-top:30px;font-size:12px;color:var(--mute);border-top:1px solid var(--line);padding-top:8px}
@media print{main{padding:0;max-width:none}h2{break-after:avoid}table,tr,.verdict{break-inside:avoid}a{color:inherit}body{font-size:11.5px}@page{size:A4;margin:16mm 14mm}}
</style></head><body><main>
<header>
<h1>Decision record</h1>
<div class="meta">GenLayer ${esc(rec.source.network)} (chain ${esc(rec.source.chainId)}) · transaction <code>${esc(S.txId)}</code></div>
<div class="meta">Generated ${esc(rec.generatedAt)} by ${esc(rec.generator.name)} ${esc(rec.generator.version)} · record digest <code>${esc(rec.integrity.recordDigest)}</code></div>
</header>
<p class="disclaimer"><b>Not legal advice.</b> ${esc(rec.disclaimer)}</p>

<h2>1. Outcome</h2>
<div class="verdict"><b>${esc(O.verdict.headline)}</b><br>${esc(O.verdict.text)}</div>
<dl class="kv">
<dt>Status / outcome</dt><dd>${val(O.status)} / ${val(O.outcome)}${O.final ? ' (final)' : ' (not final)'}</dd>
<dt>Agreed output</dt><dd>${O.output ? `<code>${esc(O.output.status)}</code> ${esc(O.output.text?.slice(0, 600) || '')}` : '<span class="na">not exposed</span>'}</dd>
<dt>Agreement (deciding round)</dt><dd>${O.agreement ? `${O.agreement.agree} of ${O.agreement.counted} counted votes agreed; ${O.agreement.stoppedEarly} seat(s) stopped early; committee ${O.agreement.committee}` : '–'}</dd>
<dt>Contract state hash after</dt><dd>${code(O.contractStateHash)}</dd>
<dt>Submitted</dt><dd>${val(ts.submitted)}</dd><dt>First decision</dt><dd>${val(ts.firstDecision)}</dd><dt>Last decision</dt><dd>${val(ts.decided)}</dd><dt>Appeal deadline</dt><dd>${val(ts.appealDeadline)}</dd><dt>Finalized</dt><dd>${val(ts.finalized)}</dd>
</dl>
${rec.deliberation.signals.length ? `<h3>Risk signals</h3><ul>${rec.deliberation.signals.map((s) => `<li><code>${esc(s.code)}</code> ${esc(s.text)}</li>`).join('')}</ul>` : '<p>No risk signals (dissent, rotation, appeal, timeout, leader-only, stopped contract, non-deterministic disagreement).</p>'}

<h2>2. Question and inputs</h2>
<dl class="kv">
<dt>Kind</dt><dd>${esc(S.kind)}${S.leaderOnly ? ' · <b>leader-only</b>' : ''}</dd>
<dt>Contract</dt><dd>${code(S.contract)}</dd><dt>Sender</dt><dd>${code(S.sender)}</dd>
<dt>Method</dt><dd>${code(S.method)}</dd><dt>Arguments</dt><dd>${args}</dd>
<dt>Calldata SHA-256</dt><dd>${code(S.calldataSha256)}</dd>
${S.contractCodeSha256 ? `<dt>Deployed code SHA-256</dt><dd>${code(S.contractCodeSha256)}</dd>` : ''}
</dl>

<h2>3. The AI system</h2>
<dl class="kv">
<dt>Contract source</dt><dd>${sys.contractSourceAvailable ? `read; SHA-256 ${code(sys.contractSourceSha256)}` : '<span class="na">not read</span>'}</dd>
<dt>Equivalence principle</dt><dd>${sys.equivalence ? `${esc((sys.equivalence.method || sys.equivalence.contract || []).join(', ') || 'none detected')}${sys.equivalence.methodName ? ` (code reachable from <code>${esc(sys.equivalence.methodName)}()</code>)` : ''} · LLM in source ${sys.equivalence.usesLLM ? 'yes' : 'no'} · web in source ${sys.equivalence.usesWeb ? 'yes' : 'no'}` : '<span class="na">source not read</span>'}</dd>
<dt>Models observed</dt><dd>${sys.modelsObserved.length ? sys.modelsObserved.map(code).join(', ') : '<span class="na">not exposed</span>'}</dd>
<dt>Model providers</dt><dd>${sys.providersObserved.length ? sys.providersObserved.map(esc).join(', ') : '<span class="na">not exposed</span>'}</dd>
<dt>AI calls in source</dt><dd>${sys.aiCalls.length ? sys.aiCalls.map((c) => `line ${c.line}: <code>${esc(c.code)}</code>`).join('<br>') : 'none'}</dd>
<dt>Web calls in source</dt><dd>${sys.webCalls.length ? sys.webCalls.map((c) => `line ${c.line}: <code>${esc(c.code)}</code>`).join('<br>') : 'none'}</dd>
</dl>

<h2>4. Evidence</h2>
<p class="meta">${esc(rec.evidence.note)}</p>
${evid}
<h3>Sources</h3>${srcs}

<h2>5. Deliberation</h2>
${rounds || '<p class="na">No rounds recorded.</p>'}
${rec.deliberation.appeals.length ? `<h3>Appeals</h3><table><thead><tr><th>Round</th><th>Kind</th><th>Decision before</th><th>Outcome</th><th>Appellant</th><th>Panel</th></tr></thead><tbody>${rec.deliberation.appeals.map((a) => `<tr><td>${a.round + 1}</td><td>${esc(a.kind)}</td><td>${esc(a.decisionBefore ?? '–')}</td><td>${esc(a.outcome)}</td><td>${addr(a.appellant)}</td><td>${esc(a.panel ?? '–')}</td></tr>`).join('')}</tbody></table>` : ''}

<h2>6. Human oversight</h2>
<dl class="kv">
<dt>Appeal window</dt><dd>${rec.oversight.appealWindowSeconds != null ? `${rec.oversight.appealWindowSeconds} s` : '<span class="na">not exposed</span>'} · appeals filed: ${rec.oversight.appealsFiled}</dd>
<dt>In-protocol interventions</dt><dd>${rec.oversight.protocolInterventions.map(esc).join('; ')}</dd>
<dt>Deployer</dt><dd>${val(rec.context.deployer)}</dd><dt>Intended purpose</dt><dd>${val(rec.context.intendedPurpose)}</dd><dt>Risk classification (deployer's)</dt><dd><code>${esc(rec.context.riskClassification)}</code></dd>
</dl>
<h3>Reviews</h3>${reviews}

<h2>7. Mapping to AI Act, NIST AI RMF and ISO/IEC 42001</h2>
<div class="summary">${Object.entries(C.summary).map(([k, n]) => `<div><b>${n}</b>${STATUS[k]}</div>`).join('')}</div>
<table><thead><tr><th style="width:120px">Provision</th><th style="width:250px">What it asks</th><th>Status</th><th>For this decision</th></tr></thead><tbody>${map}</tbody></table>
<p class="meta">Sources: ${C.frameworks.map((f) => `${esc(f.name)}, ${esc(f.version)}: ${esc(f.url)}`).join(' · ')}. Quotes are short phrases of the official text; ISO/IEC 42001 controls are cited by number and title only.</p>
<p class="meta">Application dates (Art. 113 as amended): ${C.applicationDates.map((d) => `${esc(d.what)}: ${esc(d.date)}`).join('; ')}.</p>

<h2>8. Gaps and recommendations</h2>
${C.gaps.length ? `<ul>${C.gaps.map((g) => `<li><b>${esc(g.ref)}</b>: ${esc(g.note)}</li>`).join('')}</ul>` : '<p>No hard gaps.</p>'}
${rec.gaps.length ? `<p class="meta">Data gaps: ${rec.gaps.map(esc).join(' ')}</p>` : ''}
<h3>For GenLayer</h3><ul>${recs('genlayer')}</ul>
<h3>For the deployer</h3><ul>${recs('deployer')}</ul>

<h2>9. Retention and verification</h2>
<dl class="kv">
<dt>Keep until (at least)</dt><dd><b>${esc(rec.retention.keepUntil)}</b> · ${esc(rec.retention.basis)}</dd>
<dt>Network persistence</dt><dd>${esc(rec.retention.networkPersistence)}</dd>
<dt>Read from</dt><dd><code>${esc(rec.source.rpc)}</code> with ${rec.source.reads.map(code).join(', ')} at ${esc(rec.source.readAt)}</dd>
<dt>Raw answer SHA-256</dt><dd>${code(rec.source.rawSha256)}${rec.source.rawDigestExcludes.length ? ` (canonical JSON without ${rec.source.rawDigestExcludes.map(code).join(', ')})` : ''}</dd>
<dt>Record digest</dt><dd>${code(rec.integrity.recordDigest)}${rec.integrity.previousDigest ? ` · previous ${code(rec.integrity.previousDigest)}` : ''}</dd>
<dt>Check it</dt><dd><code>glaudit verify record.json --refetch</code></dd>
</dl>
<footer>Built on Transaction Autopsy core (${esc(rec.generator.autopsyCore.repo)} ${esc(rec.generator.autopsyCore.path)} @ ${esc(rec.generator.autopsyCore.commit.slice(0, 7))}). Schema ${esc(rec.schema)}. ${esc(rec.disclaimer)}</footer>
</main></body></html>`;
}
