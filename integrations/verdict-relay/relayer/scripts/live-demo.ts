// End-to-end demo: real GenLayer studionet verdicts -> three relayers -> VerdictInbox on a local
// anvil chain -> VerdictEscrow releases or refunds. Records everything in docs/live/run.json.
//
//   ../scripts/demo.sh            (starts anvil, builds the contracts, runs this file)
//
// Studionet: 1 deploy + 3 verdict transactions (+ 1 appeal attempt). EVM: local anvil only, anvil's
// public dev accounts. The GenLayer signing key is a throw-away kept OUTSIDE the repository in
// ~/.config/glkit/keys.json (role "verdict_relay") and is never printed.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createAccount, createClient, generatePrivateKey } from 'genlayer-js';
import { studionet } from 'genlayer-js/chains';
import { createPublicClient, createWalletClient, http, parseEther, formatEther, keccak256, toBytes, BaseError, ContractFunctionRevertedError } from 'viem';
import type { Hex, Address } from 'viem';
import { mnemonicToAccount } from 'viem/accounts';
import { foundry } from 'viem/chains';
import { NETWORKS, readerFor, waitForFinal, readOnce, assess } from '../src/genlayer.ts';
import type { Watch, Assessment } from '../src/genlayer.ts';
import { signAttestation, aggregate, digestOf, makeVerdict } from '../src/verdict.ts';
import type { InboxDomain, SignedAttestation } from '../src/verdict.ts';

const HERE = path.dirname(new URL(import.meta.url).pathname);
const ROOT = path.resolve(HERE, '..', '..');
const RUN = path.join(ROOT, 'docs', 'live', 'run.json');
const KEYS = process.env.GLKIT_KEYS || path.join(os.homedir(), '.config', 'glkit', 'keys.json');
const ROLE = 'verdict_relay';
const ANVIL = process.env.ANVIL_RPC || 'http://127.0.0.1:8545';
const MNEMONIC = 'test test test test test test test test test test test junk'; // anvil's public dev mnemonic
const DELAY = 120n; // confirmationDelay (s) after GenLayer finality
const WINDOW = 60n; // challengeWindow (s) after recording
const SKEW = 60n;

const run: any = fs.existsSync(RUN) ? JSON.parse(fs.readFileSync(RUN, 'utf8')) : { network: 'studionet', evm: 'anvil (local, chain 31337)', events: [] };
const save = () => { fs.mkdirSync(path.dirname(RUN), { recursive: true }); fs.writeFileSync(RUN, JSON.stringify(run, (_, v) => (typeof v === 'bigint' ? v.toString() : v), 1)); };
const now = () => new Date().toISOString().replace(/\.\d+Z$/, 'Z');
const log = (event: string, detail: Record<string, unknown> = {}) => {
  const e = { at: now(), event, ...detail };
  run.events.push(e);
  console.log(`[${e.at}] ${event}`, Object.keys(detail).length ? JSON.stringify(detail, (_, v) => (typeof v === 'bigint' ? v.toString() : v)).slice(0, 300) : '');
  save();
};
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const art = (name: string) => JSON.parse(fs.readFileSync(path.join(ROOT, 'evm', 'out', `${name}.sol`, `${name}.json`), 'utf8'));
const revertName = (e: unknown): string => {
  if (e instanceof BaseError) {
    const r = e.walk((x) => x instanceof ContractFunctionRevertedError) as ContractFunctionRevertedError | null;
    if (r?.data?.errorName) return `${r.data.errorName}(${(r.data.args || []).map(String).join(', ')})`;
    return e.shortMessage;
  }
  return String(e);
};

// ------------------------------------------------------------------ GenLayer side
function glKey(): Hex {
  const keys = fs.existsSync(KEYS) ? JSON.parse(fs.readFileSync(KEYS, 'utf8')) : {};
  if (!keys[ROLE]) {
    keys[ROLE] = generatePrivateKey();
    fs.mkdirSync(path.dirname(KEYS), { recursive: true });
    fs.writeFileSync(KEYS, JSON.stringify(keys));
    fs.chmodSync(KEYS, 0o600);
  }
  const k = String(keys[ROLE]);
  return (k.startsWith('0x') ? k : '0x' + k) as Hex;
}

const CASES = [
  {
    id: 'order-A', expect: 'approved', appeal: false,
    claim: 'Courier scan 14:02: parcel 1Z-552 delivered to front desk, signed for by the buyer (J. Okafor). Buyer message 16:10: "Got it, all 3 items here and working. Thanks!"',
  },
  {
    id: 'order-B', expect: 'rejected', appeal: false,
    claim: 'Courier scan: "Delivery attempted - recipient not available - returned to sender." Buyer message: "Nothing ever arrived. The tracking says it went back to the seller."',
  },
  {
    id: 'order-C', expect: 'approved', appeal: true,
    claim: 'Locker pickup confirmed with the buyer\'s one-time code at 09:41. Buyer message: "Picked it up from the locker, everything is fine, sealed and complete."',
  },
];

async function main() {
  run.attempt = (run.attempt || 0) + 1;
  for (const c of CASES) c.id = `${c.id}-r${run.attempt}`;
  run.cases = {}; run.events = [];
  const account = createAccount(glKey());
  const gl: any = createClient({ chain: studionet, account });
  run.gl_sender = account.address;
  if (!run.funded) {
    try { await gl.fundAccount({ address: account.address, amount: 10n ** 20n }); } catch (e: any) { console.log('fund:', String(e?.message || e).slice(0, 80)); }
    run.funded = true; save();
  }

  // ---------------------------------------------------------------- deploy DeliveryJudge
  if (!run.glContract) {
    const code = fs.readFileSync(path.join(ROOT, 'genlayer', 'delivery_judge.py'), 'utf8');
    const est = await gl.estimateTransactionFees();
    const h = await gl.deployContract({ code, args: [], fees: { distribution: est.distribution, feeValue: est.feeValue } });
    log('genlayer.deploy.sent', { tx: h });
    const rc: any = await gl.waitForTransactionReceipt({ hash: h, status: 'ACCEPTED', interval: 3000, retries: 200 });
    const addr = rc?.data?.contract_address || rc?.txDataDecoded?.contractAddress || rc?.recipient || rc?.to_address;
    run.glContract = addr; run.glDeployTx = h;
    run.glSourceSha256 = keccak256(toBytes(code));
    log('genlayer.deploy.accepted', { contract: addr });
  }
  const glContract = run.glContract as Address;
  const watch: Watch = { network: NETWORKS.studionet, glContract, method: 'judge' };

  // ---------------------------------------------------------------- EVM side
  const pub = createPublicClient({ chain: foundry, transport: http(ANVIL) });
  const acct = (i: number) => mnemonicToAccount(MNEMONIC, { addressIndex: i });
  const wallet = (i: number) => createWalletClient({ chain: foundry, transport: http(ANVIL), account: acct(i) });
  const owner = wallet(0); const relayers = [acct(1), acct(2), acct(3)]; const buyer = wallet(4); const seller = acct(5).address;
  const evmNow = async () => Number((await pub.getBlock()).timestamp);

  const deploy = async (name: string, args: unknown[]) => {
    const a = art(name);
    const h = await owner.deployContract({ abi: a.abi, bytecode: a.bytecode.object, args });
    const r = await pub.waitForTransactionReceipt({ hash: h });
    return r.contractAddress as Address;
  };
  const inboxAbi = art('VerdictInbox').abi; const escAbi = art('VerdictEscrow').abi;
  const inbox = await deploy('VerdictInbox', [owner.account.address, relayers.map((r) => r.address), 2, DELAY, WINDOW, SKEW]);
  const escrow = await deploy('VerdictEscrow', [inbox, 61999n, glContract, 'judge']);
  const domain: InboxDomain = { chainId: foundry.id, verifyingContract: inbox };
  run.evm_run = { inbox, escrow, relayers: relayers.map((r) => r.address), threshold: 2, confirmationDelay: DELAY, challengeWindow: WINDOW, seller, buyer: buyer.account.address };
  log('evm.deployed', { inbox, escrow, threshold: '2 of 3', confirmationDelay: DELAY, challengeWindow: WINDOW });

  const sellerStart = await pub.getBalance({ address: seller });
  const orders: Record<string, bigint> = {};
  for (const c of CASES) {
    const deadline = BigInt((await evmNow()) + 7 * 86400);
    const h = await buyer.writeContract({ address: escrow, abi: escAbi, functionName: 'open', args: [c.id, seller, deadline], value: parseEther('1') });
    await pub.waitForTransactionReceipt({ hash: h });
    orders[c.id] = BigInt(Object.keys(orders).length + 1);
    log('evm.escrow.opened', { case: c.id, order: orders[c.id], amount: '1 test ETH' });
  }

  const readers = [readerFor(NETWORKS.studionet), readerFor(NETWORKS.studionet), readerFor(NETWORKS.studionet)]; // one client per relayer
  run.cases = run.cases || {};

  for (const c of CASES) {
    const rec: any = (run.cases[c.id] = run.cases[c.id] || { case: c.id, expect: c.expect });
    if (!rec.tx) {
      const est = await gl.estimateTransactionFees(c.appeal ? { appealRounds: 1 } : undefined);
      rec.tx = await gl.writeContract({ address: glContract, functionName: 'judge', args: [c.id, c.claim], value: 0n, fees: { distribution: est.distribution, feeValue: est.feeValue } });
      log('genlayer.judge.sent', { case: c.id, tx: rec.tx });
    }
    const hash = rec.tx as Hex;

    // ---- the appeal attempt (order-C): appeal as soon as the verdict is ACCEPTED
    let appealP: Promise<void> | null = null;
    if (c.appeal && !rec.appeal) {
      appealP = (async () => {
        const t0 = Date.now();
        while (Date.now() - t0 < 600_000) {
          const tx = await gl.getTransaction({ hash }).catch(() => null);
          const s = tx?.statusName || '';
          if (s === 'ACCEPTED') {
            try {
              await gl.appealTransaction({ txId: hash });
              rec.appeal = { submitted: true, at: now() };
              log('genlayer.appeal.submitted', { case: c.id });
            } catch (e: any) {
              rec.appeal = { submitted: false, error: String(e?.shortMessage || e?.message || e).slice(0, 300) };
              log('genlayer.appeal.failed', { case: c.id, error: rec.appeal.error });
            }
            return;
          }
          if (s === 'FINALIZED') { rec.appeal = { submitted: false, error: 'finalized before an appeal could be sent' }; return; }
          await sleep(400);
        }
      })();
    }

    // ---- non-final probes, done once while the transaction is ACCEPTED
    let probed = false;
    const probe = async (a: Assessment) => {
      if (probed || a.status !== 'ACCEPTED') return;
      probed = true;
      // A rogue relayer forges an attestation from the ACCEPTED (non-final) data and signs it alone.
      const tx = await readers[0].getTransaction({ hash });
      const forced = assess({ ...tx, statusName: 'FINALIZED', status: 7, lifecycle: { state: 'finalized', outcome: 'accepted' }, consensus_history: { latestDecision: { appealDeadline: Math.floor(Date.now() / 1000) - 200 } } }, watch, Math.floor(Date.now() / 1000));
      if (forced.state === 'final') {
        const s = await signAttestation(relayers[0], forced.attestation, domain);
        try {
          await owner.writeContract({ address: inbox, abi: inboxAbi, functionName: 'submit', args: [s.verdict, s.result, [s.signature]] });
          log('probe.rogue_single_signer.UNEXPECTED_ACCEPT', { case: c.id });
        } catch (e) {
          log('probe.rogue_single_signer.refused', { case: c.id, revert: revertName(e) });
          rec.rogue_refused = revertName(e);
        }
      }
      try {
        await pub.simulateContract({ account: buyer.account, address: escrow, abi: escAbi, functionName: 'settle', args: [orders[c.id], hash] });
        log('probe.settle_before_final.UNEXPECTED_OK', { case: c.id });
      } catch (e) {
        log('probe.settle_before_final.refused', { case: c.id, revert: revertName(e) });
        rec.settle_nonfinal_refused = revertName(e);
      }
    };

    // ---- three independent relayers watch the same transaction
    rec.relayer_log = [];
    const results = await Promise.all(readers.map((r, i) => waitForFinal(r, watch, hash, {
      timeoutMs: 20 * 60_000,
      log: (a) => {
        const line = { relayer: i + 1, at: now(), state: a.state, status: a.status, reason: 'reason' in a ? a.reason : undefined };
        rec.relayer_log.push(line);
        console.log(`  relayer ${i + 1}: ${a.state} ${a.status} ${'reason' in a ? a.reason : ''}`);
        if (i === 0) void probe(a);
      },
    })));
    if (appealP) await appealP;
    const finalTx: any = await readers[0].getTransaction({ hash });
    rec.genlayer = {
      status: finalTx.statusName, result: finalTx.result_name, appealed: finalTx.appealed, appeal_failed: finalTx.appeal_failed,
      rounds: (finalTx.consensus_history?.consensus_results || []).map((r: any) => r.consensus_round),
      votes: finalTx.consensus_data?.votes,
    };
    const finals = results.filter((a) => a.state === 'final') as Extract<Assessment, { state: 'final' }>[];
    if (finals.length < 2) {
      rec.outcome = `relayers did not reach a final verdict: ${results.map((a) => a.state + ('reason' in a ? ' ' + a.reason : '')).join(' | ')}`;
      log('relay.not_final', { case: c.id, outcome: rec.outcome });
      continue;
    }
    const signed: SignedAttestation[] = [];
    for (let i = 0; i < results.length; i++) {
      const a = results[i];
      if (a.state === 'final') signed.push(await signAttestation(relayers[i], a.attestation, domain));
    }
    const agg = await aggregate(signed.slice(0, 2), relayers.map((r) => r.address), 2, domain);
    const v = agg.attestation.verdict;
    rec.attestation = { ...v, result: agg.attestation.resultText, signers: agg.signers, conflicts: agg.conflicts.length };
    const onchainDigest = await pub.readContract({ address: inbox, abi: inboxAbi, functionName: 'digest', args: [v] });
    rec.digest_parity = onchainDigest === digestOf(v, domain);
    log('relay.final', { case: c.id, result: agg.attestation.resultText, finalizedAt: v.finalizedAt, signers: agg.signers.length, digest_parity: rec.digest_parity });

    const h = await owner.writeContract({ address: inbox, abi: inboxAbi, functionName: 'submit', args: [v, agg.attestation.result, agg.signatures] });
    const r = await pub.waitForTransactionReceipt({ hash: h });
    rec.submit = { evm_tx: h, gas: r.gasUsed, status: r.status };
    log('evm.inbox.recorded', { case: c.id, gas: r.gasUsed });

    try {
      await owner.writeContract({ address: inbox, abi: inboxAbi, functionName: 'submit', args: [v, agg.attestation.result, agg.signatures] });
      log('probe.replay.UNEXPECTED_ACCEPT', { case: c.id });
    } catch (e) { rec.replay_refused = revertName(e); log('probe.replay.refused', { case: c.id, revert: rec.replay_refused }); }

    try {
      await pub.simulateContract({ account: buyer.account, address: escrow, abi: escAbi, functionName: 'settle', args: [orders[c.id], hash] });
      log('probe.settle_in_delay.UNEXPECTED_OK', { case: c.id });
    } catch (e) {
      rec.settle_in_delay_refused = revertName(e);
      const left = await pub.readContract({ address: inbox, abi: inboxAbi, functionName: 'secondsUntilFinal', args: [hash] });
      log('probe.settle_in_delay.refused', { case: c.id, revert: rec.settle_in_delay_refused, secondsUntilFinal: left });
      await pub.request({ method: 'evm_increaseTime' as any, params: [Number(left)] as any });
      await pub.request({ method: 'evm_mine' as any, params: [] as any });
    }

    const before = { seller: await pub.getBalance({ address: seller }), escrow: await pub.getBalance({ address: escrow }) };
    const sh = await buyer.writeContract({ address: escrow, abi: escAbi, functionName: 'settle', args: [orders[c.id], hash] });
    const sr = await pub.waitForTransactionReceipt({ hash: sh });
    const o: any = await pub.readContract({ address: escrow, abi: escAbi, functionName: 'orderOf', args: [orders[c.id]] });
    const after = { seller: await pub.getBalance({ address: seller }), escrow: await pub.getBalance({ address: escrow }) };
    rec.settle = { evm_tx: sh, gas: sr.gasUsed, state: ['None', 'Open', 'Released', 'Refunded'][Number(o.state)], seller_delta_eth: formatEther(after.seller - before.seller), escrow_delta_eth: formatEther(after.escrow - before.escrow) };
    log('evm.escrow.settled', { case: c.id, state: rec.settle.state, seller_delta: rec.settle.seller_delta_eth });
  }
  run.seller_total_delta_eth = formatEther((await pub.getBalance({ address: seller })) - sellerStart);
  run.finished_at = now();
  save();
  console.log('done. run record:', RUN);
}

main().catch((e) => { console.error(e); process.exit(1); });
