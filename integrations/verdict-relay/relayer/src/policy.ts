// The relayer's confirmation rule comes from the kit's settlement-safety study, not from a number
// picked here: research/settlement-safety/policy/settlement-policy.v1.json. Relaying a verdict to
// another chain is that policy's tier T3_BRIDGE ("cross-chain release, mint or unlock"), and its
// rule is: wait for stored status Finalized (7), with a successful return, read from latest-final
// state. The relayer refuses to start with any tier that does not wait for FINALIZED.
import fs from 'node:fs';
import path from 'node:path';

const HERE = path.dirname(new URL(import.meta.url).pathname);
export const DEFAULT_POLICY_PATH = path.resolve(HERE, '..', '..', '..', '..', 'research', 'settlement-safety', 'policy', 'settlement-policy.v1.json');

export interface PolicyTier { id: string; waitFor: string; minSecondsAfterDecision: number | null; guards: string[]; use: string }
export interface SettlementPolicy {
  schema: string;
  statusCodes: Record<string, number>;
  tiers: PolicyTier[];
  noResultVerdicts: { statuses: string[]; rule: string };
  fallbacks: { notFinalizedAfterSeconds: number; action: string };
  defaultTier: string;
  network: { observedAppealWindowSeconds: number };
}

export function loadPolicy(p = process.env.VERDICT_RELAY_POLICY || DEFAULT_POLICY_PATH): SettlementPolicy {
  const d = JSON.parse(fs.readFileSync(p, 'utf8'));
  if (d.schema !== 'genlayer-settlement-policy/v1') throw new Error(`unsupported policy schema ${d.schema}`);
  return d as SettlementPolicy;
}

/** Returns the tier the relayer runs under, or throws if it would let a relayer sign before FINALIZED. */
export function relayTier(policy: SettlementPolicy, tierId = 'T3_BRIDGE'): PolicyTier {
  const t = policy.tiers.find((x) => x.id === tierId);
  if (!t) throw new Error(`policy has no tier ${tierId}`);
  if (t.waitFor !== 'FINALIZED') {
    throw new Error(`tier ${tierId} waits for ${t.waitFor}; a cross-chain relay must wait for FINALIZED (policy tier T3_BRIDGE)`);
  }
  for (const g of ['FINALIZE_ACTION_OR_FINALIZED', 'RECEIPT_SUCCESS', 'READ_LATEST_FINAL']) {
    if (!t.guards.includes(g)) throw new Error(`tier ${tierId} is missing guard ${g}`);
  }
  if (policy.statusCodes.Accepted !== 5 || policy.statusCodes.Finalized !== 7) throw new Error('policy status codes differ from the relayer\'s');
  return t;
}
