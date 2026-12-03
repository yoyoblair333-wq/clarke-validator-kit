// Run in a browser console (the public RPC is rate-limited; about 4 requests/second with back-off).
//
// What this script does:
//   inspect(proxy, head)  per proxy: ERC-1967 implementation/admin/beacon slots, code, owner(), pendingOwner(),
//                         the logs Upgraded, OwnershipTransferred, OwnershipTransferStarted, RoleGranted,
//                         RoleRevoked, AdminChanged, Initialized over blocks 0..head, then the admin named in
//                         the first AdminChanged, whether the admin slot equals it, whether the proxy code
//                         embeds it, the admin's owner() and the code of that owner.
//   facets(staking, head) FacetSet logs for a staking contract over blocks 0..head (count, distinct blocks, last block).
//   roleCheck(staking, account)  hasRole(ROLE, account) for the unnamed role.
// What it does not do (run by hand, listed in data/followup_reads.csv): finding each deployer, reading the
// two upgrade transactions and their receipts, selector scans of implementation bytecode, the executor's
// logs and getMinDelay(), the controller contracts' proxy admins, nonces, and role-name guessing.
//
// Every failed request is recorded in o.failed. A result with a non-empty o.failed is incomplete:
// a missing log chunk could hide an Upgraded or FacetSet event, so do not count from it.
//
// History: an earlier version had a wrong constant for the ERC-1967 admin slot and always read zero.
// The value below is keccak256("eip1967.proxy.admin") - 1.
const RPC = 'https://rpc.testnet-chain.genlayer.com/';
const SLOT = { impl: '0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc',
  admin: '0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103',
  beacon: '0xa3f0ad74e5423aebfd80d3ef4346578335a9a72aeaee59ff6cb3582b35133d50' };
const TOPIC = { Upgraded: '0xbc7cd75a20ee27fd9adebab32041f755214dbc6bffa90cc0225b39da2e5c2d3b',
  OwnershipTransferred: '0x8be0079c531659141344cd1fd0a4f28419497f9722a3daafe3b4186f6b6457e0',
  OwnershipTransferStarted: '0x38d16b8cac22d99fc7c124b9cd0de2d3fa1faef420bfe791d8c362d765e22700',
  RoleGranted: '0x2f8788117e7eff1d82e926ec794901d17c78024a50270940304540a733656f0d',
  RoleRevoked: '0xf6391f5c32d9c69d2a47ea670b442974b53935d1edc7fd64eb21e047a839171b',
  AdminChanged: '0x7e644d79422f17c01e4894b5f4f588d331ebfa28653d42ae832dc59e38c9798f',
  Initialized: '0xc7f505b2f371ae2175ee4913f4499e1f2633a7b5936321eed1cdaeb6115181d2' };
const FACET_SET = '0xa730c19ce8d967dc1d8a5f5ca85e2a607ce6bb270368f1ad107fc377db46a8c0'; // FacetSet(bytes4,address)
const ROLE = '0x155e7f76c52e49fe8308e62eabe3ce449c978443b7d8beb86992427229ec386f';      // name unknown
const SEL = { owner: '0x8da5cb5b', pendingOwner: '0xe30c3978', hasRole: '0x91d14854' };
const CHUNK = 200000;
let id = 1; const sleep = ms => new Promise(r => setTimeout(r, ms));
const isErr = r => r && typeof r === 'object' && !Array.isArray(r) && 'error' in r;
const addr = word => '0x' + word.slice(-40).toLowerCase();

async function call(method, params) {
  for (let t = 0; t < 8; t++) {
    await sleep(250);
    try {
      const r = await fetch(RPC, { method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ jsonrpc: '2.0', id: id++, method, params }) });
      const j = await r.json();
      if (j.error) { if (/rate/i.test(j.error.message)) { await sleep(2500 * (t + 1)); continue; } return { error: j.error.message }; }
      return j.result;
    } catch (e) { await sleep(2500 * (t + 1)); }
  }
  return { error: 'gave up' };
}

// Read one value; on failure note it in o.failed and return null.
async function read(o, label, method, params) {
  const r = await call(method, params);
  if (isErr(r)) { o.failed.push({ label, error: r.error }); return null; }
  return r;
}

// Fetch logs in chunks; every failed chunk is recorded with its block range.
async function logs(o, address, topics, head) {
  const out = [];
  for (let f = 0; f <= head; f += CHUNK) {
    const to = Math.min(head, f + CHUNK - 1);
    const r = await call('eth_getLogs', [{ address, fromBlock: '0x' + f.toString(16), toBlock: '0x' + to.toString(16), topics }]);
    if (Array.isArray(r)) out.push(...r);
    else o.failed.push({ label: 'eth_getLogs', from: f, to, error: isErr(r) ? r.error : 'unexpected response' });
  }
  return out;
}

async function inspect(proxy, head) {
  const o = { proxy, failed: [] };
  o.impl = await read(o, 'implSlot', 'eth_getStorageAt', [proxy, SLOT.impl, 'latest']);
  o.adminSlot = await read(o, 'adminSlot', 'eth_getStorageAt', [proxy, SLOT.admin, 'latest']);
  o.beacon = await read(o, 'beaconSlot', 'eth_getStorageAt', [proxy, SLOT.beacon, 'latest']);
  o.code = await read(o, 'code', 'eth_getCode', [proxy, 'latest']);
  o.owner = await read(o, 'owner', 'eth_call', [{ to: proxy, data: SEL.owner }, 'latest']);
  o.pendingOwner = await read(o, 'pendingOwner', 'eth_call', [{ to: proxy, data: SEL.pendingOwner }, 'latest']);
  o.logs = await logs(o, proxy, [Object.values(TOPIC)], head);
  o.upgradedEvents = o.logs.filter(l => l.topics[0] === TOPIC.Upgraded).length;   // includes the one at creation
  const ac = o.logs.find(l => l.topics[0] === TOPIC.AdminChanged);
  if (ac) {
    o.proxyAdmin = addr(ac.data);                                                // second data word
    o.adminSlotEqualsProxyAdmin = o.adminSlot ? addr(o.adminSlot) === o.proxyAdmin : null;
    o.proxyAdminInCode = o.code ? o.code.toLowerCase().includes(o.proxyAdmin.slice(2)) : null;
    o.proxyAdminOwner = await read(o, 'proxyAdminOwner', 'eth_call', [{ to: o.proxyAdmin, data: SEL.owner }, 'latest']);
    if (o.proxyAdminOwner) o.proxyAdminOwnerCode = await read(o, 'proxyAdminOwnerCode', 'eth_getCode', [addr(o.proxyAdminOwner), 'latest']);
  }
  return o;
}

async function facets(staking, head) {
  const o = { staking, failed: [] };
  const l = await logs(o, staking, [FACET_SET], head);
  const blocks = [...new Set(l.map(x => parseInt(x.blockNumber, 16)))].sort((a, b) => a - b);
  o.facetSetEvents = l.length; o.distinctBlocks = blocks.length; o.lastBlock = blocks.length ? blocks[blocks.length - 1] : null;
  return o;
}

async function roleCheck(staking, account) {
  const o = { staking, account, failed: [] };
  const data = SEL.hasRole + ROLE.slice(2) + account.slice(2).toLowerCase().padStart(64, '0');
  const r = await read(o, 'hasRole', 'eth_call', [{ to: staking, data }, 'latest']);
  o.hasRole = r === null ? null : BigInt(r) === 1n;
  return o;
}

// usage (rows = data/contracts.csv):
//   const head = parseInt(await call('eth_blockNumber', []), 16);
//   for (const p of rows.map(r => r.proxy)) results.push(await inspect(p, head));
//   for (const r of rows.filter(r => r.kind === 'staking')) {
//     facetResults.push(await facets(r.proxy, head));
//     roleResults.push(await roleCheck(r.proxy, r.deployer_eoa));
//     roleResults.push(await roleCheck(r.proxy, r.proxy_admin_owner_and_contract_owner));
//   }
//   then check that every result has failed.length === 0 before counting anything.
