/**
 * Study-only: exports POC outputs on a fixed sample so verify.py can re-derive
 * the headline results with the Python standard library. Not part of the PR.
 * Run inside the POC checkout with GOV_PBT_OUT set.
 */
import fc from 'fast-check'
import { it } from 'vitest'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { electionQuorumMet, electionQuorumRequired, voteChecks, voteVerdict } from './governance'

const OUT = process.env.GOV_PBT_OUT ?? '/tmp/gov17/vectors'
const SEED = 20261205
const big = (max: bigint) => fc.bigInt({ min: 0n, max })
const u256 = fc.oneof(big(100n), big(1n << 64n), big(2_000_000n * 10n ** 18n), big((1n << 254n) - 1n))
const u16 = fc.oneof(fc.integer({ min: 0, max: 10_000 }), fc.integer({ min: 0, max: 65_535 }))
const s = (x: bigint) => x.toString()

it('export vote and election vectors', () => {
  mkdirSync(OUT, { recursive: true })
  const votes: unknown[] = []
  // near-boundary cases: tallies built around the ceil requirement, threshold boundary, ties
  fc.assert(fc.property(u256, u16, u16, fc.integer({ min: 0, max: 65_535 }), fc.integer({ min: 1, max: 65_535 }), fc.integer({ min: -2, max: 2 }), fc.integer({ min: -2, max: 2 }), big(1n << 60n), fc.integer({ min: 0, max: 3 }), u256, u256, u256,
    (ges, q, f, num, den, dq, df, k, mode, a, b, c) => {
      const clamp = (x: bigint) => (x < 0n ? 0n : x)
      const need = (ges * BigInt(q) + 9_999n) / 10_000n, fl = (ges * BigInt(f) + 9_999n) / 10_000n
      let t = { for: a, against: b, abstain: c }
      if (mode === 1) { const fo = clamp(fl + BigInt(df)); t = { for: fo, against: fo, abstain: clamp(need + BigInt(dq) - 2n * fo) } }
      if (mode === 2 && den >= num) { const fo = BigInt(num) * k; const ag = clamp(BigInt(den - num) * k + BigInt(dq)); t = { for: fo, against: ag, abstain: clamp(need - fo - ag) } }
      if (mode === 3) t = { for: 0n, against: 0n, abstain: clamp(need + BigInt(dq)) }
      const r = { quorumBps: q, forFloorBps: f, thresholdNum: num, thresholdDen: den, requiresRiskReview: false, vetoWindow: 0, extendedVetoWindow: 0, reviewWindow: 0, executionWindow: 0, preparation: 0, votingPeriod: 0, lateQuorumWindow: 0 }
      const x = voteChecks(t, r, ges)
      const v = voteVerdict(1, t, x)
      votes.push({ t: { for: s(t.for), against: s(t.against), abstain: s(t.abstain) }, ges: s(ges), q, f, num, den, quorumMet: x.quorumMet, floorMet: x.floorMet, thresholdMet: x.thresholdMet, headline: v.headline, reason: v.reason })
      return true
    }), { numRuns: 20_000, seed: SEED })
  writeFileSync(join(OUT, 'vote_vectors.json'), JSON.stringify(votes))

  const elections: unknown[] = []
  fc.assert(fc.property(u256, u16, u256, fc.integer({ min: -2, max: 2 }), fc.boolean(), (g, b, t0, d, near) => {
    const req = electionQuorumRequired(b, g)
    const t = near ? (req + BigInt(d) < 0n ? 0n : req + BigInt(d)) : t0
    elections.push({ turnout: s(t), bps: b, ges: s(g), required: s(req), met: electionQuorumMet(t, b, g) })
    return true
  }), { numRuns: 20_000, seed: SEED })
  writeFileSync(join(OUT, 'election_vectors.json'), JSON.stringify(elections))
}, 600_000)
