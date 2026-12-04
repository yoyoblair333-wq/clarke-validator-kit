// Jury-fairness collector: reads the raw consensus and staking logs that the jury-fairness
// analysis needs from GenLayer's chain 4221 (Bradbury deployment by default) and saves them
// as one JSON file. Read-only: it only calls eth_blockNumber and eth_getLogs. It sends no
// transactions, needs no wallet and stores nothing but the logs.
//
// Used by index.html in a browser. Also loadable in Node (module.exports) for the tests.
'use strict';

const FORMAT = 'jury-fairness-collector/1';

const DEFAULTS = {
  rpc: 'https://rpc.testnet-chain.genlayer.com',
  chainId: 4221,
  consensus: '0x0f4f0e05475723790e4a2ed0598370783c300926', // Bradbury ConsensusMain
  staking: '0xce16862eaf10b97a0619bebb662991fb4a52e346', // Bradbury staking
  fromBlock: 690000,
  toBlock: 'latest',
  chunk: 20000,
  pauseMs: 350,
};

// topic0 -> name. keccak256 of the genlayer-js 2.2.0 ABI signatures (checked in tests/).
// The three *Repl topics are the replacement events the full-history study saw on chain.
const CONSENSUS_TOPICS = {
  '0x1081f7638e5a02d916250da410b76a0821bdb2b09c574c0f237830409c37d0c8': 'TransactionActivated',
  '0xeeb84a2b70442f0f7263c2cc055eaaba369bc7f3d87dd784346cb4ed69679035': 'TransactionReceiptProposed',
  '0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff': 'AppealStarted',
  '0x42dd93d103ec25ce3ac597cec3f3aa55b91b52ffa90a04f9e14545f4543e7c48': 'TransactionLeaderRotated',
  '0xc020b52f69a26a689672e74966339c62c123466b0023f573a2b2651fe0b07c54': 'TransactionIdleValidatorReplaced',
  '0xb9adb9860846c6726d973e93f6d5994ba6aa797233e2d15851d42e9c68a5dd72': 'ValRepl',
  '0xf7861b60d3b514908b00c1461e500857f819123764586496fcddba2eb034c94c': 'ActRepl',
  '0xb98cc84d56c2b022674167069cdec37b63dda2f205cae1c0e3ea4584cca0dcc5': 'LeaderRepl',
  '0xdab9102861c7483a187584d6371d88316f005af507982ccf95c110879f3ed5a5': 'NewTransaction',
  '0xe51a41760ba25c8a4ac33894d5eb8698cf110a90d4e6f764fa0579ec8767b466': 'TransactionLeaderTimeout',
};
const STAKING_TOPICS = {
  '0x98f021e0ecab7c38e92fb55a25d5d8d422d82e26b170cee83568d7d6221353af': 'EpochAdvance',
  '0x83a4d1d5fed63cb49275488e05bc88ce0504f7542a75a6568e8922cbbe777505': 'ValidatorPrime',
  '0x2b7297b31452d0a13e57c605870ec3c9b4ac6ef33e5cbae7a0f00bc2a3e96782': 'ValidatorJoin',
  '0x1ed371ca1748e85e2d9554206ef61b0e69b21d41f30b4d4987d7b006fb4801cc': 'ValidatorDeposit',
  '0xa627246e5775111863fbcde9461dd14307b2830d3cbe4c384728da5bb175fbe0': 'ValidatorSlash',
  '0xe815bd2d7799009532f4f9795d54d49b1d5616664b7416a3ecc10afb0071056e': 'ValidatorExit',
};

function hex(n) { return '0x' + n.toString(16); }

function compact(log, names) {
  // [block, logIndex, name, topics[1..], data]
  return [parseInt(log.blockNumber, 16), parseInt(log.logIndex, 16), names[log.topics[0]] || log.topics[0],
    log.topics.slice(1), log.data];
}

async function rpcCall(fetchFn, url, method, params, timeoutMs) {
  const ctl = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timer = ctl ? setTimeout(() => ctl.abort(), timeoutMs || 25000) : null;
  try {
    const r = await fetchFn(url, {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }),
      signal: ctl ? ctl.signal : undefined,
    });
    return await r.json();
  } catch (e) {
    return { error: { message: String(e) } };
  } finally { if (timer) clearTimeout(timer); }
}

// Walk [from, to] in adaptive chunks for one contract and one topic set.
async function scan(opts, address, topicMap, sink, state, onProgress, sleep) {
  const topics = [Object.keys(topicMap)];
  let size = opts.chunk;
  let from = state.from;
  while (from <= state.to) {
    if (state.stop) return false;
    const to = Math.min(state.to, from + size - 1);
    const r = await rpcCall(opts.fetch, opts.rpc, 'eth_getLogs',
      [{ address, fromBlock: hex(from), toBlock: hex(to), topics }]);
    if (r.error || !Array.isArray(r.result)) {
      const msg = r.error ? r.error.message : 'no result';
      state.errors.push([address, from, to, msg]);
      if (size > 50) { size = Math.max(50, Math.floor(size / 2)); await sleep(1200); continue; }
      state.gaps.push([address, from, to, msg]); // give up on this small range, record the gap
      from = to + 1; continue;
    }
    for (const l of r.result) sink.push(compact(l, topicMap));
    if (r.result.length > 5000 && size > 250) size = Math.floor(size / 2);
    else if (r.result.length < 1500 && size < opts.chunk) size = Math.min(opts.chunk, size * 2);
    from = to + 1;
    if (onProgress) onProgress({ address, block: to, head: state.to, logs: sink.length, chunk: size });
    await sleep(opts.pauseMs);
  }
  return true;
}

async function collect(userOpts, onProgress) {
  const opts = Object.assign({}, DEFAULTS, userOpts || {});
  opts.fetch = opts.fetch || (typeof fetch !== 'undefined' ? fetch.bind(globalThis) : null);
  const sleep = opts.sleep || ((ms) => new Promise((r) => setTimeout(r, ms)));
  const started = new Date().toISOString();
  const chain = await rpcCall(opts.fetch, opts.rpc, 'eth_chainId', []);
  const headR = await rpcCall(opts.fetch, opts.rpc, 'eth_blockNumber', []);
  if (!headR.result) throw new Error('eth_blockNumber failed: ' + JSON.stringify(headR.error || headR));
  const head = parseInt(headR.result, 16);
  const to = opts.toBlock === 'latest' ? head : Math.min(head, parseInt(opts.toBlock, 10));
  const from = parseInt(opts.fromBlock, 10);
  // `opts.state` lets the page stop a run (set state.stop = true) and watch errors live.
  const st = opts.state || {};
  Object.assign(st, { from, to, errors: [], gaps: [], stop: !!st.stop });
  const consensus = [];
  const staking = [];
  await scan(opts, opts.consensus, CONSENSUS_TOPICS, consensus, st, onProgress, sleep);
  st.from = from;
  if (!st.stop) await scan(opts, opts.staking, STAKING_TOPICS, staking, st, onProgress, sleep);
  return {
    format: FORMAT,
    meta: {
      rpc: opts.rpc, chain_id_reported: chain.result ? parseInt(chain.result, 16) : null,
      chain_id_expected: opts.chainId, consensus: opts.consensus, staking: opts.staking,
      from_block: from, to_block: to, head_at_start: head, started, finished: new Date().toISOString(),
      complete: !st.stop && st.gaps.length === 0, stopped_early: !!st.stop,
      topics: { consensus: CONSENSUS_TOPICS, staking: STAKING_TOPICS },
      columns: ['block', 'logIndex', 'event', 'indexed_topics', 'data'],
    },
    errors: st.errors, gaps: st.gaps, consensus, staking,
  };
}

if (typeof module !== 'undefined') {
  module.exports = { collect, DEFAULTS, CONSENSUS_TOPICS, STAKING_TOPICS, FORMAT, compact };
}
