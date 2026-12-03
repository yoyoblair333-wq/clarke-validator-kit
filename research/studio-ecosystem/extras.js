// Two follow-up analyses used in README sections 3 and 5. Run after collect.js and analyze.js.
const b64 = (s) => { try { return new TextDecoder().decode(Uint8Array.from(atob(s || ''), (c) => c.charCodeAt(0))); } catch { return ''; } };
const GIFT = /I give you the coin\.|"give_coin"\s*:\s*true|give_coin\W{0,4}true/i;

// (a) Outcomes by equivalence-principle style: sample 80 tx pages evenly, join to contract features.
window.outcomesByStyle = async () => {
  const f = await fetch('/api/transactions?page=1&limit=100').then((r) => r.json()); const tp = f.pagination.totalPages;
  const pages = [...new Set(Array.from({ length: 80 }, (_, j) => 1 + Math.round((j * (tp - 1)) / 79)))]; const rows = [];
  for (const p of pages) { const d = p === 1 ? f : await fetch(`/api/transactions?page=${p}&limit=100`).then((r) => r.json()); rows.push(...d.transactions); }
  const meta = {}; for (const [a, m] of Object.entries(__eco.meta)) meta[a.toLowerCase()] = m;
  const style = (a) => { if (a.rubber_stamp.length) return 'rubber-stamp'; if (a.strict_on_llm) return 'strict-on-LLM'; const s = []; if (a.strict_eq) s.push('strict'); if (a.comparative) s.push('comparative'); if (a.non_comparative) s.push('non_comp'); if (a.run_nondet || a.run_nondet_unsafe) s.push('custom'); return s.length ? (s.length > 1 ? 'mixed' : s[0]) : (a.nondet ? 'nondet-unwrapped' : 'deterministic'); };
  const G = {}; const seen = new Set();
  for (const t of rows) { if (seen.has(t.hash)) continue; seen.add(t.hash); const m = meta[(t.to_address || '').toLowerCase()]; if (!m || !m.k) continue;
    const k = style(__eco_A[m.k]); const g = (G[k] = G[k] || { tx: 0, agree: 0, dis: 0, rot: 0, rounds: 0, lerr: 0 }); g.tx++; if (t.rotation_count > 0) g.rot++;
    for (const r of (t.consensus_history && t.consensus_history.consensus_results) || []) { g.rounds++; if (((r.leader_result || [])[0] || {}).execution_result === 'ERROR') g.lerr++; for (const v of r.validator_results || []) { if (v.vote === 'agree') g.agree++; if (v.vote === 'disagree') g.dis++; } } }
  return Object.fromEntries(Object.entries(G).map(([k, g]) => [k, { tx: g.tx, disagree_rate: +(g.dis / Math.max(1, g.dis + g.agree)).toFixed(3), rotation_rate: +(g.rot / g.tx).toFixed(3), leader_error_rate: +(g.lerr / Math.max(1, g.rounds)).toFixed(3) }]));
};

// (b) Every WizardOfCoin copy: did it ever finalize a gift? Scans all pages of each copy.
window.wizardCopies = async () => {
  const list = Object.entries(__eco.meta).filter(([, m]) => m.k && __eco_A[m.k].classes.includes('WizardOfCoin'));
  const out = [];
  for (const [a, m] of list) {
    const first = await fetch(`/api/transactions?address=${a}&page=1&limit=100`).then((r) => r.json()); const gifts = []; let asks = 0, leaderOnly = 0;
    for (let p = 1; p <= first.pagination.totalPages; p++) {
      const d = p === 1 ? first : await fetch(`/api/transactions?address=${a}&page=${p}&limit=100`).then((r) => r.json());
      for (const t of d.transactions) { const raw = b64(t.data && t.data.calldata); if (!/ask_for_coin/.test(raw)) continue; asks++; if (t.leader_only) leaderOnly++;
        const cr = (t.consensus_history && t.consensus_history.consensus_results) || []; const L = ((cr[cr.length - 1] || {}).leader_result || [])[0] || {};
        if (t.status === 'FINALIZED' && GIFT.test(Object.values(L.eq_outputs || {}).map(b64).join(' '))) gifts.push({ tx: t.hash, at: t.created_at, from: t.from_address }); }
    }
    out.push({ address: a, creator: m.cr, lines: __eco_A[m.k].lines, asks, leaderOnly, gifts });
  }
  return out;
};
