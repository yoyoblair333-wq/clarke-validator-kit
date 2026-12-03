// Collect the source of every contract on GenLayer Studio Next.
// Paste into the browser console on https://explorer-studio-next.genlayer.com (same-origin API).
// Fills window.__eco = { list, meta: {addr: {k: codeHash, n: txCount, c: created, u: updated, cr: creator}}, codes: {codeHash: source} }.
// Takes ~25 minutes for ~9,400 contracts at 6 parallel requests. Then paste analyze.js.
window.__eco = { done: false, list: [], meta: {}, codes: {}, errs: 0, phase: 'list', t0: Date.now() };
(async () => {
  const E = window.__eco; const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const get = async (u, t = 0) => { try { const r = await fetch(u); if (r.status === 429 || r.status >= 500) throw new Error(r.status); return await r.json(); } catch (e) { if (t < 5) { await sleep(1500 * (t + 1)); return get(u, t + 1); } E.errs++; return null; } };
  const first = await get('/api/contracts?page=1&limit=100'); const tp = first.pagination.totalPages; E.list.push(...first.states);
  let p = 2; const lw = async () => { while (p <= tp) { const q = p++; const d = await get(`/api/contracts?page=${q}&limit=100`); if (d) E.list.push(...d.states); } };
  await Promise.all([lw(), lw(), lw(), lw()]);
  const seen = new Set(); E.list = E.list.filter((s) => !seen.has(s.id) && seen.add(s.id));
  E.phase = 'code';
  const h = async (s) => { const x = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)); return [...new Uint8Array(x)].slice(0, 8).map((v) => v.toString(16).padStart(2, '0')).join(''); };
  let i = 0;
  const worker = async () => { while (i < E.list.length) { const s = E.list[i++]; const d = await get('/api/address/' + s.id); if (!d) continue; const code = d.contract_code || ''; const k = code ? await h(code) : ''; if (k && !E.codes[k]) E.codes[k] = code; const ci = d.creator_info || {}; E.meta[s.id] = { k, n: s.tx_count, c: s.created_at, u: s.updated_at, cr: (ci.creator_address || '').toLowerCase() }; } };
  await Promise.all(Array.from({ length: 6 }, worker));
  E.done = true;
})();
