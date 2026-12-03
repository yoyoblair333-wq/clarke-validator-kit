// Collect every consensus event ever emitted by the three GenLayer deployments on chain 4221.
// Paste into the console of the Clarke Explorer (https://yoyoblair333-wq.github.io/clarke-network-dashboard/explorer.html),
// which exposes window.clarkeExplorer.deployments. Takes ~5 minutes; result in window.__full.logs as
// [deployment(0 clarke,1 bradbury,2 d3), block, event, txId, topic2, topic3, data].
const EV = {"0xf7861b60d3b514908b00c1461e500857f819123764586496fcddba2eb034c94c":"ActRepl","0xb61dd9b213508bbd8e6c89d7c254d830e0ed7e8cd5bd4163a167a47b12e46e81":"AllCommitted","0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff":"Appeal","0x1c717affb0f2d0bd7bccd509af90bc762d34bc45ad812ef154a3f5efdae1ca6b":"LeaderIdle","0xdab9102861c7483a187584d6371d88316f005af507982ccf95c110879f3ed5a5":"New","0x6ae3550300804fa352835a3e1279593d83ce88e20c9feb43302db45b1d89e6c9":"IdleAccepted","0xf250caa116f9eac0e4e82d403f131ce0a520b6c232dbcbe270b3729b0aaca09e":"Accepted","0x1081f7638e5a02d916250da410b76a0821bdb2b09c574c0f237830409c37d0c8":"Activated","0x0a94f6cf3e473cb72e765b24d1365bfcbef8d31a73215bb27e50df39757f578a":"Cancelled","0x24196ec40f90671b7144e716978686b4f3c7d6b00b23da3971ef2b52af27d87f":"Finalized","0xb98cc84d56c2b022674167069cdec37b63dda2f205cae1c0e3ea4584cca0dcc5":"LeaderRepl","0x42dd93d103ec25ce3ac597cec3f3aa55b91b52ffa90a04f9e14545f4543e7c48":"LeaderRot","0xe51a41760ba25c8a4ac33894d5eb8698cf110a90d4e6f764fa0579ec8767b466":"LeaderTimeout","0xeeb84a2b70442f0f7263c2cc055eaaba369bc7f3d87dd784346cb4ed69679035":"Proposed","0xb9f69df2250e1788b862d0715b1dad98b2a50311c017ebb71f6cd83de656b06d":"Undetermined","0xb3a6dcf1e56feb92caee0711bfd92afd8d3676f66a059b62cc0e4ab5dc461bf8":"TribReveal","0xb9adb9860846c6726d973e93f6d5994ba6aa797233e2d15851d42e9c68a5dd72":"ValRepl","0xc5dd23f5cc17858ca1e3d0f06cbcc78820753b0dd2fea89d03d0d842192c1531":"Committed","0x14d4bda97d7d28622aa0ad6e4d069bb9215b9e2346ecbdf2313b04121da0b68a":"Revealed"};
window.__full = { done: false, logs: [], errs: [], pos: null };
(async () => {
  const F = window.__full; const D = window.clarkeExplorer.deployments; const addr = ['clarke', 'bradbury', 'd3'].map((n) => D[n].main.toLowerCase());
  const call = async (m, p) => { const c = new AbortController(); const t = setTimeout(() => c.abort(), 25000); try { return await fetch('https://rpc.testnet-chain.genlayer.com', { method: 'POST', signal: c.signal, headers: { 'content-type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: m, params: p }) }).then((r) => r.json()); } catch (e) { return { error: { message: String(e) } }; } finally { clearTimeout(t); } };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const head = parseInt((await call('eth_blockNumber', [])).result); let size = 20000;
  for (let from = 0; from <= head;) {
    const to = Math.min(head, from + size - 1);
    const r = await call('eth_getLogs', [{ address: addr, fromBlock: '0x' + from.toString(16), toBlock: '0x' + to.toString(16), topics: [Object.keys(EV)] }]);
    if (r.error) { F.errs.push([from, size, r.error.message]); if (size > 250) size = Math.floor(size / 2); await sleep(1200); continue; }
    for (const l of r.result) {
      const e = EV[l.topics[0]]; let d = '';
      if (e === 'Revealed') d = [0, 1, 2].map((i) => parseInt(l.data.slice(2 + 64 * i, 66 + 64 * i), 16)).join(','); // voteType,isLastVote,result
      else if (['Proposed', 'Appeal', 'ValRepl', 'TribReveal', 'AllCommitted'].includes(e)) d = l.data;
      F.logs.push([addr.indexOf(l.address.toLowerCase()), parseInt(l.blockNumber), e, l.topics[1] || '', (l.topics[2] || '').slice(26), (l.topics[3] || '').slice(26), d]);
    }
    F.pos = [from, to]; if (r.result.length < 1500 && size < 20000) size = Math.min(20000, size * 2); if (r.result.length > 6000) size = Math.max(250, Math.floor(size / 2));
    from = to + 1; await sleep(350);
  }
  F.done = true;
})();
