// verdict-relay command line.
//
//   node src/cli.ts check  --network studionet --contract 0x… --method judge --tx 0x…
//   node src/cli.ts sign   --network studionet --contract 0x… --method judge --tx 0x… \
//                          --inbox 0x… --evm-chain-id 31337 --key-role relayer_1 [--wait]
//   node src/cli.ts submit --inbox 0x… --rpc http://127.0.0.1:8545 --key-role submitter \
//                          --threshold 2 --relayers 0xA,0xB,0xC sig1.json sig2.json …
//
// `sign` writes one signed attestation as JSON to stdout; hand those files to `submit`. Keys are
// read from ~/.config/glkit/keys.json (GLKIT_KEYS) by role and are never printed.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { parseArgs } from 'node:util';
import { createWalletClient, createPublicClient, http, defineChain } from 'viem';
import type { Hex, Address } from 'viem';
import { privateKeyToAccount } from 'viem/accounts';
import { NETWORKS, readerFor, readStable, waitForFinal } from './genlayer.ts';
import type { Watch } from './genlayer.ts';
import { signAttestation, aggregate } from './verdict.ts';
import { loadPolicy, relayTier } from './policy.ts';

const big = (_: string, v: unknown) => (typeof v === 'bigint' ? v.toString() : v);
const out = (o: unknown) => console.log(JSON.stringify(o, big, 1));

function key(role: string): Hex {
  const p = process.env.GLKIT_KEYS || path.join(os.homedir(), '.config', 'glkit', 'keys.json');
  const k = JSON.parse(fs.readFileSync(p, 'utf8'))[role];
  if (!k) throw new Error(`no key for role ${role} in ${p}`);
  return (String(k).startsWith('0x') ? k : '0x' + k) as Hex;
}

const INBOX_SUBMIT_ABI = [{
  type: 'function', name: 'submit', stateMutability: 'nonpayable', outputs: [],
  inputs: [
    { name: 'v', type: 'tuple', components: [
      { name: 'glChainId', type: 'uint256' }, { name: 'glContract', type: 'address' }, { name: 'txId', type: 'bytes32' },
      { name: 'method', type: 'string' }, { name: 'resultHash', type: 'bytes32' }, { name: 'finalizedAt', type: 'uint64' }] },
    { name: 'result', type: 'bytes' }, { name: 'sigs', type: 'bytes[]' }],
}] as const;

async function main() {
  const { values: a, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      network: { type: 'string', default: 'studionet' }, rpc: { type: 'string' }, contract: { type: 'string' }, method: { type: 'string' },
      'view-method': { type: 'string' }, 'view-args': { type: 'string' }, tx: { type: 'string' }, inbox: { type: 'string' },
      'evm-chain-id': { type: 'string', default: '31337' }, 'key-role': { type: 'string' }, wait: { type: 'boolean', default: false },
      threshold: { type: 'string' }, relayers: { type: 'string' }, tier: { type: 'string', default: 'T3_BRIDGE' },
    },
  });
  const [cmd, ...files] = positionals;
  const policy = loadPolicy();
  const tier = relayTier(policy, a.tier); // refuses any tier that does not wait for FINALIZED

  if (cmd === 'check' || cmd === 'sign') {
    const net = { ...NETWORKS[a.network!] };
    if (!net.key) throw new Error(`unknown network ${a.network}`);
    if (a.rpc) net.rpcUrl = a.rpc;
    const w: Watch = { network: net, glContract: a.contract!, method: a.method!, viewMethod: a['view-method'], viewArgs: a['view-args'] ? JSON.parse(a['view-args']) : undefined };
    const r = readerFor(net);
    const res = a.wait
      ? await waitForFinal(r, w, a.tx as Hex, { timeoutMs: policy.fallbacks.notFinalizedAfterSeconds * 1000, log: (x) => console.error(`${x.state} ${x.status} ${'reason' in x ? x.reason : ''}`) })
      : await readStable(r, w, a.tx as Hex);
    if (cmd === 'check' || res.state !== 'final') { out({ tier: tier.id, ...res }); process.exit(res.state === 'final' ? 0 : 2); }
    const acct = privateKeyToAccount(key(a['key-role']!));
    out(await signAttestation(acct, res.attestation, { chainId: Number(a['evm-chain-id']), verifyingContract: a.inbox as Address }));
    return;
  }
  if (cmd === 'submit') {
    const sigs = files.map((f) => {
      const s = JSON.parse(fs.readFileSync(f, 'utf8'));
      s.verdict.glChainId = BigInt(s.verdict.glChainId); s.verdict.finalizedAt = BigInt(s.verdict.finalizedAt);
      return s;
    });
    const chainId = Number(a['evm-chain-id']);
    const domain = { chainId, verifyingContract: a.inbox as Address };
    const agg = await aggregate(sigs, a.relayers!.split(','), Number(a.threshold), domain);
    const chain = defineChain({ id: chainId, name: 'evm', nativeCurrency: { name: 'ETH', symbol: 'ETH', decimals: 18 }, rpcUrls: { default: { http: [a.rpc!] } } });
    const wallet = createWalletClient({ chain, transport: http(a.rpc), account: privateKeyToAccount(key(a['key-role']!)) });
    const h = await wallet.writeContract({ address: a.inbox as Address, abi: INBOX_SUBMIT_ABI, functionName: 'submit', args: [agg.attestation.verdict, agg.attestation.result, agg.signatures] });
    const rc = await createPublicClient({ chain, transport: http(a.rpc) }).waitForTransactionReceipt({ hash: h });
    out({ submitted: h, status: rc.status, signers: agg.signers, conflicts: agg.conflicts.length });
    return;
  }
  console.error('usage: cli.ts check|sign|submit … (see the header of this file)');
  process.exit(64);
}

main().catch((e) => { console.error(String(e?.shortMessage || e?.message || e)); process.exit(1); });
