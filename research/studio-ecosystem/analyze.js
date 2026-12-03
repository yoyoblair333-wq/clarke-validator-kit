// Static analysis of every Intelligent Contract on GenLayer Studio Next.
// Run in the browser console on https://explorer-studio-next.genlayer.com after collect.js has filled window.__eco.
// Produces window.__eco_report (aggregates only; no source is exported) and window.__eco_A (per-source features).

(() => {
  const E = window.__eco;
  const has = (s, re) => re.test(s);
  const strip = (s) => s.replace(/#.*$/gm, '').replace(/\s+/g, ' ').trim();

  // Split a contract into top-level-ish method blocks: decorator lines + def + indented body.
  function methods(src) {
    const lines = src.split('\n');
    const out = [];
    for (let i = 0; i < lines.length; i++) {
      const m = lines[i].match(/^(\s*)def\s+(\w+)\s*\(([^)]*)\)/);
      if (!m) continue;
      const ind = m[1].length;
      let j = i - 1; const decos = [];
      while (j >= 0 && /^\s*@/.test(lines[j])) { decos.push(lines[j].trim()); j--; }
      let k = i + 1;
      // signature may wrap
      let sig = lines[i];
      while (!/\)\s*(->[^:]*)?:\s*$/.test(sig) && k < lines.length && k < i + 15) { sig += lines[k]; k++; }
      const body = [];
      let inStr = false; // inside a triple-quoted string (its lines may start at column 0)
      for (; k < lines.length; k++) {
        const l = lines[k];
        if (!inStr && l.trim() !== '') {
          const li = l.match(/^(\s*)/)[1].length;
          if (li <= ind) break;
        }
        body.push(l);
        const q = (l.match(/"""|'''/g) || []).length;
        if (q % 2 === 1) inStr = !inStr;
      }
      const params = (sig.match(/\(([\s\S]*)\)/) || [, ''])[1]
        .split(',').map((p) => p.trim()).filter((p) => p && p !== 'self')
        .map((p) => { const [n, t] = p.split(':').map((x) => x && x.trim()); return { n: n.replace(/=.*$/, '').trim(), t: (t || '').replace(/=.*$/, '').trim() }; });
      out.push({ name: m[2], decos, params, body: body.join('\n'), ind });
    }
    return out;
  }

  function analyse(src) {
    const f = {};
    f.lines = src.split('\n').length;
    f.depends = (src.match(/py-genlayer:(\w+)/) || [, 'none'])[1].slice(0, 12);
    f.header = (src.match(/^#\s*(v[\d.]+)/m) || [, ''])[1];
    f.classes = [...src.matchAll(/^class\s+(\w+)\s*\(\s*gl\.Contract|^class\s+(\w+)\s*\(\s*gl\.contract\.Contract/gm)].map((m) => m[1] || m[2]);
    f.llm = has(src, /exec_prompt\s*\(/);
    f.web = has(src, /gl\.nondet\.web\.|web\.render\s*\(|web\.get\s*\(|web\.request\s*\(|get_webpage\s*\(/);
    f.strict_eq = has(src, /strict_eq\s*\(/);
    f.comparative = has(src, /prompt_comparative\s*\(/);
    f.non_comparative = has(src, /prompt_non_comparative\s*\(/);
    f.run_nondet = has(src, /run_nondet\s*\(|run_nondet_default\s*\(/);
    f.run_nondet_unsafe = has(src, /run_nondet_unsafe\s*\(/);
    f.custom_validator = has(src, /def\s+\w*validator\w*\s*\(/) && f.run_nondet;
    f.nondet = f.llm || f.web;
    f.ep_any = f.strict_eq || f.comparative || f.non_comparative || f.run_nondet || f.run_nondet_unsafe;
    f.payable = has(src, /public\.write\.payable/);
    f.evm = has(src, /gl\.evm\.|contract_interface|emit_transfer/);
    f.cross = has(src, /get_contract_at\s*\(|gl\.ContractAt|\.emit\s*\(/);
    f.user_error = has(src, /UserError/);
    f.json_loads = has(src, /json\.loads\s*\(/);
    f.json_guard = f.json_loads && has(src, /except\s*(\(|json\.|ValueError|Exception|:)/);
    f.storage_bad = /^\s{4}\w+\s*:\s*(dict|list|set)\b/m.test(src) || /^\s{4}\w+\s*:\s*(Dict|List)\[/m.test(src);
    f.treemap = has(src, /TreeMap\[/);
    f.dynarray = has(src, /DynArray\[/);
    f.owner_check = has(src, /gl\.message\.sender_address|sender_account|message\.sender/);
    const M = methods(src);
    const pub = M.filter((m) => m.decos.some((d) => /gl\.public\./.test(d)));
    f.n_write = pub.filter((m) => m.decos.some((d) => /public\.write/.test(d))).length;
    f.n_view = pub.filter((m) => m.decos.some((d) => /public\.view/.test(d))).length;

    // Prompt-injection exposure: a public write method whose string parameter is interpolated
    // into an f-string inside the same method, in a contract that calls an LLM.
    const fence = /json\.dumps\(|<<<|>>>|-----|START|BEGIN|untrusted|UNTRUSTED|delimit|<user_input>|<input>/;
    f.inj = []; f.inj_fenced = [];
    f.url_param = [];
    for (const m of pub) {
      for (const p of m.params) {
        if (p.t && !/^str\b|^string/.test(p.t) && p.t !== '') continue;
        const re = new RegExp(`\\{\\s*(self\\.)?${p.n.replace(/[^\w]/g, '')}\\b[^}]*\\}`);
        const inF = /f["']/.test(m.body) && re.test(m.body);
        if (f.llm && inF) {
          (fence.test(m.body) ? f.inj_fenced : f.inj).push(`${m.name}(${p.n})`);
        }
        const urlRe = new RegExp(`(render|get|request)\\s*\\(\\s*${p.n.replace(/[^\w]/g, '')}\\b`);
        if (f.web && urlRe.test(m.body)) f.url_param.push(`${m.name}(${p.n})`);
      }
    }
    // LLM output fed to strict_eq: validators must reproduce the exact text.
    // Custom validator functions (run_nondet style): flag ones that never look at the leader's result
    // (rubber stamps: validators always agree, so the leader decides alone).
    const vfns = M.filter((m) => /valid/i.test(m.name) && m.params.some((p) => /leader|res/i.test(p.n)));
    f.n_validator_fns = vfns.length;
    f.rubber_stamp = vfns.filter((m) => {
      const lp = m.params.find((p) => /leader|res/i.test(p.n)); const body = m.body.replace(/#.*$/gm, '').trim();
      return /^return\s+True\s*$/.test(body) || !new RegExp(`\\b${lp.n}\\b`).test(body);
    }).map((m) => m.name);
    f.strict_on_llm = f.strict_eq && f.llm && !f.comparative && !f.non_comparative && !f.run_nondet;
    // Nondeterministic call outside any equivalence wrapper.
    f.unwrapped_nondet = f.nondet && !f.ep_any;
    f.norm = strip(src).length;
    return f;
  }

  const A = {};
  for (const [k, src] of Object.entries(E.codes)) A[k] = analyse(src);

  // Normalised-template grouping (comments/whitespace removed).
  const normKey = {};
  for (const [k, src] of Object.entries(E.codes)) normKey[k] = strip(src);
  const templ = {};
  for (const [k] of Object.entries(E.codes)) { const t = normKey[k]; templ[t] = templ[t] || []; templ[t].push(k); }

  const contracts = Object.entries(E.meta).filter(([, m]) => m.k);
  const byHash = {};
  for (const [a, m] of contracts) { (byHash[m.k] = byHash[m.k] || { c: 0, tx: 0, creators: new Set(), first: m.c }).c++; byHash[m.k].tx += m.n; byHash[m.k].creators.add(m.cr); if (m.c < byHash[m.k].first) byHash[m.k].first = m.c; }

  const feats = ['llm', 'web', 'nondet', 'ep_any', 'strict_eq', 'comparative', 'non_comparative', 'run_nondet', 'run_nondet_unsafe', 'custom_validator', 'payable', 'evm', 'cross', 'user_error', 'json_loads', 'json_guard', 'storage_bad', 'treemap', 'dynarray', 'owner_check', 'strict_on_llm', 'unwrapped_nondet'];
  const agg = { unique: {}, contracts: {}, txs: {} };
  for (const ft of feats) {
    agg.unique[ft] = Object.values(A).filter((a) => a[ft]).length;
    agg.contracts[ft] = contracts.filter(([, m]) => A[m.k][ft]).length;
    agg.txs[ft] = contracts.filter(([, m]) => A[m.k][ft]).reduce((s, [, m]) => s + m.n, 0);
  }
  agg.unique.rubber_stamp = Object.values(A).filter((a) => a.rubber_stamp.length).length;
  agg.unique.has_validator_fn = Object.values(A).filter((a) => a.n_validator_fns).length;
  agg.contracts.rubber_stamp = contracts.filter(([, m]) => A[m.k].rubber_stamp.length).length;
  agg.txs.rubber_stamp = contracts.filter(([, m]) => A[m.k].rubber_stamp.length).reduce((s, [, m]) => s + m.n, 0);
  const inj = (a) => a.inj.length > 0;
  agg.unique.injection_unfenced = Object.values(A).filter(inj).length;
  agg.contracts.injection_unfenced = contracts.filter(([, m]) => inj(A[m.k])).length;
  agg.txs.injection_unfenced = contracts.filter(([, m]) => inj(A[m.k])).reduce((s, [, m]) => s + m.n, 0);
  agg.unique.injection_fenced = Object.values(A).filter((a) => a.inj_fenced.length && !a.inj.length).length;
  agg.unique.url_param = Object.values(A).filter((a) => a.url_param.length).length;
  agg.contracts.url_param = contracts.filter(([, m]) => A[m.k].url_param.length).length;

  const cnt = (arr) => arr.reduce((o, x) => ((o[x] = (o[x] || 0) + 1), o), {});
  const llmUnique = Object.values(A).filter((a) => a.llm);
  const report = {
    generated: new Date().toISOString(),
    contracts_listed: E.list.length,
    contracts_with_code: contracts.length,
    unique_sources: Object.keys(E.codes).length,
    unique_normalised: Object.keys(templ).length,
    creators: new Set(contracts.map(([, m]) => m.cr)).size,
    total_txs_on_contracts: contracts.reduce((s, [, m]) => s + m.n, 0),
    tx_count_hist: cnt(contracts.map(([, m]) => (m.n <= 1 ? '1' : m.n <= 5 ? '2-5' : m.n <= 20 ? '6-20' : m.n <= 100 ? '21-100' : m.n <= 1000 ? '101-1000' : '>1000'))),
    deploys_by_day: cnt(contracts.map(([, m]) => (m.c || '').slice(0, 10))),
    sdk_versions: cnt(contracts.map(([, m]) => A[m.k].depends)),
    header_versions: cnt(contracts.map(([, m]) => A[m.k].header || '(none)')),
    feature_counts: agg,
    lines: (() => { const l = Object.values(A).map((a) => a.lines).sort((x, y) => x - y); return { p10: l[Math.floor(l.length * 0.1)], p50: l[Math.floor(l.length * 0.5)], p90: l[Math.floor(l.length * 0.9)], max: l[l.length - 1] }; })(),
    ep_mix_llm_unique: cnt(llmUnique.map((a) => [a.strict_eq && 'strict', a.comparative && 'comparative', a.non_comparative && 'non_comparative', a.run_nondet && 'run_nondet', a.run_nondet_unsafe && 'unsafe'].filter(Boolean).join('+') || 'none')),
    top_templates: Object.entries(byHash).sort((a, b) => b[1].c - a[1].c).slice(0, 25).map(([k, v]) => ({ k, contracts: v.c, txs: v.tx, creators: v.creators.size, first: v.first, classes: A[k].classes.join(','), lines: A[k].lines, llm: A[k].llm, web: A[k].web, inj: A[k].inj, ep: ['strict_eq', 'comparative', 'non_comparative', 'run_nondet', 'run_nondet_unsafe'].filter((x) => A[k][x]) })),
    top_by_activity: Object.entries(byHash).sort((a, b) => b[1].tx - a[1].tx).slice(0, 25).map(([k, v]) => ({ k, contracts: v.c, txs: v.tx, classes: A[k].classes.join(','), lines: A[k].lines, llm: A[k].llm, web: A[k].web, inj: A[k].inj, inj_fenced: A[k].inj_fenced, url_param: A[k].url_param, ep: ['strict_eq', 'comparative', 'non_comparative', 'run_nondet', 'run_nondet_unsafe'].filter((x) => A[k][x]) })),
    class_names: Object.entries(cnt(contracts.flatMap(([, m]) => A[m.k].classes))).sort((a, b) => b[1] - a[1]).slice(0, 40),
  };
  window.__eco_A = A;
  window.__eco_report = report;
  return report;
})();
