// Network-wide validator behaviour on GenLayer Studio Next.
// Run in a browser console (any origin; the explorer API allows CORS) after collect.js has filled
// window.__sn.rows and window.__vals (from /api/validators). Produces window.__sn_report.
(() => {
  const S = window.__sn; const VALS = window.__vals;
  const WIZ = '0x85fd7ad2e595b2ee18d2a54ae38fb9f5524d7895';
  const cfg = {};
  for (const v of VALS) {
    const fams = [...new Set((JSON.stringify(v.config || {}).match(/family_eq","[^"]+/g) || []).map((s) => s.slice(12)))];
    cfg[v.address.toLowerCase()] = { id: v.id, provider: v.provider, model: v.model, primary: v.provider === 'openrouter' ? (v.config.models || [])[0] : v.model.replace('policy:dev-', ''), fallbacks: v.provider === 'openrouter' ? (v.config.models || []).slice(1) : fams.slice(1), timeout_ms: (v.config || {}).timeout_ms || null };
  }
  const cnt = (a) => a.reduce((o, x) => ((o[x] = (o[x] || 0) + 1), o), {});
  const q = (arr, p) => { const s = [...arr].sort((a, b) => a - b); return s.length ? +s[Math.floor(p * (s.length - 1))].toFixed(1) : null; };
  const per = {};
  const P = (a) => (per[a] = per[a] || { seats: 0, votes: {}, lead: 0, lead_ok: 0, reported_model_when: {}, wiz_seats: 0, wiz_votes: {} });
  const rounds = []; const seenH = new Set(); const txs = S.rows.filter((t) => !seenH.has(t.h) && seenH.add(t.h));
  for (const t of txs) {
    for (const r of t.r) {
      rounds.push({ t, r });
      if (r.L && r.L.a) { const p = P(r.L.a); p.lead++; if (r.ls === 'SUCCESS') p.lead_ok++; }
      for (const [a, vote, model] of r.V) {
        const p = P(a); p.seats++; p.votes[vote] = (p.votes[vote] || 0) + 1;
        const key = `${vote}:${model ? 'model' : 'blank'}`; p.reported_model_when[key] = (p.reported_model_when[key] || 0) + 1;
        if (t.to === WIZ) { p.wiz_seats++; p.wiz_votes[vote] = (p.wiz_votes[vote] || 0) + 1; }
      }
    }
  }
  const table = Object.entries(per).map(([a, p]) => ({ a, ...(cfg[a] || { id: null, provider: '(unknown)', primary: '(unknown)' }), ...p, agree_rate: p.seats ? +((p.votes.agree || 0) / p.seats).toFixed(3) : null })).sort((x, y) => y.seats - x.seats);
  const byProvider = {};
  for (const row of table) { const k = row.provider; const b = (byProvider[k] = byProvider[k] || { validators: 0, seats: 0, votes: {}, lead: 0 }); b.validators++; b.seats += row.seats; b.lead += row.lead; for (const [v, n] of Object.entries(row.votes)) b.votes[v] = (b.votes[v] || 0) + n; }
  // Effective quorum: non-idle, non-timeout votes per round
  const eff = rounds.map(({ r }) => r.V.filter(([, v]) => v !== 'idle' && v !== 'timeout').length);
  const effByWiz = { wizard: cnt(rounds.filter(({ t }) => t.to === WIZ).map(({ r }) => r.V.filter(([, v]) => v !== 'idle' && v !== 'timeout').length)), other: cnt(rounds.filter(({ t }) => t.to !== WIZ).map(({ r }) => r.V.filter(([, v]) => v !== 'idle' && v !== 'timeout').length)) };
  // Which primary families actually cast the deciding (non-idle) votes
  const decidingFamilies = cnt(rounds.flatMap(({ r }) => r.V.filter(([, v]) => v === 'agree' || v === 'disagree').map(([a]) => (cfg[a] || {}).primary || '(unknown)')));
  const decidingProviders = cnt(rounds.flatMap(({ r }) => r.V.filter(([, v]) => v === 'agree' || v === 'disagree').map(([a]) => (cfg[a] || {}).provider || '(unknown)')));
  const leaderFamilies = cnt(rounds.filter(({ r }) => r.L && r.L.a).map(({ r }) => (cfg[r.L.a] || {}).primary || '(unknown)'));
  // Timing from monitoring
  const dur = (m, a, b) => (m && m[a] && m[b] ? m[b] - m[a] : null);
  const T = { pending_to_accepted: [], leader_run: [], validator_phase: [] };
  let valsStarted = 0, valsEnded = 0;
  for (const { r } of rounds) {
    const m = r.mon; if (!m) continue;
    const x = dur(m, 'PENDING', 'ACCEPTED'); if (x != null) T.pending_to_accepted.push(x);
    const y = dur(m, 'PROPOSING.LEADER.RUN_START', 'PROPOSING.LEADER.RUN_END'); if (y != null) T.leader_run.push(y);
    const z = dur(m, 'COMMITTING.VALIDATORS_PREPARED', 'REVEALING'); if (z != null) T.validator_phase.push(z);
    for (const k of Object.keys(m)) { if (/COMMITTING\.VALIDATOR_\d+\.RUN_START$/.test(k)) valsStarted++; if (/COMMITTING\.VALIDATOR_\d+\.RUN_END$/.test(k)) valsEnded++; }
  }
  const timing = Object.fromEntries(Object.entries(T).map(([k, a]) => [k, { n: a.length, p10: q(a, 0.1), p50: q(a, 0.5), p90: q(a, 0.9), max: q(a, 1) }]));
  const report = {
    generated: new Date().toISOString(),
    sample: { pages: S.pages, of_pages: S.tp, txs: txs.length, rounds: rounds.length, first: txs.map((t) => t.c).sort()[0], last: txs.map((t) => t.c).sort().slice(-1)[0], wizard_share: +(txs.filter((t) => t.to === WIZ).length / txs.length).toFixed(3) },
    validators_registered: VALS.length,
    providers: cnt(VALS.map((v) => v.provider)),
    status: cnt(txs.map((t) => t.st)), type: cnt(txs.map((t) => t.ty)), leader_only: cnt(txs.map((t) => String(t.lo))), exec_mode: cnt(txs.map((t) => t.em)), initial_validators: cnt(txs.map((t) => t.ni)), rotations: cnt(txs.map((t) => t.rc)), appealed: cnt(txs.map((t) => String(t.ap))),
    leader_exec: cnt(rounds.map(({ r }) => r.ls || '(none)')),
    votes: cnt(rounds.flatMap(({ r }) => r.V.map(([, v]) => v))),
    seats_per_round: cnt(rounds.map(({ r }) => r.V.length)),
    effective_votes_per_round: cnt(eff), effective_by_contract: effByWiz,
    deciding_votes_by_primary_family: decidingFamilies, deciding_votes_by_provider: decidingProviders, leader_by_primary_family: leaderFamilies,
    by_provider: byProvider,
    model_field_vs_vote: cnt(rounds.flatMap(({ r }) => r.V.map(([, v, m]) => `${v}:${m ? 'model shown' : 'blank'}`))),
    validator_runs: { started: valsStarted, ended: valsEnded },
    timing,
    validators: table.map((r) => ({ id: r.id, a: r.a.slice(0, 10), provider: r.provider, primary: r.primary, fallbacks: r.fallbacks, seats: r.seats, votes: r.votes, lead: r.lead, lead_ok: r.lead_ok, agree_rate: r.agree_rate, wiz_seats: r.wiz_seats, wiz_votes: r.wiz_votes })),
    senders: Object.keys(cnt(txs.map((t) => t.fr))).length, contracts: Object.keys(cnt(txs.map((t) => t.to))).length,
  };
  window.__sn_report = report; return report;
})();
