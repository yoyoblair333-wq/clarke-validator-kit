/**
 * Property tests of the governance arithmetic against an independent reference
 * model (./governanceReference.ts, written from the README and the Clarke ABIs).
 *
 * Drop-in for src/lib/ of genlayerlabs/genlayer-consensus-governance. Needs
 * `fast-check` as a devDependency. Runs 1,000 cases per property by default;
 * set GOV_PBT_RUNS=1000000 for the full study run. Set GOV_PBT_OUT=<dir> to
 * write a JSON record of every property (cases, surviving readings, shrunk
 * counterexamples).
 */
import fc from 'fast-check'
import { afterAll, describe, expect, it } from 'vitest'
import { writeFileSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'
import {
  actionProposalId, actionThreshold, descriptionHash, electionBounds, electionCranks, electionQuorumMet,
  electionQuorumRequired, electionStateOf, electionSubPhase, electionVerdict, encodeActionData, formatPercent,
  freezeKindOf, isStaleRoster, manifestoWithinLimit, nominationCost, normalizeCore, normalizeRules,
  normalizeVotes, payloadHash, voteChecks, voteVerdict, ZERO_HASH,
} from './governance'
import type { ElectionDetails, ProposalRules } from './types'
import * as M from './governanceReference'

const RUNS = Number(process.env.GOV_PBT_RUNS ?? 1000)
const SEED = 20261205
const OUT = process.env.GOV_PBT_OUT
const TIMEOUT = 6 * 60 * 60 * 1000
const record: Record<string, unknown> = {}
afterAll(() => {
  if (!OUT) return
  mkdirSync(OUT, { recursive: true })
  writeFileSync(join(OUT, 'pbt_results.json'), JSON.stringify({ runs: RUNS, seed: SEED, properties: record }, (_k, v) => (typeof v === 'bigint' ? `${v}n` : v), 1))
})

const MAX = M.UINT256_MAX
const big = (max: bigint) => fc.bigInt({ min: 0n, max })
/** uint256 values biased toward the small, the wei-scale and the extreme. */
const u256 = fc.oneof(
  { arbitrary: big(100n), weight: 3 },
  { arbitrary: big(1n << 64n), weight: 2 },
  { arbitrary: big(2_000_000n * 10n ** 18n), weight: 3 },
  { arbitrary: big((1n << 254n) - 1n), weight: 2 },
  { arbitrary: fc.constantFrom(0n, 1n, (1n << 253n), (1n << 254n) - 1n), weight: 1 },
)
const u16 = fc.oneof({ arbitrary: fc.integer({ min: 0, max: 10_000 }), weight: 4 }, { arbitrary: fc.integer({ min: 0, max: 65_535 }), weight: 1 })
const tallyArb = fc.record({ against: u256, for: u256, abstain: u256 })
const rulesOf = (q: number, f: number, n: number, d: number): ProposalRules => ({ quorumBps: q, forFloorBps: f, thresholdNum: n, thresholdDen: d, requiresRiskReview: false, vetoWindow: 0, extendedVetoWindow: 0, reviewWindow: 0, executionWindow: 0, preparation: 0, votingPeriod: 0, lateQuorumWindow: 0 })

/** Cases that sit on a quorum / floor / approval boundary, where readings disagree. */
const boundaryCase = fc.record({ ges: u256, q: u16, f: u16, num: fc.integer({ min: 0, max: 65_535 }), den: fc.integer({ min: 1, max: 65_535 }), dq: fc.integer({ min: -2, max: 2 }), df: fc.integer({ min: -2, max: 2 }), k: big(1n << 80n), da: fc.integer({ min: -2, max: 2 }), split: fc.integer({ min: 0, max: 2 }), abstainOnly: fc.boolean() })
  .map(({ ges, q, f, num, den, dq, df, k, da, split, abstainOnly }) => {
    const need = (ges * BigInt(q) + 9_999n) / 10_000n
    const floor = (ges * BigInt(f) + 9_999n) / 10_000n
    const clamp = (x: bigint) => (x < 0n ? 0n : x)
    if (abstainOnly) return { t: { for: 0n, against: 0n, abstain: clamp(need + BigInt(dq)) }, ges, q, f, num, den }
    let forV = clamp(floor + BigInt(df))
    // approval boundary: For·den = num·(For+Against) when For = num·k, Against = (den−num)·k
    let against = 0n
    if (split === 0 && den >= num) { forV = BigInt(num) * k; against = clamp(BigInt(den - num) * k + BigInt(da)) }
    else if (split === 1) against = clamp(forV + BigInt(da))
    const rest = clamp(need + BigInt(dq) - forV - against)
    return { t: { for: forV, against, abstain: rest }, ges, q, f, num, den }
  })
const voteCase = fc.oneof(
  { arbitrary: fc.record({ t: tallyArb, ges: u256, q: u16, f: u16, num: fc.integer({ min: 0, max: 65_535 }), den: fc.integer({ min: 1, max: 65_535 }) }), weight: 1 },
  { arbitrary: boundaryCase, weight: 1 },
)

/** Intersect the readings that agree with the POC on every case. */
function readingSurvey(id: string, arb: fc.Arbitrary<any>, poc: (c: any) => boolean, readings: (c: any) => Record<string, boolean>) {
  let alive: Set<string> | undefined
  const discriminating: Record<string, number> = {}
  let cases = 0
  fc.assert(fc.property(arb, (c) => {
    cases++
    const r = readings(c)
    const p = poc(c)
    const names = Object.keys(r)
    if (!alive) alive = new Set(names)
    for (const n of names) {
      if (r[n] !== p) { alive.delete(n); discriminating[n] = (discriminating[n] ?? 0) + 1 }
    }
    return true
  }), { numRuns: RUNS, seed: SEED })
  const survivors = [...(alive ?? [])]
  record[id] = { cases, survivors, casesEliminatingEachReading: discriminating }
  return survivors
}

function check(id: string, arb: fc.Arbitrary<any>, pred: (c: any) => boolean, extra: Record<string, unknown> = {}) {
  const res = fc.check(fc.property(arb, pred), { numRuns: RUNS, seed: SEED })
  record[id] = { cases: res.numRuns, failed: res.failed, counterexample: res.failed ? res.counterexample : null, shrinks: res.numShrinks, path: res.counterexamplePath, ...extra }
  return res
}

describe('V: proposal vote arithmetic', () => {
  it('V1 quorum matches one admissible reading', () => {
    const s = readingSurvey('V1', voteCase, (c) => voteChecks(c.t, rulesOf(c.q, c.f, c.num, c.den), c.ges).quorumMet, (c) => M.quorumReadings(c.t, c.ges, c.q))
    expect(s.length).toBeGreaterThan(0)
  }, TIMEOUT)
  it('V2 For floor matches one admissible reading', () => {
    const s = readingSurvey('V2', voteCase, (c) => voteChecks(c.t, rulesOf(c.q, c.f, c.num, c.den), c.ges).floorMet, (c) => M.forFloorReadings(c.t, c.ges, c.f))
    expect(s.length).toBeGreaterThan(0)
  }, TIMEOUT)
  it('V3 approval matches one admissible reading', () => {
    const s = readingSurvey('V3', voteCase, (c) => voteChecks(c.t, rulesOf(c.q, c.f, c.num, c.den), c.ges).thresholdMet, (c) => M.approvalReadings(c.t, c.num, c.den))
    expect(s.length).toBeGreaterThan(0)
  }, TIMEOUT)
  it('V4 monotone in For', () => {
    const r = check('V4', fc.tuple(voteCase, big(1n << 200n)), ([c, d]) => {
      const R = rulesOf(c.q, c.f, c.num, c.den)
      const a = voteChecks(c.t, R, c.ges), b = voteChecks({ ...c.t, for: c.t.for + d }, R, c.ges)
      return (!a.quorumMet || b.quorumMet) && (!a.floorMet || b.floorMet) && (!a.thresholdMet || b.thresholdMet)
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('V5 monotone in Against', () => {
    const r = check('V5', fc.tuple(voteCase, big(1n << 200n)), ([c, d]) => {
      const R = rulesOf(c.q, c.f, c.num, c.den)
      return !(!voteChecks(c.t, R, c.ges).thresholdMet && voteChecks({ ...c.t, against: c.t.against + d }, R, c.ges).thresholdMet)
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('V6 monotone in GES', () => {
    const r = check('V6', fc.tuple(voteCase, big(1n << 200n)), ([c, d]) => {
      const R = rulesOf(c.q, c.f, c.num, c.den)
      const a = voteChecks(c.t, R, c.ges + d), b = voteChecks(c.t, R, c.ges)
      return (!a.quorumMet || b.quorumMet) && (!a.floorMet || b.floorMet)
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('V7 total over uint256, zero GES and abstain-only tallies', () => {
    const r = check('V7', fc.oneof(voteCase, voteCase.map((c) => ({ ...c, ges: 0n })), voteCase.map((c) => ({ ...c, t: { for: 0n, against: 0n, abstain: c.t.abstain } }))), (c) => {
      const x = voteChecks(c.t, rulesOf(c.q, c.f, c.num, c.den), c.ges)
      return typeof x.quorumMet === 'boolean' && typeof x.floorMet === 'boolean' && typeof x.thresholdMet === 'boolean'
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  // V8: the headline, then each sentence of the stated reason, checked against the three checks.
  // Each claim is its own property so each gets its own shrunk counterexample.
  // V8r restricts to GES >= 1, since the contract refuses a zero GES (error ZeroGES).
  const claims: [string, RegExp, (x: ReturnType<typeof voteChecks>) => boolean][] = [
    ['noVotesQuorum', /quorum could not be met/, (x) => !x.quorumMet],
    ['turnoutShort', /did not reach quorum/, (x) => !x.quorumMet],
    ['floorShort', /For votes stayed under/, (x) => !x.floorMet],
    ['tieFails', /a tie fails/, (x) => !x.thresholdMet],
    ['againstOutweighed', /Against outweighed For/, (x) => !x.thresholdMet],
    ['allMet', /were all met/, (x) => x.quorumMet && x.floorMet && x.thresholdMet],
  ]
  const verdictCase = fc.tuple(voteCase, fc.integer({ min: 0, max: 13 }))
  it('V8 headline agrees with the three checks while Active', () => {
    const r = check('V8.headline', verdictCase, ([c]) => {
      const x = voteChecks(c.t, rulesOf(c.q, c.f, c.num, c.den), c.ges)
      return (voteVerdict(1, c.t, x).headline === 'Passing so far') === M.passes(x.quorumMet, x.floorMet, x.thresholdMet)
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  for (const [name, re, holds] of claims) {
    for (const reachable of [false, true]) {
      const id = `V8${reachable ? 'r' : ''}.${name}`
      it(`${id} the reason sentence is true whenever it is shown`, () => {
        let shown = 0
        const r = check(id, verdictCase, ([c, state]) => {
          if (reachable && c.ges === 0n) return true
          const x = voteChecks(c.t, rulesOf(c.q, c.f, c.num, c.den), c.ges)
          const v = voteVerdict(state, c.t, x)
          if (!re.test(v.reason)) return true
          shown++
          return holds(x)
        })
        ;(record[id] as any).timesShown = shown
        expect(r.failed).toBe(false)
      }, TIMEOUT)
    }
  }
  it('V8 a passing tally is explained as passing', () => {
    const r = check('V8.passExplained', verdictCase, ([c]) => {
      const x = voteChecks(c.t, rulesOf(c.q, c.f, c.num, c.den), c.ges)
      return !M.passes(x.quorumMet, x.floorMet, x.thresholdMet) || /were all met/.test(voteVerdict(1, c.t, x).reason)
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('V9 scale invariance', () => {
    const r = check('V9', fc.tuple(voteCase, big(1n << 40n)), ([c, k0]) => {
      const k = k0 + 1n
      const t2 = { for: c.t.for * k, against: c.t.against * k, abstain: c.t.abstain * k }
      if (t2.for + t2.against + t2.abstain > MAX || c.ges * k > MAX) return true
      const R = rulesOf(c.q, c.f, c.num, c.den)
      const a = voteChecks(c.t, R, c.ges), b = voteChecks(t2, R, c.ges * k)
      return a.quorumMet === b.quorumMet && a.floorMet === b.floorMet && a.thresholdMet === b.thresholdMet
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
})

describe('P: percentage display', () => {
  const pctCase = fc.record({ d: fc.oneof(big(1000n), big(2_000_000n * 10n ** 18n), big(MAX)).map((d) => (d === 0n ? 1n : d)), x: fc.double({ min: 0, max: 1, noNaN: true }), raw: u256, k: fc.integer({ min: 0, max: 4 }), mode: fc.boolean() })
    .map(({ d, x, raw, k, mode }) => ({ d, n: mode ? (raw % (d + 1n)) : BigInt(Math.floor(x * 1e6)) * d / 1_000_000n, k }))
  it('P1 within one unit of the last shown digit (n <= d)', () => {
    let maxHalfUnits = 0
    const r = check('P1', pctCase, ({ n, d, k }) => {
      const shown = formatPercent(n, d, k)
      const s = M.parseScaled(shown.replace(/%$/, ''), k)
      if (s === undefined) return false
      const exact2 = 2n * 100n * 10n ** BigInt(k) * n // 2·exact·d
      const err2 = (2n * s * d - exact2) < 0n ? exact2 - 2n * s * d : 2n * s * d - exact2 // 2·|shown−exact|·d
      const halfUnits = Number((err2 * 1000n) / d) / 1000
      if (halfUnits > maxHalfUnits) maxHalfUnits = halfUnits
      return err2 <= 2n * d // |shown − exact| ≤ 1 unit
    })
    ;(record.P1 as any).maxErrorInHalfUnits = maxHalfUnits
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('P2 100% / 0% only when correct rounding gives it (observation)', () => {
    let shown100 = 0, shown0 = 0
    const r = check('P2', pctCase, ({ n, d, k }) => {
      const shown = formatPercent(n, d, k).replace(/%$/, '')
      const s = M.parseScaled(shown, k)!
      const full = 100n * 10n ** BigInt(k)
      const nearest = (2n * full * n + d) / (2n * d) // round half up
      if (n < d && s === full) { shown100++; if (nearest !== full) return false }
      if (n > 0n && s === 0n) { shown0++; if (nearest !== 0n) return false }
      return true
    })
    Object.assign(record.P2 as any, { shown100ForLessThanWhole: shown100, shown0ForNonZero: shown0 })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
})

describe('C: council arithmetic', () => {
  const th = fc.record({ standard: fc.integer({ min: 0, max: 255 }), emergency: fc.integer({ min: 0, max: 255 }), freezeSoft: fc.integer({ min: 0, max: 255 }), freezeHard: fc.integer({ min: 0, max: 255 }) })
  const kindArb = fc.option(fc.integer({ min: 0, max: 255 }), { nil: undefined })
  it('C1 actionThreshold follows R5 where determined', () => {
    let determined = 0
    const unfreeze = new Set<string>()
    const r = check('C1', fc.tuple(fc.integer({ min: 0, max: 6 }), th, kindArb), ([type, t, kind]) => {
      const m = M.thresholdFor(type, t, kind)
      const p = actionThreshold(type, t, kind)
      if (m === 'open') { if (type === 6) unfreeze.add(p === t.standard ? 'standard' : p === t.freezeSoft ? 'soft' : p === t.freezeHard ? 'hard' : 'other'); return true }
      determined++
      return p === m
    })
    Object.assign(record.C1 as any, { determinedCases: determined, unfreezeUses: [...unfreeze] })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('C2 actionThreshold always returns a configured threshold', () => {
    const r = check('C2', fc.tuple(fc.integer({ min: 0, max: 6 }), th, kindArb), ([type, t, kind]) => {
      const p = actionThreshold(type, t, kind)
      return [t.standard, t.emergency, t.freezeSoft, t.freezeHard].includes(p)
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  const idArb = fc.oneof(big(1000n), big(MAX), fc.constantFrom(0n, MAX))
  it('C3 freeze kind round-trips', () => {
    const r = check('C3', fc.tuple(fc.integer({ min: 0, max: 6 }), fc.integer({ min: 0, max: 255 }), idArb), ([type, kind, id]) => {
      const data = encodeActionData(type, { proposalId: id.toString(), newClass: '3', payloadHash: ZERO_HASH, approvalExpiry: '1', freezeKind: kind })
      const got = freezeKindOf(type, data)
      return type === 5 ? got === kind : got === undefined
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('C4 proposal id round-trips over uint256', () => {
    const r = check('C4', fc.tuple(fc.integer({ min: 0, max: 6 }), idArb, fc.integer({ min: 0, max: 6 })), ([type, id, cls]) => {
      const data = encodeActionData(type, { proposalId: id.toString(), newClass: String(cls), payloadHash: ZERO_HASH, approvalExpiry: '1', freezeKind: 0 })
      const got = actionProposalId(type, data)
      return M.PROPOSAL_ACTIONS.includes(type) ? got === id : got === undefined
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('C5 stale roster follows R6', () => {
    const v = fc.option(fc.oneof(big(10n), big((1n << 64n) - 1n)), { nil: undefined })
    const exemptTypes = new Set<number>()
    const r = check('C5', fc.tuple(fc.integer({ min: 0, max: 6 }), v, v), ([type, rv, mv]) => {
      const p = isStaleRoster(type, rv, mv), m = M.isStale(rv, mv)
      if (p !== m && !p && m) { exemptTypes.add(type); return true } // C8: a type the POC exempts
      return p === m
    })
    Object.assign(record.C5 as any, { typesThePocExempts: [...exemptTypes] })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
})

describe('E: election arithmetic', () => {
  const states = [-1, 0, 1, 2, 3, 4, 5, 6, 7]
  const grid = states.flatMap((s) => [false, true].flatMap((a) => [false, true].map((b) => [s, a, b] as const)))
  it('E1 to E3 cranks (exhaustive, 36 inputs)', () => {
    const fails: unknown[] = []
    for (const [s, opened, sealed] of grid) {
      const cr = electionCranks(s, opened, sealed)
      const exp = M.expectedCrank(s, opened, sealed)
      if (cr.length > 1) fails.push({ id: 'E1', s, opened, sealed, cr })
      if (exp === 'none' && cr.length !== 0) fails.push({ id: 'E3', s, opened, sealed, cr })
      if (exp !== 'none' && exp !== 'open' && (cr.length !== 1 || M.crankKindOf(cr[0].fn + ' ' + cr[0].label) !== exp)) fails.push({ id: 'E2', s, opened, sealed, cr })
    }
    record.E1_E3 = { cases: grid.length, failures: fails }
    expect(fails).toEqual([])
  })
  const qArb = fc.record({ t: u256, b: u16, g: u256 })
  it('E4 the displayed requirement and the met flag agree', () => {
    const r = check('E4', qArb, ({ t, b, g }) => electionQuorumMet(t, b, g) === (t >= electionQuorumRequired(b, g)))
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('E4b boundary-targeted: turnout equal to the displayed requirement', () => {
    const r = check('E4b', fc.record({ b: u16, g: u256 }), ({ b, g }) => { const req = electionQuorumRequired(b, g); return electionQuorumMet(req, b, g) })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('E5 election quorum matches one reading', () => {
    const arb = fc.oneof(qArb, fc.record({ b: u16, g: u256, d: fc.integer({ min: -2, max: 2 }) }).map(({ b, g, d }) => { const x = (BigInt(b) * g) / 10_000n + BigInt(d); return { t: x < 0n ? 0n : x, b, g } }))
    const s = readingSurvey('E5', arb, ({ t, b, g }) => electionQuorumMet(t, b, g), ({ t, b, g }) => M.electionQuorumReadings(t, b, g))
    expect(s.length).toBeGreaterThan(0)
  }, TIMEOUT)
  const t48 = fc.bigInt({ min: 0n, max: (1n << 48n) - 1n })
  const electionArb = fc.record({ creationTime: t48, fStart: fc.bigInt({ min: 0n, max: 1n << 40n }), offs: fc.array(fc.bigInt({ min: 0n, max: 1n << 40n }), { minLength: 4, maxLength: 4 }), settled: fc.boolean(), failed: fc.boolean(), snap: fc.bigInt({ min: 0n, max: 1n << 40n }) })
    .map(({ creationTime, fStart, offs, settled, failed, snap }) => {
      const [a, b, c, d] = [...offs].sort((x, y) => (x < y ? -1 : x > y ? 1 : 0))
      return { kind: 1, cohortId: 0, seatsAtStake: 3, creationTime, fStart, registrationEnd: a, nominationEnd: b, voteStartOffset: c, voteEndOffset: d, endorsementSnapshot: snap, quorumBps: 1000, sealed: false, settled, failed, termEnd: 0n, parentElection: 0n, turnout: 0n, rankingCommitment: ZERO_HASH, minSupportBps: 0, refundFloorBps: 0, gesRegistry: ZERO_HASH as any, slateCap: 9, alternateSlots: 3 } as ElectionDetails
    })
  it('E6 freezes shift every boundary by exactly the time frozen', () => {
    const r = check('E6', fc.tuple(electionArb, fc.bigInt({ min: 0n, max: 1n << 40n }), fc.bigInt({ min: 0n, max: 1n << 40n })), ([e, f, d]) => {
      const ft = e.fStart + f
      const a = electionBounds(e, ft), b = electionBounds(e, ft + d)
      const okModel = a.voteEnd === M.wallInstant(e, e.voteEndOffset, ft) && a.registrationEnd === M.wallInstant(e, e.registrationEnd, ft) && a.nominationEnd === M.wallInstant(e, e.nominationEnd, ft) && a.voteStart === M.wallInstant(e, e.voteStartOffset, ft)
      return okModel && b.registrationEnd - a.registrationEnd === d && b.nominationEnd - a.nominationEnd === d && b.voteStart - a.voteStart === d && b.voteEnd - a.voteEnd === d
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('E7 phase is non-decreasing in elapsed time', () => {
    const r = check('E7', fc.tuple(electionArb, fc.bigInt({ min: 0n, max: 1n << 42n }), fc.bigInt({ min: 0n, max: 1n << 42n })), ([e, x, y]) => {
      const [lo, hi] = x <= y ? [x, y] : [y, x]
      const sl = electionSubPhase(e, lo), sh = electionSubPhase(e, hi)
      const subOk = !(sl === 'endorsement' && sh === 'registration')
      return electionStateOf(e, lo) <= electionStateOf(e, hi) && subOk
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('E8 electionVerdict agrees with electionQuorumMet', () => {
    const r = check('E8', fc.tuple(electionArb, u256, u16, fc.option(u256, { nil: undefined })), ([e, t, b, g]) => {
      const v = electionVerdict({ ...e, turnout: t, quorumBps: b }, g)
      if (g === undefined) return v === 'unknown'
      return v === (electionQuorumMet(t, b, g) ? 'succeeded' : 'failing')
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
})

describe('N: nomination cost', () => {
  const econ = fc.record({ candidateBond: u256, registrationFee: u256, storageFeePerByte: fc.oneof(big(10n ** 18n), big(1n << 200n)) })
  const bytes = fc.oneof(fc.integer({ min: 0, max: 2048 }), fc.integer({ min: 0, max: 20_000 }))
  it('N1 bond + fees == total, exact', () => {
    const r = check('N1', fc.tuple(bytes, econ), ([n, e]) => {
      const c = nominationCost(n, e)
      return c.bond + c.fees === c.total && c.bond === e.candidateBond && c.fees === e.registrationFee + e.storageFeePerByte * BigInt(c.billableBytes)
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  it('N2 storage term matches a free-allowance reading; size cap is a threshold', () => {
    const candidates = [0, 512, 1000, 1024, 2048]
    const s = readingSurvey('N2', fc.tuple(bytes, econ), () => true,
      ([n, e]) => Object.fromEntries(candidates.map((F) => [`free=${F}`, nominationCost(n, e).total === M.nominationTotal(n, e.candidateBond, e.registrationFee, e.storageFeePerByte, F) ? true : false])))
    // the cap: the largest size still accepted
    let cap = -1
    for (let n = 0; n <= 70_000; n++) if (manifestoWithinLimit(n)) cap = n; else if (cap >= 0) break
    let monotone = true
    for (let n = 0; n <= 70_000; n++) if (manifestoWithinLimit(n) !== (n <= cap)) monotone = false
    Object.assign(record.N2 as any, { largestAcceptedManifestoBytes: cap, capIsThreshold: monotone })
    expect(s.length).toBeGreaterThan(0)
    expect(monotone).toBe(true)
  }, TIMEOUT)
})

describe('H: commitments', () => {
  const str = fc.oneof(fc.string({ unit: 'binary', maxLength: 300 }), fc.string({ unit: 'grapheme', maxLength: 300 }), fc.string({ maxLength: 300 }), fc.string({ unit: 'binary', minLength: 130, maxLength: 1000 }))
  it('H1 descriptionHash == keccak256(utf8(s))', () => {
    const r = check('H1', str, (s) => descriptionHash(s) === M.modelDescriptionHash(s))
    expect(r.failed).toBe(false)
  }, TIMEOUT)
  const hexBytes = (min: number, max: number) => fc.uint8Array({ minLength: min, maxLength: max }).map((b) => M.toHex(b))
  const opArb = fc.record({ target: hexBytes(20, 20), selector: hexBytes(4, 4), args: hexBytes(0, 300), value: fc.oneof(big(1000n), big(MAX)) })
  it('H2 payloadHash matches one C12 reading', () => {
    const nonEmpty = readingSurvey('H2', fc.array(opArb, { minLength: 1, maxLength: 8 }), () => true, (ops) => {
      const p = payloadHash(ops as any)
      return Object.fromEntries(Object.entries(M.payloadHashReadings(ops)).map(([k, v]) => [k, v === p]))
    })
    const empty = M.payloadHashReadings([])
    ;(record.H2 as any).emptyList = { poc: payloadHash([]), readings: empty, pocMatchesAReading: Object.values(empty).includes(payloadHash([])) }
    expect(nonEmpty.length).toBeGreaterThan(0)
  }, TIMEOUT)
  it('H3 export a frozen vector sample for the stdlib re-derivation', () => {
    if (!OUT) return
    mkdirSync(OUT, { recursive: true })
    const vecs: unknown[] = []
    fc.assert(fc.property(str, fc.array(opArb, { minLength: 0, maxLength: 4 }), (s, ops) => { vecs.push({ s, d: descriptionHash(s), ops: ops.map((o) => ({ ...o, value: o.value.toString() })), p: payloadHash(ops as any) }); return true }), { numRuns: 10_000, seed: SEED })
    writeFileSync(join(OUT, 'hash_vectors.json'), JSON.stringify(vecs))
    record.H3 = { exported: vecs.length }
  }, TIMEOUT)
})

describe('D: decoding', () => {
  it('D1 normalizers are lossless at every ABI bound', () => {
    const u = (bits: number) => fc.oneof(fc.constantFrom(0n, (1n << BigInt(bits)) - 1n), fc.bigInt({ min: 0n, max: (1n << BigInt(bits)) - 1n }))
    const n = (bits: number) => u(bits).map(Number)
    const r = check('D1', fc.record({ id: u(256), classId: n(8), ct: n(48), fs: n(48), ve: n(48), tl: u(64), q: n(16), f: n(16), num: n(16), den: n(16), w: n(48), v: fc.tuple(u(256), u(256), u(256)) }), (x) => {
      const core = normalizeCore({ id: x.id, proposer: '0x01', classId: x.classId, creationTime: x.ct, fStart: x.fs, voteEnd: x.ve, payloadHash: ZERO_HASH, classTimelock: x.tl, retryAllowed: true, descriptionHash: ZERO_HASH })
      const rules = normalizeRules({ quorumBps: x.q, forFloorBps: x.f, thresholdNum: x.num, thresholdDen: x.den, requiresRiskReview: false, vetoWindow: x.w, extendedVetoWindow: x.w, reviewWindow: x.w, executionWindow: x.w, preparation: x.w, votingPeriod: x.w, lateQuorumWindow: x.w })
      const votes = normalizeVotes(x.v)
      return core.id === x.id && core.classTimelock === x.tl && core.creationTime === x.ct && core.fStart === x.fs && core.voteEnd === x.ve && core.classId === x.classId
        && rules.quorumBps === x.q && rules.thresholdDen === x.den && rules.lateQuorumWindow === x.w
        && votes.against === x.v[0] && votes.for === x.v[1] && votes.abstain === x.v[2]
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
})

describe('X: exploratory, not pre-registered', () => {
  // Exploratory: fails by design at ratios above about 9e12 %, which no real tally reaches. Opt in with GOV_PBT_EXPLORATORY=1.
  it.skipIf(!process.env.GOV_PBT_EXPLORATORY)('X1 formatPercent when the numerator exceeds the denominator (turnout over the quorum requirement)', () => {
    const r = check('X1', fc.record({ d: fc.oneof(big(1000n), big(10n ** 24n)).map((d) => (d === 0n ? 1n : d)), m: fc.oneof(big(1000n), big(1n << 128n)) }).map(({ d, m }) => ({ d, n: d * m + m })), ({ n, d }) => {
      const shown = formatPercent(n, d, 1).replace(/%$/, '')
      const s = M.parseScaled(shown, 1)
      if (s === undefined) return false
      const e2 = 2n * 1000n * n
      const err2 = 2n * s * d > e2 ? 2n * s * d - e2 : e2 - 2n * s * d
      return err2 <= 2n * d
    })
    expect(r.failed).toBe(false)
  }, TIMEOUT)
})
