// Collect every event emitted by the three staking contracts on chain 4221 (about 1 minute).
// Paste into the console of the Clarke Explorer page (it exposes window.clarkeExplorer.deployments).
// Result: window.__stk.logs = [deployment(0 clarke,1 bradbury,2 d3), block, topic0, data, indexed topics].
// Event signatures are in genlayer-js (staking ABI): ValidatorJoin, ValidatorDeposit, ValidatorExit, DelegatorJoin,
// DelegatorExit, ValidatorPrime(validator,epoch,validatorRewards,delegatorRewards,feeRewards,feePenalties),
// ValidatorSlash(validator,validatorSlashing,delegatorSlashing,epoch), ValidatorBannedIdleness(validator,txId,bannedAt,bannedUntil),
// EpochAdvance, InflationReceived(amount,epoch), SetValidatorWeightParams(alpha,beta).
window.__stk = { done: false, logs: [], errs: [] };
(async () => {
  const F = window.__stk; const D = window.clarkeExplorer.deployments; const addr = ['clarke', 'bradbury', 'd3'].map((n) => D[n].staking.toLowerCase());
  const call = (m, p) => fetch('https://rpc.testnet-chain.genlayer.com', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: m, params: p }) }).then((r) => r.json()).catch((e) => ({ error: { message: String(e) } }));
  const head = parseInt((await call('eth_blockNumber', [])).result); let size = 20000;
  for (let from = 0; from <= head;) {
    const to = Math.min(head, from + size - 1);
    const r = await call('eth_getLogs', [{ address: addr, fromBlock: '0x' + from.toString(16), toBlock: '0x' + to.toString(16) }]);
    if (r.error) { F.errs.push([from, r.error.message]); if (size > 250) size = Math.floor(size / 2); await new Promise((x) => setTimeout(x, 1200)); continue; }
    for (const l of r.result) F.logs.push([addr.indexOf(l.address.toLowerCase()), parseInt(l.blockNumber), l.topics[0], l.data, l.topics.slice(1)]);
    from = to + 1; await new Promise((x) => setTimeout(x, 350));
  }
  F.done = true;
})();
