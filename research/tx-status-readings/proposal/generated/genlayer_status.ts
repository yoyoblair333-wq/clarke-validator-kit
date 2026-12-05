// GenLayer transaction status vocabulary. Generated from proposal/status_enum.json by proposal/gen_constants.py. Do not edit.
// Plain `as const` objects (no TypeScript enums), so the file also runs under Node's type stripping.

export const VERSION = "0.1.0-proposal";

export const TransactionStatusCode = {
  UNINITIALIZED: 0,
  PENDING: 1,
  PROPOSING: 2,
  COMMITTING: 3,
  REVEALING: 4,
  ACCEPTED: 5,
  UNDETERMINED: 6,
  FINALIZED: 7,
  CANCELED: 8,
  APPEAL_REVEALING: 9,
  APPEAL_COMMITTING: 10,
  VALIDATORS_TIMEOUT: 11,
  LEADER_TIMEOUT: 12,
  LEADER_REVEALING: 13,
} as const;
export type TransactionStatusName = keyof typeof TransactionStatusCode;

export const STATUSES = [
  {"code": 0, "may_change": true, "name": "UNINITIALIZED", "phase": "uninitialized", "protocol": "Uninitialized", "state": "processing"},
  {"code": 1, "may_change": true, "name": "PENDING", "phase": "pending", "protocol": "Pending", "state": "processing"},
  {"code": 2, "may_change": true, "name": "PROPOSING", "phase": "proposing", "protocol": "Proposing", "state": "processing"},
  {"code": 3, "may_change": true, "name": "COMMITTING", "phase": "committing", "protocol": "Committing", "state": "processing"},
  {"code": 4, "may_change": true, "name": "REVEALING", "phase": "revealing", "protocol": "Revealing", "state": "processing"},
  {"code": 5, "may_change": true, "name": "ACCEPTED", "outcome": "accepted", "protocol": "Accepted", "state": "decided"},
  {"code": 6, "may_change": true, "name": "UNDETERMINED", "outcome": "undetermined", "protocol": "Undetermined", "state": "decided"},
  {"code": 7, "may_change": false, "name": "FINALIZED", "protocol": "Finalized", "state": "finalized"},
  {"code": 8, "may_change": false, "name": "CANCELED", "protocol": "Canceled", "state": "canceled"},
  {"code": 9, "may_change": true, "name": "APPEAL_REVEALING", "phase": "appeal-revealing", "protocol": "AppealRevealing", "state": "processing"},
  {"code": 10, "may_change": true, "name": "APPEAL_COMMITTING", "phase": "appeal-committing", "protocol": "AppealCommitting", "state": "processing"},
  {"code": 11, "may_change": true, "name": "VALIDATORS_TIMEOUT", "outcome": "validators-timeout", "protocol": "ValidatorsTimeout", "state": "decided"},
  {"code": 12, "may_change": true, "name": "LEADER_TIMEOUT", "outcome": "leader-timeout", "protocol": "LeaderTimeout", "state": "decided"},
  {"code": 13, "may_change": true, "name": "LEADER_REVEALING", "phase": "leader-revealing", "protocol": "LeaderRevealing", "state": "processing"},
] as const;

export const ALIASES: Record<string, number> = {"ACTIVATED": 2};
export const RETIRED: readonly string[] = ["READY_TO_FINALIZE"];
export const LEGACY_DECODERS: Record<string, Record<string, string>> = {"genlayer-js-1.2.0": {"0": "UNINITIALIZED", "1": "PENDING", "10": "APPEAL_COMMITTING", "11": "READY_TO_FINALIZE", "12": "VALIDATORS_TIMEOUT", "13": "LEADER_TIMEOUT", "2": "PROPOSING", "3": "COMMITTING", "4": "REVEALING", "5": "ACCEPTED", "6": "UNDETERMINED", "7": "FINALIZED", "8": "CANCELED", "9": "APPEAL_REVEALING"}};
export const FINALIZED_OUTCOME_FROM_RESULT: Record<string, string | null> = {"0": null, "1": "accepted", "2": "undetermined", "3": null, "4": "undetermined", "5": "undetermined"};

const canon = (x: string): string => String(x).toUpperCase().replace(/[^A-Z0-9]/g, "");
const BY_CANON: Record<string, number> = Object.fromEntries(STATUSES.map(s => [canon(s.name), s.code]));

/** Protocol ordinal -> status entry. Throws for unknown codes (never guesses). */
export function fromCode(code: number) {
  const s = STATUSES.find(x => x.code === Number(code));
  if (!s || typeof code === "boolean") throw new Error(`unknown GenLayer transaction status code: ${String(code)}`);
  return s;
}

/** Any spelling (LEADER_TIMEOUT, LeaderTimeout) or a producer alias (ACTIVATED) -> status entry. */
export function fromName(name: string) {
  if (Object.prototype.hasOwnProperty.call(ALIASES, name)) return fromCode(ALIASES[name]);
  const c = canon(name);
  if (!Object.prototype.hasOwnProperty.call(BY_CANON, c)) throw new Error(`unknown GenLayer transaction status name: ${name}`);
  return fromCode(BY_CANON[c]);
}

/** Decode an ordinal written by an old client with that client's own table (e.g. "genlayer-js-1.2.0"). */
export function decodeLegacy(decoder: string, code: number): string {
  return LEGACY_DECODERS[decoder][String(code)];
}

/** Outcome of a FINALIZED transaction from its result code, or null when the code cannot say. */
export function finalizedOutcome(result: number): string | null {
  const v = FINALIZED_OUTCOME_FROM_RESULT[String(result)];
  return v === undefined ? null : v;
}
