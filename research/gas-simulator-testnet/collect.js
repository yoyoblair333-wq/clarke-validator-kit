// Collect GenLayer fee settlements from the public testnet RPC.
//
// Run in the browser console of the Clarke Explorer (it exposes live viem + genlayer-js clients
// as `window.clarkeExplorer`, with the RPC rate-limit queue already applied):
//   https://yoyoblair333-wq.github.io/clarke-network-dashboard/explorer.html
// Paste this file and wait for `__scan.done === true` (about 25 min on the public RPC). Then run
//   copy(exportCompact())   and save the clipboard as data/settlements.compact.json
//
// What it gathers, per finalizeTransaction call (selector 0xd99bf203) in the last N blocks:
//  - fp:    FeesProcessor payout events (topic 0x1a575cc1…): round, recipient, amount, isLeaderFee
//  - other: any other FeesProcessor events (burns/penalties, if any)
//  - fm:    FeeManager event 0x6f494c1f… (5 words; GEN-denominated amounts)
//  - pay:   ConsensusMain event 0x392b13f0… (address[] + uint256[] GEN transfers)
//  - g:     the GenLayer transaction's consensus record via genlayer-js getTransaction
//           (deployment, status, result, validators, votes, leader index, rounds)
const N = 4000n;
const X = window.clarkeExplorer; const c = X.client;
window.__scan = { done: false, blocks: 0, fins: [], recs: [], err: [] };
const W = (d) => { const h = d.slice(2); const o = []; for (let i = 0; i < h.length; i += 64) o.push(BigInt('0x' + h.slice(i, i + 64))); return o; };
const FP = '0x1a575cc1f7b2b31ad5fb04f26577fa4778772142c5a3af8b89647a512b5c1fc3';
const FEES_PROCESSOR = '0x0c74ac5e70e07c5e10ec8c8fc6d852f36f944ea4';
(async () => {
  const head = await c.getBlockNumber(); const step = 20n;
  for (let s = head; s > head - N; s -= step) {
    const nums = []; for (let i = 0n; i < step; i++) nums.push(s - i);
    const blocks = await Promise.all(nums.map((n) => c.getBlock({ blockNumber: n, includeTransactions: true }).catch(() => null)));
    for (const b of blocks) { if (!b) continue; __scan.blocks++; for (const t of b.transactions) if (t.input.startsWith('0xd99bf203')) __scan.fins.push({ hash: t.hash, txId: '0x' + t.input.slice(10, 74), to: t.to.toLowerCase(), block: Number(b.number) }); }
  }
  const seen = new Set();
  for (const f of __scan.fins) {
    try {
      const rc = await c.getTransactionReceipt({ hash: f.hash });
      const fp = rc.logs.filter((l) => l.topics[0] === FP).map((l) => { const w = W(l.data); return { round: Number(BigInt(l.topics[2])), to: '0x' + l.topics[3].slice(26), amt: w[0].toString(), flag: w[1].toString() }; });
      const other = rc.logs.filter((l) => l.address.toLowerCase() === FEES_PROCESSOR && l.topics[0] !== FP).map((l) => ({ sig: l.topics[0].slice(0, 10), topics: l.topics.slice(1), w: W(l.data).map(String) }));
      const fm = rc.logs.filter((l) => l.topics[0] === '0x6f494c1f6b042b6663e26cd9411c8d680a895c8b428c5b96fa69a5a4fc0da64d').map((l) => W(l.data).map(String));
      const pay = rc.logs.filter((l) => l.topics[0] === '0x392b13f021cc536b61a138f48b126b4cde62c7dfbf30f4afc6472315d9861ce2').map((l) => W(l.data).map((x) => x.toString(16)));
      const sigs = [...new Set(rc.logs.map((l) => l.address.slice(0, 10) + ':' + l.topics[0].slice(0, 10)))];
      let g = null;
      if (!seen.has(f.txId)) {
        seen.add(f.txId);
        const net = Object.values(X.deployments).find((n) => n.main.toLowerCase() === f.to)?.key || 'bradbury';
        try {
          const t = await X.deployments[net].gl.getTransaction({ hash: f.txId }); const lr = t.lastRound || {};
          g = { net, status: t.statusName, result: t.resultName, exec: t.txExecutionResultName, rounds: t.numOfRounds, init: String(t.numOfInitialValidators), leaderIndex: lr.leaderIndex, round: lr.round, appealBond: lr.appealBond, rot: lr.rotationsLeft, vals: (lr.roundValidators || []).map((a) => a.toLowerCase()), votes: lr.validatorVotes, consumed: (t.consumedValidators || []).length, sender: String(t.sender).toLowerCase() };
        } catch (e) { g = { err: String(e.shortMessage || e.message).slice(0, 120) }; }
      }
      __scan.recs.push({ ...f, gas: rc.gasUsed.toString(), fp, other, fm, pay, sigs, g });
    } catch (e) { __scan.err.push(String(e.message).slice(0, 100)); }
  }
  __scan.done = true;
})();

// Compact export consumed by compare.py: one line per GenLayer transaction.
// txId(prefix)|deployment|result|leaderIndex|lastRoundVotes|payouts|burns|bonds|sender
// refs = position in the last round's validator list, or xN for any other address.
window.exportCompact = () => {
  const by = new Map(); for (const r of __scan.recs) { if (!by.has(r.txId)) by.set(r.txId, []); by.get(r.txId).push(r); }
  const extra = []; const lines = []; const unknown = {};
  for (const [tx, rs] of by) {
    const g = rs.find((r) => r.g)?.g; if (!g || g.err) continue;
    const pay = []; const burn = []; const bond = [];
    for (const r of rs) {
      for (const p of r.fp) pay.push([p.round, p.to, Number(p.amt), Number(p.flag)]);
      for (const o of r.other) {
        if (o.sig === '0xb53a9a42') burn.push([Number(BigInt(o.topics[1])), '0x' + o.topics[2].slice(26), Number(o.w[0])]);
        else if (o.sig === '0xa013a557') bond.push([Number(BigInt(o.topics[1])), '0x' + o.topics[2].slice(26), Number(o.w[0])]);
        else unknown[o.sig] = (unknown[o.sig] || 0) + 1;
      }
    }
    if (!pay.length) continue;
    const ref = (a) => { a = a.toLowerCase(); const k = g.vals.indexOf(a); if (k >= 0) return k; let e = extra.indexOf(a); if (e < 0) { extra.push(a); e = extra.length - 1; } return 'x' + e; };
    lines.push([tx.slice(0, 18), g.net[0], g.result === 'MAJORITY_AGREE' ? 'A' : g.result, Number(g.leaderIndex), g.votes.join(''),
      pay.map((p) => [p[0], ref(p[1]), p[2], p[3]].join(':')).join(','), burn.map((b) => [b[0], ref(b[1]), b[2]].join(':')).join(','),
      bond.map((b) => [b[0], ref(b[1]), b[2]].join(':')).join(','), ref(g.sender)].join('|'));
  }
  const blocks = __scan.recs.map((r) => r.block);
  return JSON.stringify({ meta: { window: `blocks ${Math.min(...blocks)}-${Math.max(...blocks)}`, finalize_calls: __scan.recs.length,
    deployments: [...new Set(__scan.recs.map((r) => r.g?.net).filter(Boolean))], unknown_fee_events: unknown, collected: new Date().toISOString() }, n_extra: extra.length, txs: lines });
};
