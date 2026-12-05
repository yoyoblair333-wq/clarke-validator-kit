/**
 * Independent reference model of the governance arithmetic, written from the
 * POC README and the Clarke governance ABIs only (rules R1 to R12 and open
 * choices C1 to C12 in PREREGISTRATION.md). It does not import, and was not
 * derived from, the code it is compared with. Where a source leaves a choice
 * open, every admissible reading is computed and returned by name.
 *
 * Pure TypeScript, no dependencies.
 */

export const BPS = 10_000n
export const UINT256_MAX = (1n << 256n) - 1n

export interface Tally { against: bigint; for: bigint; abstain: bigint }

// ── R1, R3, C1 to C3: quorum and For floor ─────────────────────────────────

export type Cmp = 'exact' | 'floor' | 'strict'
export const CMPS: Cmp[] = ['exact', 'floor', 'strict']

/** Does `votes` reach `bps` basis points of `ges`, under comparison reading `cmp`? */
export function fractionMet(votes: bigint, ges: bigint, bps: bigint, cmp: Cmp): boolean {
  switch (cmp) {
    case 'exact': return votes * BPS >= ges * bps
    case 'floor': return votes >= (ges * bps) / BPS
    case 'strict': return votes * BPS > ges * bps
  }
}

export type QuorumBasis = 'FAA' | 'FAb' | 'FA'
export const QUORUM_BASES: QuorumBasis[] = ['FAA', 'FAb', 'FA']

export function quorumVotes(t: Tally, basis: QuorumBasis): bigint {
  switch (basis) {
    case 'FAA': return t.for + t.against + t.abstain
    case 'FAb': return t.for + t.abstain
    case 'FA': return t.for + t.against
  }
}

/** All nine C1×C2 readings of "quorum met". */
export function quorumReadings(t: Tally, ges: bigint, quorumBps: number): Record<string, boolean> {
  const out: Record<string, boolean> = {}
  for (const b of QUORUM_BASES) for (const c of CMPS) out[`${b}:${c}`] = fractionMet(quorumVotes(t, b), ges, BigInt(quorumBps), c)
  return out
}

/** The quorum requirement in votes, under the two integer readings of C2. */
export function quorumRequired(ges: bigint, bps: number): { floor: bigint; ceil: bigint } {
  const p = ges * BigInt(bps)
  return { floor: p / BPS, ceil: (p + BPS - 1n) / BPS }
}

/** All three C3 readings of "For floor met". */
export function forFloorReadings(t: Tally, ges: bigint, forFloorBps: number): Record<string, boolean> {
  const out: Record<string, boolean> = {}
  for (const c of CMPS) out[c] = fractionMet(t.for, ges, BigInt(forFloorBps), c)
  return out
}

// ── R2, C4 to C6: exact rational approval ──────────────────────────────────

export type ApprovalDen = 'FA' | 'FAA'
export type ApprovalCmp = 'ge' | 'gt'
export type ZeroDen = 'approved' | 'not' | 'literal'

/** All twelve C4×C5×C6 readings of "approved". thresholdDen must be > 0. */
export function approvalReadings(t: Tally, num: number, den: number): Record<string, boolean> {
  const out: Record<string, boolean> = {}
  const N = BigInt(num), Dn = BigInt(den)
  for (const d of ['FA', 'FAA'] as ApprovalDen[]) {
    const D = d === 'FA' ? t.for + t.against : t.for + t.against + t.abstain
    for (const c of ['ge', 'gt'] as ApprovalCmp[]) {
      const literal = c === 'ge' ? t.for * Dn >= N * D : t.for * Dn > N * D
      for (const z of ['approved', 'not', 'literal'] as ZeroDen[]) {
        out[`${d}:${c}:${z}`] = D === 0n ? (z === 'approved' ? true : z === 'not' ? false : literal) : literal
      }
    }
  }
  return out
}

/** R4: the vote passes only if all three independent checks hold. */
export function passes(quorum: boolean, forFloor: boolean, approved: boolean): boolean {
  return quorum && forFloor && approved
}

// ── P: exact percentage, for display checks ────────────────────────────────

/**
 * The exact value of 100·n/d scaled by 10^digits, as a rational floor and
 * remainder, so a display can be checked to within one unit of its last digit
 * without any floating point.
 */
export function percentScaled(n: bigint, d: bigint, digits: number): { floor: bigint; exact: boolean } {
  const s = 100n * 10n ** BigInt(digits) * n
  return { floor: s / d, exact: s % d === 0n }
}

/** Parse a displayed decimal like "66.7", "100", "0.0" into an integer scaled by 10^digits. */
export function parseScaled(text: string, digits: number): bigint | undefined {
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text)
  if (!m) return undefined
  const frac = (m[3] ?? '').padEnd(digits, '0')
  if (frac.length > digits) return undefined
  const v = BigInt(m[2] + frac)
  return m[1] === '-' ? -v : v
}

// ── R5, C7: council thresholds ─────────────────────────────────────────────

/** Action-type ordinals as named in the README and types.ts. */
export const ACTION = { DesignateSpam: 0, VoidProposal: 1, RaiseClass: 2, RiskReview: 3, EmergencyApprove: 4, Freeze: 5, Unfreeze: 6 } as const
export const FREEZE_SOFT = 0
export const FREEZE_HARD = 1

export interface Thresholds { standard: number; emergency: number; freezeSoft: number; freezeHard: number }

/** R5. Returns 'open' where C7 leaves the answer open. */
export function thresholdFor(actionType: number, t: Thresholds, freezeKind?: number): number | 'open' {
  switch (actionType) {
    case ACTION.DesignateSpam:
    case ACTION.VoidProposal:
    case ACTION.RaiseClass:
    case ACTION.RiskReview:
      return t.standard
    case ACTION.EmergencyApprove:
      return t.emergency
    case ACTION.Freeze:
      if (freezeKind === FREEZE_SOFT) return t.freezeSoft
      if (freezeKind === FREEZE_HARD) return t.freezeHard
      return 'open'
    default:
      return 'open'
  }
}

/** Action types whose payload names a proposal (README Phase 2: the four that target a proposal). */
export const PROPOSAL_ACTIONS: number[] = [ACTION.DesignateSpam, ACTION.VoidProposal, ACTION.RaiseClass, ACTION.RiskReview]

// ── R6, C8: stale roster ───────────────────────────────────────────────────

/** R6: stale iff both versions are known and the action's is older. */
export function isStale(rosterVersion: bigint | undefined, membershipVersion: bigint | undefined): boolean {
  return rosterVersion !== undefined && membershipVersion !== undefined && rosterVersion < membershipVersion
}

// ── R7: election cranks ────────────────────────────────────────────────────

/** Election state ordinals; names as listed by the POC for the ABI enum. */
export const ELECTION = { Scheduled: 0, Nomination: 1, Preparation: 2, Voting: 3, Succeeded: 4, Failed: 5, Settled: 6 } as const
export type CrankKind = 'openEndorsement' | 'sealSlate' | 'castBallot' | 'settle'

/** R7: the one crank each phase offers, or none. Flags say whether the crank's effect already happened. */
export function expectedCrank(state: number, endorsementOpened: boolean, sealed: boolean): CrankKind | 'none' | 'open' {
  switch (state) {
    case ELECTION.Nomination: return endorsementOpened ? 'open' : 'openEndorsement'
    case ELECTION.Preparation: return sealed ? 'open' : 'sealSlate'
    case ELECTION.Voting: return 'castBallot'
    case ELECTION.Succeeded: return 'settle'
    case ELECTION.Scheduled:
    case ELECTION.Failed:
    case ELECTION.Settled:
      return 'none'
    default: return 'open'
  }
}

/** Classify a crank by its label or function name. */
export function crankKindOf(text: string): CrankKind | 'unknown' {
  const s = text.toLowerCase()
  if (s.includes('endorse')) return 'openEndorsement'
  if (s.includes('seal')) return 'sealSlate'
  if (s.includes('ballot') || s.includes('vote')) return 'castBallot'
  if (s.includes('settle')) return 'settle'
  return 'unknown'
}

// ── R8, R9, C9, C10: election clock and quorum ─────────────────────────────

export interface ElectionClockInput { creationTime: bigint; fStart: bigint }

/** R8: wall instant of an unfrozen offset, given the clock's frozen total now. */
export function wallInstant(e: ElectionClockInput, offset: bigint, frozenTotalNow: bigint): bigint {
  return e.creationTime + offset + (frozenTotalNow - e.fStart)
}

/** R9 with C10: every reading of "turnout meets quorum". */
export function electionQuorumReadings(turnout: bigint, bps: number, ges: bigint): Record<Cmp, boolean> {
  return { exact: fractionMet(turnout, ges, BigInt(bps), 'exact'), floor: fractionMet(turnout, ges, BigInt(bps), 'floor'), strict: fractionMet(turnout, ges, BigInt(bps), 'strict') }
}

// ── R10, C11: nomination cost ──────────────────────────────────────────────

/** R10 with C11: cost for a manifesto of `bytes` bytes, given a free allowance. */
export function nominationTotal(bytes: number, bond: bigint, fee: bigint, perByte: bigint, freeBytes: number): bigint {
  const billable = BigInt(Math.max(0, bytes - freeBytes))
  return bond + fee + perByte * billable
}

// ── R11, C12: Keccak-256 and ABI encoding, written from FIPS 202 / the Solidity ABI spec ─

const RC: [number, number][] = [
  [0x00000001, 0x00000000], [0x00008082, 0x00000000], [0x0000808a, 0x80000000], [0x80008000, 0x80000000],
  [0x0000808b, 0x00000000], [0x80000001, 0x00000000], [0x80008081, 0x80000000], [0x00008009, 0x80000000],
  [0x0000008a, 0x00000000], [0x00000088, 0x00000000], [0x80008009, 0x00000000], [0x8000000a, 0x00000000],
  [0x8000808b, 0x00000000], [0x0000008b, 0x80000000], [0x00008089, 0x80000000], [0x00008003, 0x80000000],
  [0x00008002, 0x80000000], [0x00000080, 0x80000000], [0x0000800a, 0x00000000], [0x8000000a, 0x80000000],
  [0x80008081, 0x80000000], [0x00008080, 0x80000000], [0x80000001, 0x00000000], [0x80008008, 0x80000000],
]
const ROT = [0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14]

function keccakF(lo: Uint32Array, hi: Uint32Array): void {
  const Clo = new Uint32Array(5), Chi = new Uint32Array(5)
  const Blo = new Uint32Array(25), Bhi = new Uint32Array(25)
  for (let r = 0; r < 24; r++) {
    for (let x = 0; x < 5; x++) {
      Clo[x] = lo[x] ^ lo[x + 5] ^ lo[x + 10] ^ lo[x + 15] ^ lo[x + 20]
      Chi[x] = hi[x] ^ hi[x + 5] ^ hi[x + 10] ^ hi[x + 15] ^ hi[x + 20]
    }
    for (let x = 0; x < 5; x++) {
      const a = (x + 4) % 5, b = (x + 1) % 5
      const dlo = Clo[a] ^ ((Clo[b] << 1) | (Chi[b] >>> 31))
      const dhi = Chi[a] ^ ((Chi[b] << 1) | (Clo[b] >>> 31))
      for (let y = 0; y < 25; y += 5) { lo[x + y] ^= dlo; hi[x + y] ^= dhi }
    }
    for (let x = 0; x < 5; x++) for (let y = 0; y < 5; y++) {
      const i = x + 5 * y, j = y + 5 * ((2 * x + 3 * y) % 5), n = ROT[i]
      let l = lo[i], h = hi[i]
      if (n >= 32) { const t = l; l = h; h = t }
      const m = n % 32
      if (m) { const nl = (l << m) | (h >>> (32 - m)); const nh = (h << m) | (l >>> (32 - m)); l = nl; h = nh }
      Blo[j] = l; Bhi[j] = h
    }
    for (let y = 0; y < 25; y += 5) for (let x = 0; x < 5; x++) {
      lo[x + y] = Blo[x + y] ^ (~Blo[(x + 1) % 5 + y] & Blo[(x + 2) % 5 + y])
      hi[x + y] = Bhi[x + y] ^ (~Bhi[(x + 1) % 5 + y] & Bhi[(x + 2) % 5 + y])
    }
    lo[0] ^= RC[r][0]; hi[0] ^= RC[r][1]
  }
}

/** Keccak-256 (the pre-standard padding Ethereum uses). */
export function keccak256(data: Uint8Array): Uint8Array {
  const rate = 136
  const padded = new Uint8Array(Math.ceil((data.length + 1) / rate) * rate)
  padded.set(data); padded[data.length] ^= 0x01; padded[padded.length - 1] ^= 0x80
  const lo = new Uint32Array(25), hi = new Uint32Array(25)
  for (let off = 0; off < padded.length; off += rate) {
    for (let i = 0; i < rate / 8; i++) {
      const p = off + 8 * i
      lo[i] ^= padded[p] | (padded[p + 1] << 8) | (padded[p + 2] << 16) | (padded[p + 3] << 24)
      hi[i] ^= padded[p + 4] | (padded[p + 5] << 8) | (padded[p + 6] << 16) | (padded[p + 7] << 24)
    }
    keccakF(lo, hi)
  }
  const out = new Uint8Array(32)
  for (let i = 0; i < 4; i++) for (let b = 0; b < 4; b++) { out[8 * i + b] = (lo[i] >>> (8 * b)) & 0xff; out[8 * i + 4 + b] = (hi[i] >>> (8 * b)) & 0xff }
  return out
}

export function toHex(b: Uint8Array): string { return '0x' + Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('') }
export function fromHex(h: string): Uint8Array {
  const s = h.startsWith('0x') ? h.slice(2) : h
  const out = new Uint8Array(s.length / 2)
  for (let i = 0; i < out.length; i++) out[i] = parseInt(s.slice(2 * i, 2 * i + 2), 16)
  return out
}

/** UTF-8 encoding per WHATWG: lone surrogates become U+FFFD. */
export function utf8(s: string): Uint8Array {
  const bytes: number[] = []
  for (let i = 0; i < s.length; i++) {
    let c = s.charCodeAt(i)
    if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length) {
      const d = s.charCodeAt(i + 1)
      if (d >= 0xdc00 && d <= 0xdfff) { c = 0x10000 + ((c - 0xd800) << 10) + (d - 0xdc00); i++ } else c = 0xfffd
    } else if (c >= 0xd800 && c <= 0xdfff) c = 0xfffd
    if (c < 0x80) bytes.push(c)
    else if (c < 0x800) bytes.push(0xc0 | (c >> 6), 0x80 | (c & 63))
    else if (c < 0x10000) bytes.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
    else bytes.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
  }
  return Uint8Array.from(bytes)
}

/** R11: descriptionHash reading = keccak256(utf8(description)). */
export function modelDescriptionHash(s: string): string { return toHex(keccak256(utf8(s))) }

export interface Op { target: string; selector: string; args: string; value: bigint }

function word(n: bigint): Uint8Array { const o = new Uint8Array(32); for (let i = 31; i >= 0; i--) { o[i] = Number(n & 0xffn); n >>= 8n } return o }
function concat(parts: Uint8Array[]): Uint8Array { const n = parts.reduce((a, p) => a + p.length, 0); const o = new Uint8Array(n); let k = 0; for (const p of parts) { o.set(p, k); k += p.length } return o }
function padRight(b: Uint8Array): Uint8Array { const o = new Uint8Array(Math.ceil(b.length / 32) * 32); o.set(b); return o }

/** ABI encoding of one Operation tuple (address, bytes4, bytes, uint256): dynamic, so head-tail. */
function encodeOp(op: Op): Uint8Array {
  const addr = word(BigInt(op.target))
  const sel = new Uint8Array(32); sel.set(fromHex(op.selector).slice(0, 4))
  const args = fromHex(op.args)
  const head = concat([addr, sel, word(128n), word(op.value)])
  return concat([head, word(BigInt(args.length)), padRight(args)])
}

/** abi.encode(Operation[]) for a single dynamic-array argument: offset, length, element offsets, elements. */
export function abiEncodeOps(ops: Op[], wrapInTuple: boolean): Uint8Array {
  const elems = ops.map(encodeOp)
  const offsets: Uint8Array[] = []
  let off = 32n * BigInt(ops.length)
  for (const e of elems) { offsets.push(word(off)); off += BigInt(e.length) }
  const array = concat([word(BigInt(ops.length)), ...offsets, ...elems])
  // abi.encode(ops) with ops a single dynamic parameter: a 32-byte offset (0x20) then the array.
  // abi.encode of the bare array value without the outer offset is the other reading.
  return wrapInTuple ? concat([word(32n), array]) : array
}

/** C12: every admissible payloadHash reading. */
export function payloadHashReadings(ops: Op[]): Record<string, string> {
  const perOp = ops.map((op) => keccak256(encodeOp(op)))
  const packed = concat(ops.map((op) => concat([fromHex(op.target), fromHex(op.selector), fromHex(op.args), word(op.value)])))
  return {
    'abi.encode(Operation[])': toHex(keccak256(abiEncodeOps(ops, true))),
    'array-body-without-offset': toHex(keccak256(abiEncodeOps(ops, false))),
    'hash-of-per-op-hashes': toHex(keccak256(concat(perOp))),
    'encodePacked': toHex(keccak256(packed)),
  }
}
