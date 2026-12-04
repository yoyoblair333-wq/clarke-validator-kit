// Reveal-timing collector: reads, read-only, the per-round commit and reveal events of GenLayer's
// chain 4221 (Bradbury deployment by default), keeping each log's block AND log index so the
// order of reveals inside a block is preserved (the earlier full-history scan dropped log index).
// Optionally it also reads block timestamps for the blocks that hold proposals, commits and reveals.
// RPC methods used: eth_chainId, eth_blockNumber, eth_getLogs, eth_getBlockByNumber. Nothing else.
//
// Used by index.html in a browser. Also loadable in Node (module.exports) for the tests.
'use strict';

const FORMAT = 'reveal-timing-collector/1';

const DEFAULTS = {
  rpc: 'https://rpc.testnet-chain.genlayer.com',
  chainId: 4221,
  consensus: '0x0f4f0e05475723790e4a2ed0598370783c300926', // Bradbury ConsensusMain
  staking: '0xce16862eaf10b97a0619bebb662991fb4a52e346', // Bradbury staking
  fromBlock: 690000,
  toBlock: 'latest',
  chunk: 20000,
  pauseMs: 350,
  timestamps: true,
  maxTimestampBlocks: 60000,
};

// topic0 -> name: keccak256 of the event signatures (re-derived in tests/test_collector.py).
const CONSENSUS_TOPICS = {
  '0xdab9102861c7483a187584d6371d88316f005af507982ccf95c110879f3ed5a5': 'NewTransaction',
  '0x1081f7638e5a02d916250da410b76a0821bdb2b09c574c0f237830409c37d0c8': 'TransactionActivated',
  '0xeeb84a2b70442f0f7263c2cc055eaaba369bc7f3d87dd784346cb4ed69679035': 'TransactionReceiptProposed',
  '0xc5dd23f5cc17858ca1e3d0f06cbcc78820753b0dd2fea89d03d0d842192c1531': 'VoteCommitted',
  '0xb61dd9b213508bbd8e6c89d7c254d830e0ed7e8cd5bd4163a167a47b12e46e81': 'AllVotesCommitted',
  '0x14d4bda97d7d28622aa0ad6e4d069bb9215b9e2346ecbdf2313b04121da0b68a': 'VoteRevealed',
  '0xf250caa116f9eac0e4e82d403f131ce0a520b6c232dbcbe270b3729b0aaca09e': 'TransactionAccepted',
  '0xb9f69df2250e1788b862d0715b1dad98b2a50311c017ebb71f6cd83de656b06d': 'TransactionUndetermined',
  '0x24196ec40f90671b7144e716978686b4f3c7d6b00b23da3971ef2b52af27d87f': 'TransactionFinalized',
  '0x42dd93d103ec25ce3ac597cec3f3aa55b91b52ffa90a04f9e14545f4543e7c48': 'TransactionLeaderRotated',
  '0xe51a41760ba25c8a4ac33894d5eb8698cf110a90d4e6f764fa0579ec8767b466': 'TransactionLeaderTimeout',
  '0x08e6523db104b48b6f1a359653498b9739ec31f6e03abb21e7acf4d73f0a48ff': 'AppealStarted',
  '0xb9adb9860846c6726d973e93f6d5994ba6aa797233e2d15851d42e9c68a5dd72': 'ValRepl',
  '0xf7861b60d3b514908b00c1461e500857f819123764586496fcddba2eb034c94c': 'ActRepl',
  '0xb98cc84d56c2b022674167069cdec37b63dda2f205cae1c0e3ea4584cca0dcc5': 'LeaderRepl',
};
const STAKING_TOPICS = {
  '0x98f021e0ecab7c38e92fb55a25d5d8d422d82e26b170cee83568d7d6221353af': 'EpochAdvance',
  '0xa627246e5775111863fbcde9461dd14307b2830d3cbe4c384728da5bb175fbe0': 'ValidatorSlash',
};
// Blocks whose timestamps are worth reading: the steps of a round.
const TIMED = new Set(['TransactionActivated', 'TransactionReceiptProposed', 'VoteCommitted', 'AllVotesCommitted', 'VoteRevealed']);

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
async function scan(opts, address, topicMap, sink, st, onProgress, sleep, phase) {
  const topics = [Object.keys(topicMap)];
  let size = opts.chunk;
  let from = st.from;
  while (from <= st.to) {
    if (st.stop) return false;
    const to = Math.min(st.to, from + size - 1);
    const r = await rpcCall(opts.fetch, opts.rpc, 'eth_getLogs',
      [{ address, fromBlock: hex(from), toBlock: hex(to), topics }]);
    if (r.error || !Array.isArray(r.result)) {
      const msg = r.error ? r.error.message : 'no result';
      st.errors.push([address, from, to, msg]);
      if (size > 50) { size = Math.max(50, Math.floor(size / 2)); await sleep(1200); continue; }
      st.gaps.push([address, from, to, msg]);
      from = to + 1; continue;
    }
    for (const l of r.result) sink.push(compact(l, topicMap));
    if (r.result.length > 5000 && size > 250) size = Math.floor(size / 2);
    else if (r.result.length < 1500 && size < opts.chunk) size = Math.min(opts.chunk, size * 2);
    from = to + 1;
    if (onProgress) onProgress({ phase, block: to, head: st.to, logs: sink.length, chunk: size });
    await sleep(opts.pauseMs);
  }
  return true;
}

async function readTimestamps(opts, consensus, st, onProgress, sleep) {
  const want = [...new Set(consensus.filter((l) => TIMED.has(l[2])).map((l) => l[0]))].sort((a, b) => a - b);
  const blocks = want.slice(0, opts.maxTimestampBlocks);
  const out = {};
  let i = 0;
  for (const b of blocks) {
    if (st.stop) break;
    let r = null;
    for (let attempt = 0; attempt < 3 && !(r && r.result); attempt++) {
      r = await rpcCall(opts.fetch, opts.rpc, 'eth_getBlockByNumber', [hex(b), false]);
      if (!(r && r.result)) await sleep(800 * (attempt + 1));
    }
    if (r && r.result && r.result.timestamp) out[b] = parseInt(r.result.timestamp, 16);
    else st.ts_missing.push(b);
    i += 1;
    if (onProgress && i % 25 === 0) onProgress({ phase: 'timestamps', block: i, head: blocks.length, logs: i, chunk: 1 });
    await sleep(Math.max(40, Math.floor(opts.pauseMs / 5)));
  }
  return { ts: out, wanted: want.length, capped: want.length > blocks.length };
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
  const st = opts.state || {};
  Object.assign(st, { from, to, errors: [], gaps: [], ts_missing: [], stop: !!st.stop });
  const consensus = [];
  const staking = [];
  await scan(opts, opts.consensus, CONSENSUS_TOPICS, consensus, st, onProgress, sleep, 'consensus');
  st.from = from;
  if (!st.stop) await scan(opts, opts.staking, STAKING_TOPICS, staking, st, onProgress, sleep, 'staking');
  let ts = { ts: {}, wanted: 0, capped: false };
  if (!st.stop && opts.timestamps) ts = await readTimestamps(opts, consensus, st, onProgress, sleep);
  return {
    format: FORMAT,
    meta: {
      rpc: opts.rpc, chain_id_reported: chain.result ? parseInt(chain.result, 16) : null,
      chain_id_expected: opts.chainId, consensus: opts.consensus, staking: opts.staking,
      from_block: from, to_block: to, head_at_start: head, started, finished: new Date().toISOString(),
      complete: !st.stop && st.gaps.length === 0, stopped_early: !!st.stop,
      topics: { consensus: CONSENSUS_TOPICS, staking: STAKING_TOPICS },
      columns: ['block', 'logIndex', 'event', 'indexed_topics', 'data'],
      timestamp_blocks_wanted: ts.wanted, timestamp_blocks_read: Object.keys(ts.ts).length,
      timestamps_capped: ts.capped,
    },
    errors: st.errors, gaps: st.gaps, timestamps_missing: st.ts_missing,
    consensus, staking, block_timestamps: ts.ts,
  };
}

if (typeof module !== 'undefined') {
  module.exports = { collect, DEFAULTS, CONSENSUS_TOPICS, STAKING_TOPICS, FORMAT, compact };
}
