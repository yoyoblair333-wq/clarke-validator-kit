// The attestation format shared with evm/src/VerdictInbox.sol, and the helpers that sign,
// verify and aggregate it. Pure: no network access.
import { keccak256, toBytes, toHex, hashTypedData, recoverTypedDataAddress, getAddress, isAddress } from 'viem';
import type { Hex, Address, LocalAccount } from 'viem';

export const VERDICT_TYPES = {
  Verdict: [
    { name: 'glChainId', type: 'uint256' },
    { name: 'glContract', type: 'address' },
    { name: 'txId', type: 'bytes32' },
    { name: 'method', type: 'string' },
    { name: 'resultHash', type: 'bytes32' },
    { name: 'finalizedAt', type: 'uint64' },
  ],
} as const;

export interface Verdict {
  glChainId: bigint;
  glContract: Address;
  txId: Hex;
  method: string;
  resultHash: Hex;
  finalizedAt: bigint;
}

export interface InboxDomain {
  chainId: number; // EVM chain the inbox lives on
  verifyingContract: Address; // the VerdictInbox address
}

export interface Attestation {
  verdict: Verdict;
  result: Hex; // canonical result bytes; keccak256(result) == verdict.resultHash
  resultText: string; // human-readable form of the same value
}

export interface SignedAttestation extends Attestation {
  signer: Address;
  signature: Hex;
}

export const domainOf = (d: InboxDomain) => ({
  name: 'VerdictInbox',
  version: '1',
  chainId: d.chainId,
  verifyingContract: getAddress(d.verifyingContract),
});

/** Canonical bytes of a GenLayer return value: strings as UTF-8; anything else as canonical JSON
 * (object keys sorted, bigints as decimal strings, bytes as 0x-hex). */
export function canonicalResult(value: unknown): { bytes: Hex; text: string } {
  const text = typeof value === 'string' ? value : canonicalJson(value);
  return { bytes: toHex(toBytes(text)), text };
}

export function canonicalJson(v: unknown): string {
  if (v === null || v === undefined) return 'null';
  if (typeof v === 'bigint') return JSON.stringify(v.toString());
  if (typeof v === 'number') {
    if (!Number.isFinite(v)) throw new Error('non-finite number in result');
    return JSON.stringify(v);
  }
  if (typeof v === 'string' || typeof v === 'boolean') return JSON.stringify(v);
  if (v instanceof Uint8Array) return JSON.stringify(toHex(v));
  if (v instanceof Map) return canonicalJson(Object.fromEntries([...v.entries()].map(([k, x]) => [String(k), x])));
  if (Array.isArray(v)) return '[' + v.map(canonicalJson).join(',') + ']';
  if (typeof v === 'object') {
    const o = v as Record<string, unknown>;
    if (typeof (o as { toString?: unknown }).toString === 'function' && o.constructor?.name === 'CalldataAddress') {
      return JSON.stringify(String(o));
    }
    return '{' + Object.keys(o).sort().map((k) => JSON.stringify(k) + ':' + canonicalJson(o[k])).join(',') + '}';
  }
  throw new Error(`cannot canonicalise ${typeof v}`);
}

export function makeVerdict(a: {
  glChainId: number | bigint;
  glContract: string;
  txId: string;
  method: string;
  value: unknown;
  finalizedAt: number | bigint;
}): Attestation {
  if (!isAddress(a.glContract, { strict: false })) throw new Error(`bad GenLayer contract address ${a.glContract}`);
  if (!/^0x[0-9a-fA-F]{64}$/.test(a.txId)) throw new Error(`bad GenLayer tx id ${a.txId}`);
  if (!a.method) throw new Error('method is required');
  const { bytes, text } = canonicalResult(a.value);
  return {
    verdict: {
      glChainId: BigInt(a.glChainId),
      glContract: getAddress(a.glContract),
      txId: a.txId.toLowerCase() as Hex,
      method: a.method,
      resultHash: keccak256(bytes),
      finalizedAt: BigInt(a.finalizedAt),
    },
    result: bytes,
    resultText: text,
  };
}

export const digestOf = (v: Verdict, d: InboxDomain): Hex =>
  hashTypedData({ domain: domainOf(d), types: VERDICT_TYPES, primaryType: 'Verdict', message: v });

export async function signAttestation(account: LocalAccount, a: Attestation, d: InboxDomain): Promise<SignedAttestation> {
  if (keccak256(a.result) !== a.verdict.resultHash) throw new Error('result bytes do not match resultHash');
  const signature = await account.signTypedData({ domain: domainOf(d), types: VERDICT_TYPES, primaryType: 'Verdict', message: a.verdict });
  return { ...a, signer: account.address, signature };
}

export const sameVerdict = (x: Verdict, y: Verdict) =>
  x.glChainId === y.glChainId && x.glContract.toLowerCase() === y.glContract.toLowerCase() && x.txId.toLowerCase() === y.txId.toLowerCase()
  && x.method === y.method && x.resultHash === y.resultHash && x.finalizedAt === y.finalizedAt;

/** Checks every signature against the relayer set, drops duplicates, sorts by signer address (the
 * order VerdictInbox requires) and refuses to return fewer than `threshold`. Signatures over a
 * different verdict are reported, not silently dropped: that is evidence of a disagreement. */
export async function aggregate(
  sigs: SignedAttestation[],
  relayers: string[],
  threshold: number,
  d: InboxDomain,
): Promise<{ attestation: Attestation; signatures: Hex[]; signers: Address[]; conflicts: SignedAttestation[] }> {
  if (!sigs.length) throw new Error('no signatures');
  const allowed = new Set(relayers.map((r) => r.toLowerCase()));
  // The verdict most signers agree on is the candidate; anything else is a conflict.
  const groups = new Map<Hex, SignedAttestation[]>();
  for (const s of sigs) {
    const k = digestOf(s.verdict, d);
    groups.set(k, [...(groups.get(k) || []), s]);
  }
  const [best] = [...groups.entries()].sort((a, b) => b[1].length - a[1].length);
  const conflicts = sigs.filter((s) => !best[1].includes(s));
  const bySigner = new Map<string, SignedAttestation>();
  for (const s of best[1]) {
    const who = await recoverTypedDataAddress({ domain: domainOf(d), types: VERDICT_TYPES, primaryType: 'Verdict', message: s.verdict, signature: s.signature });
    if (who.toLowerCase() !== s.signer.toLowerCase()) throw new Error(`signature does not recover to claimed signer ${s.signer}`);
    if (!allowed.has(who.toLowerCase())) throw new Error(`signer ${who} is not in the relayer set`);
    bySigner.set(who.toLowerCase(), s);
  }
  const ordered = [...bySigner.values()].sort((a, b) => (BigInt(a.signer) < BigInt(b.signer) ? -1 : 1));
  if (ordered.length < threshold) throw new Error(`only ${ordered.length} of ${threshold} required relayer signatures`);
  const { verdict, result, resultText } = ordered[0];
  return { attestation: { verdict, result, resultText }, signatures: ordered.map((s) => s.signature), signers: ordered.map((s) => getAddress(s.signer)), conflicts };
}

/** viem argument form of a verdict for VerdictInbox.submit. */
export const verdictArg = (v: Verdict) => ({ ...v });
