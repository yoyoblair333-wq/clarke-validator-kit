// Sample Studio Next transactions evenly across the whole history and load the validator set.
// Paste into any browser console (the explorer API allows cross-origin reads), wait for __sn.done,
// then paste analyze.js.
window.__sn = { done: false, rows: [], pages: 0, errs: 0 };
(async () => {
  const S = window.__sn; const B = 'https://explorer-studio-next.genlayer.com';
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const get = async (u, t = 0) => { try { const r = await fetch(B + u); if (r.status >= 429) throw 0; return await r.json(); } catch (e) { if (t < 5) { await sleep(1500 * (t + 1)); return get(u, t + 1); } S.errs++; return null; } };
  window.__vals = (await get('/api/validators')).validators;
  const f = await get('/api/transactions?page=1&limit=100'); const tp = f.pagination.totalPages; S.tp = tp; const N = 60;
  const pages = [...new Set(Array.from({ length: N }, (_, j) => 1 + Math.round((j * (tp - 1)) / (N - 1))))];
  for (const p of pages) {
    const d = p === 1 ? f : await get(`/api/transactions?page=${p}&limit=100`); if (!d) continue;
    for (const t of d.transactions) {
      const cr = (t.consensus_history && t.consensus_history.consensus_results) || [];
      S.rows.push({ h: t.hash.slice(0, 18), st: t.status, ty: t.type, to: (t.to_address || '').toLowerCase(), fr: (t.from_address || '').toLowerCase(), c: t.created_at, lv: t.last_vote_timestamp, lo: t.leader_only, em: t.execution_mode, ni: t.num_of_initial_validators, rc: t.rotation_count, ap: t.appealed,
        r: cr.map((r) => { const L = (r.leader_result || [])[0] || {}; return { L: L.node_config ? { a: (L.node_config.address || '').toLowerCase(), m: L.node_config.model || '' } : null, ls: L.execution_result, V: (r.validator_results || []).map((v) => [((v.node_config || {}).address || '').toLowerCase(), v.vote, (v.node_config || {}).model || '']), mon: r.monitoring ? Object.fromEntries(Object.entries(r.monitoring).map(([k, v]) => [k, typeof v === 'number' ? v : null])) : null }; }) });
    }
    S.pages++;
  }
  S.done = true;
})();
