// Builds test/fixtures/chain-4221.json: a SYNTHETIC recording of chain-4221 JSON-RPC answers for the unit and
// protocol tests (the chain RPC is not reachable from the build machine). Raw logs are encoded from the genlayer-js
// 2.2.0 ABIs exactly as the dashboard's test/validator.test.mjs does, from the dashboard's hand-built scenario
// (test/fixtures/dash/validator-scenario.json); the contract source and schema are the dashboard's
// test/fixtures/dash/contracts.json. Every eth_call answer is ABI-encoded from the same SDK ABIs.
// Values that are not in those files (block timestamps, minimum stakes, other validators' stakes, fee-manager prices,
// the stored transaction records) are made up for the tests and listed in `_synthetic`.
// Run: node scripts/make-chain-fixture.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import { encodeAbiParameters, encodeEventTopics, encodeFunctionData, encodeFunctionResult, toEventSelector, toFunctionSelector, pad, parseEther, toHex } from 'viem';
import { testnetBradbury } from 'genlayer-js/chains';
import { abi as SDK_ABI } from 'genlayer-js';
import { DEPLOYMENTS } from '../src/vendor/dash/chooser/core.mjs';
import { ADDR } from '../src/vendor/dash/consensus/core.mjs';
import { ABI as CABI, DEPLOYMENTS as CDEP, encodeLight, encodeAddressManager, encodeGetAddress, encodeCodeB64 } from '../src/vendor/dash/contracts/core.mjs';

const here = (p) => new URL(p, import.meta.url);
const FX = JSON.parse(readFileSync(here('../test/fixtures/dash/validator-scenario.json')));
const CX = JSON.parse(readFileSync(here('../test/fixtures/dash/contracts.json')));
const STK_ABI = testnetBradbury.stakingContract.abi; const MAIN_ABI = testnetBradbury.consensusMainContract.abi; const WALLET = SDK_ABI.VALIDATOR_WALLET_ABI;
const BR = DEPLOYMENTS.bradbury; const G = (n) => parseEther(String(n)); const hex = (n) => '0x' + n.toString(16);
const V = FX.validator; const O = FX.others; const D = FX.delegators;
const evAbi = (abi, name) => { const x = abi.find((i) => i.type === 'event' && i.name === name); if (!x) throw new Error(`no event ${name}`); return x; };
let li = 0;
function rawLog(abi, address, name, args, block) {
  const item = evAbi(abi, name);
  const indexed = Object.fromEntries(item.inputs.filter((i) => i.indexed).map((i) => [i.name, args[i.name]]));
  const topics = encodeEventTopics({ abi: [item], eventName: name, args: indexed });
  const plain = item.inputs.filter((i) => !i.indexed);
  return { address, topics, data: plain.length ? encodeAbiParameters(plain, plain.map((i) => args[i.name])) : '0x', blockNumber: hex(block), logIndex: hex(li++), transactionHash: pad(hex(block), { size: 32 }) };
}
const txId = (n) => pad(hex(0x7000 + n), { size: 32 });

// ---- logs (same construction as the dashboard tests) ----
const logs = [];
for (const [e, b] of Object.entries(FX.epochs)) logs.push(rawLog(STK_ABI, BR.staking, 'EpochAdvance', { epoch: BigInt(e) }, b));
for (const [name, b, a] of FX.staking) {
  const args = { validator: V };
  for (const [k, v] of Object.entries(a)) args[k] = ['epoch', 'bannedAt', 'bannedUntil', 'quarantinedAt'].includes(k) ? BigInt(v) : k === 'delegator' ? D[v] : G(v);
  if (name === 'ValidatorJoin') args.operator = FX.operator;
  if (name === 'ValidatorBannedIdleness') args.txId = txId(99);
  logs.push(rawLog(STK_ABI, BR.staking, name, args, b));
}
const STRIKE_SIG = 'SlashedFromIdleness(address,bytes32,uint256,uint256,uint8)';
for (const [b, epoch, type, who] of FX.strikes) {
  const v = who === 'validator' ? V : O[0];
  const w = [pad(v, { size: 32 }), pad('0x' + (0xdead00 + b).toString(16), { size: 32, dir: 'right' }), pad(hex(epoch), { size: 32 }), pad(hex(100), { size: 32 }), pad(hex(type), { size: 32 })];
  logs.push({ address: ADDR.slashing, topics: [toEventSelector(STRIKE_SIG), w[0], w[1]], data: '0x' + w.slice(2).map((x) => x.slice(2)).join(''), blockNumber: hex(b), logIndex: hex(li++) });
}
const M = (name, args, b) => rawLog(MAIN_ABI, BR.main, name, args, b);
const reveal = (n, who, vt, last, res, b) => M('VoteRevealed', { txId: txId(n), validator: who, voteType: vt, isLastVote: last, result: res }, b);
const commit = (n, who, b) => M('VoteCommitted', { txId: txId(n), validator: who, isLastVote: false }, b);
logs.push(M('NewTransaction', { txId: txId(1), recipient: FX.contracts[0], activator: O[3] }, 701290), M('TransactionActivated', { txId: txId(1), leader: V }, 701300),
  M('TransactionReceiptProposed', { txId: txId(1), validators: [V, O[0], O[1]] }, 701301), commit(1, V, 701302), commit(1, O[0], 701302),
  reveal(1, V, 1, false, 0, 701303), reveal(1, O[0], 1, false, 0, 701303), reveal(1, O[1], 4, true, 1, 701304), M('TransactionAccepted', { txId: txId(1) }, 701305), M('TransactionFinalized', { txId: txId(1) }, 701900));
logs.push(M('NewTransaction', { txId: txId(2), recipient: FX.contracts[1], activator: O[3] }, 702090), M('TransactionActivated', { txId: txId(2), leader: O[0] }, 702100),
  M('TransactionReceiptProposed', { txId: txId(2), validators: [O[0], V, O[1]] }, 702101), commit(2, V, 702102),
  reveal(2, V, 4, false, 0, 702103), reveal(2, O[0], 1, false, 0, 702103), reveal(2, O[1], 1, true, 1, 702104), M('TransactionAccepted', { txId: txId(2) }, 702105),
  M('AppealStarted', { txId: txId(2), appellant: O[3], bond: 1n, validators: [V, O[2], O[3]] }, 702150), reveal(2, V, 3, false, 0, 702152), reveal(2, O[2], 4, false, 0, 702152), reveal(2, O[3], 4, true, 2, 702153));
logs.push(M('NewTransaction', { txId: txId(3), recipient: FX.contracts[0], activator: O[3] }, 702190), M('TransactionActivated', { txId: txId(3), leader: V }, 702200), M('TransactionLeaderTimeout', { txId: txId(3) }, 702210),
  M('TransactionActivated', { txId: txId(3), leader: O[1] }, 702211), M('TransactionReceiptProposed', { txId: txId(3), validators: [O[1], O[2], O[3]] }, 702212), reveal(3, O[2], 1, true, 1, 702213));
logs.push(M('NewTransaction', { txId: txId(4), recipient: FX.contracts[1], activator: O[3] }, 703015), M('TransactionActivated', { txId: txId(4), leader: O[0] }, 703019),
  M('TransactionReceiptProposed', { txId: txId(4), validators: [V, O[0], O[1]] }, 703020), M('ValidatorReplaced', { txId: txId(4), oldValidator: V, newValidator: O[2], validatorIndex: 0n }, 703021), reveal(4, O[1], 1, true, 1, 703022));
logs.push(reveal(5, V, 2, true, 1, 703600));

// ---- eth_call answers ----
const calls = {}; const put = (to, abi, fn, args, result) => { calls[`${to.toLowerCase()}|${encodeFunctionData({ abi, functionName: fn, args })}`] = encodeFunctionResult({ abi, functionName: fn, result }); };
const all = [V, ...O];
put(BR.staking, STK_ABI, 'epoch', [], 3n);
put(BR.staking, STK_ABI, 'validatorsJoinedCount', [], BigInt(all.length));
put(BR.staking, STK_ABI, 'getValidatorsJoined', [0n, 100n], all);
put(BR.staking, STK_ABI, 'selectableValidators', [], [V, O[0], O[1], O[2]]);
put(BR.staking, STK_ABI, 'getAllBannedValidators', [0n, 1000n], [{ validator: O[3], untilEpochBanned: 5n, permanentlyBanned: false }]);
put(BR.staking, STK_ABI, 'getValidatorQuarantineList', [], []);
put(BR.staking, STK_ABI, 'validatorMinStake', [], G(42000));
put(BR.staking, STK_ABI, 'delegatorMinStake', [], G(42));
const stakes = { [V]: [FX.expected.self, FX.expected.delegated, 2], [O[0]]: [80000, 0, 0], [O[1]]: [45000, 500, 1], [O[2]]: [42000, 0, 0], [O[3]]: [43000, 100, 1] };
const names = { [V]: 'Test Node', [O[0]]: 'Other Zero', [O[1]]: 'Other One', [O[2]]: '', [O[3]]: 'Other Three' };
for (const a of all) {
  const [s, d, n] = stakes[a];
  put(BR.staking, STK_ABI, 'validatorView', [a], { eBanned: a === O[3] ? 3n : 0n, ePrimed: 3n, vStake: G(s), vShares: G(s), dStake: G(d), dShares: G(d), vDeposit: 0n, vWithdrawal: 0n, hasUnclaimedRewards: a === V });
  put(BR.staking, STK_ABI, 'validatorDelegatorCount', [a], BigInt(n));
  put(BR.staking, STK_ABI, 'isValidator', [a], true);
  put(a, WALLET, 'getIdentity', [], { moniker: names[a], logoUri: '', website: a === V ? 'https://example.org' : '', description: '', email: '', twitter: '', telegram: '', github: '', extraCid: '0x' });
  put(a, WALLET, 'owner', [], a === V ? FX.owners[1] : a);
  put(a, WALLET, 'operator', [], a === V ? FX.operator : a);
}
// Stored transaction records (ConsensusData -> AddressManager -> ConsensusDataBigRounds)
const AM = '0xa11a00000000000000000000000000000000a11a'; const BIG = '0xb16b00000000000000000000000000000000b16b';
calls[`${CDEP.bradbury.data}|${encodeAddressManager()}`] = encodeFunctionResult({ abi: CABI.data, functionName: 'addressManager', result: AM });
calls[`${AM}|${encodeGetAddress('ConsensusDataBigRounds')}`] = encodeFunctionResult({ abi: CABI.am, functionName: 'getAddress', result: BIG });
const ZERO = '0x0000000000000000000000000000000000000000'; const Z32 = pad('0x0', { size: 32 });
const callData = (method, args) => SDK_ABI.transactions.serialize([SDK_ABI.calldata.encode(SDK_ABI.calldata.makeCalldataObject(method, args, undefined)), false]);
function record({ sender = ZERO, recipient = ZERO, status = 0, result = 0, created = 0n, lastVote = 0n, calldata = '0x', activation = 0n, rounds = 0n, lastRound = {}, activator = ZERO, lastLeader = ZERO, id = Z32 }) {
  return { observedAt: 0n, sender, recipient, initialRotations: 3n, txSlot: 0n, createdTimestamp: created, lastVoteTimestamp: lastVote, randomSeed: Z32, result, txExecutionHash: Z32, txCalldata: calldata, eqBlocksOutputs: '0x', messages: [],
    queueType: 0, queuePosition: 0n, activator, lastLeader, status, txId: id, readStateBlockRange: { activationBlock: activation, processingBlock: activation, proposalBlock: activation }, numOfRounds: rounds,
    lastRound: { round: 0n, leaderIndex: 0n, votesCommitted: 0n, votesRevealed: 0n, appealBond: 0n, rotationsLeft: 3n, result: 0, validatorsCount: 0n, ...lastRound }, consumedValidatorsCount: 0n };
}
const T0 = 1796000000; const tsOf = (b) => T0 + (b - 700000) * 2;
const putRec = (id, rec) => { calls[`${BIG}|${encodeLight(id)}`] = encodeFunctionResult({ abi: CABI.rounds, functionName: 'getStoredTransactionDataLight', result: rec }); };
putRec(txId(1), record({ id: txId(1), sender: O[3], recipient: FX.contracts[0], status: 7, result: 1, created: BigInt(tsOf(701290)), lastVote: BigInt(tsOf(701304)), calldata: callData('update_storage', ['hello']), activation: 701300n, rounds: 1n, lastRound: { votesCommitted: 3n, votesRevealed: 3n, result: 1, validatorsCount: 3n }, activator: O[3], lastLeader: V }));
putRec(txId(2), record({ id: txId(2), sender: O[3], recipient: FX.contracts[1], status: 5, result: 2, created: BigInt(tsOf(702090)), lastVote: BigInt(tsOf(702153)), calldata: callData('update_storage', ['world']), activation: 702100n, rounds: 2n, lastRound: { round: 1n, votesCommitted: 3n, votesRevealed: 3n, result: 2, validatorsCount: 3n, appealBond: 1n }, activator: O[3], lastLeader: O[0] }));
putRec(txId(99), record({}));
// Fee manager (answered by selector; see test/helpers/mock-node.mjs)
const FEE = testnetBradbury.feeManagerContract.address.toLowerCase();
const feeManager = { address: FEE, bySelector: {
  [toFunctionSelector('GENPerTimeUnit()')]: 1n, [toFunctionSelector('storageUnitPrice()')]: 250000000n, [toFunctionSelector('quoteGasPrice()')]: 250000000n,
  [toFunctionSelector('receiptWrapperBytes()')]: 1024n, [toFunctionSelector('useChainDerivedReceiptPrice()')]: 0n, [toFunctionSelector('estimateProposeReceiptGas(uint256)')]: 315968n,
}, otherwise: 123456789000000n };
const gen = {
  [`gen_getContractCode ${JSON.stringify([{ address: FX.contracts[0] }])}`]: encodeCodeB64(CX.sources.storage),
  [`gen_getContractSchema ${JSON.stringify([{ code: encodeCodeB64(CX.sources.storage) }])}`]: CX.schema,
};

const out = {
  _about: 'SYNTHETIC chain-4221 JSON-RPC answers for tests, generated by scripts/make-chain-fixture.mjs from the dashboard scenario (test/fixtures/dash). Not recorded from a live node.',
  _synthetic: ['block timestamps (T0 + 2 s per block)', 'head block 704000', 'validator/delegator minimums', 'stakes and identities of the four other validators', 'stored transaction records for tx 1, 2 and 99', 'AddressManager and ConsensusDataBigRounds addresses', 'fee-manager prices and round fee', 'eth_gasPrice'],
  chainId: 4221, head: 704000, timestamps: { t0: T0, b0: 700000, secPerBlock: 2 }, gasPrice: hex(200000000n),
  ids: { validator: V, others: O, contracts: FX.contracts, tx: [1, 2, 3, 4, 5, 99].map(txId), bigRounds: BIG },
  logs, calls, feeManager: { ...feeManager, bySelector: Object.fromEntries(Object.entries(feeManager.bySelector).map(([k, v]) => [k, toHex(v)])), otherwise: toHex(feeManager.otherwise) }, gen,
};
writeFileSync(here('../test/fixtures/chain-4221.json'), JSON.stringify(out, null, 1));
console.log(`wrote test/fixtures/chain-4221.json: ${logs.length} logs, ${Object.keys(calls).length} eth_call answers`);
