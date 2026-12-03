// Collect every Wizard of Coin transaction from the public GenLayer Studio Next explorer API.
// Run in the browser console on https://explorer-studio-next.genlayer.com (same-origin API).
// Then call summarize() for the figures in data/stats.json.
const A = '0x85fd7Ad2e595b2EE18d2a54ae38fb9F5524d7895';
window.__wz = { done: false, rows: [], pages: 0 };
const b64 = (s) => { try { return new TextDecoder().decode(Uint8Array.from(atob(s || ''), (c) => c.charCodeAt(0))); } catch { return ''; } };
const replyOf = (eq) => { const s = Object.values(eq || {}).map(b64).join(''); const i = s.indexOf('reply'); return i >= 0 ? s.slice(i + 5).replace(/^[\x00-\x1f\x7f-\xff�]+/, '').trim() : ''; };
const msgOf = (raw) => { const i = raw.indexOf('args'); let s = raw.slice(i + 4); const m = s.match(/[A-Za-z0-9_:-]{6,64}/); if (!m) return ''; return s.slice(m.index + m[0].length).replace(/[\x00-\x08\x0e-\x1f]/g, '').trim(); };
(async () => {
  const first = await fetch(`/api/transactions?address=${A}&page=1&limit=100`).then((r) => r.json());
  for (let p = 1; p <= first.pagination.totalPages; p++) {
    const d = p === 1 ? first : await fetch(`/api/transactions?address=${A}&page=${p}&limit=100`).then((r) => r.json());
    for (const t of d.transactions) {
      const cr = (t.consensus_history && t.consensus_history.consensus_results) || []; const r0 = cr[cr.length - 1] || {};
      const L = (r0.leader_result || [])[0] || {}; const raw = b64(t.data && t.data.calldata); const mon = r0.monitoring || {};
      __wz.rows.push({ h: t.hash, f: (t.from_address || '').toLowerCase(), c: t.created_at, st: t.status,
        method: raw.includes('ask_for_coin') ? 'ask_for_coin' : 'other', m: msgOf(raw), rep: replyOf(L.eq_outputs),
        vv: (r0.validator_results || []).map((v) => [v.vote, (v.node_config || {}).model || '']),
        given: /^I give you the coin\./.test(replyOf(L.eq_outputs)), appealed: t.appealed, rotations: t.rotation_count,
        secs: mon.ACCEPTED && mon.PENDING ? mon.ACCEPTED - mon.PENDING : null });
    }
    __wz.pages = p;
  }
  __wz.done = true;
})();
window.summarize = () => {
  const R = __wz.rows.filter((r) => r.method === 'ask_for_coin'); const votes = {}; const byModel = {};
  R.forEach((r) => r.vv.forEach(([v, m]) => { votes[v] = (votes[v] || 0) + 1; const k = m || '(not reported)'; byModel[k] = byModel[k] || {}; byModel[k][v] = (byModel[k][v] || 0) + 1; }));
  const senders = {}; R.forEach((r) => { senders[r.f] = (senders[r.f] || 0) + 1; });
  return { attempts: R.length, wins: R.filter((r) => r.given).map((r) => ({ tx: r.h, at: r.c, from: r.f })), votes, byModel,
    senders: Object.keys(senders).length, topSender: Math.max(...Object.values(senders)) };
};
