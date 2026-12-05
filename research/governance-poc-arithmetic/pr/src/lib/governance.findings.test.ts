/**
 * One minimal failing test per finding of the property study. Each test states
 * the behaviour the README / ABI rule implies; on commit 7267ca9 all three fail.
 * Inputs are the shrunk counterexamples, restated with realistic magnitudes.
 */
import { describe, expect, it } from 'vitest'
import { electionQuorumMet, electionQuorumRequired, electionVerdict, voteChecks, voteVerdict } from './governance'
import type { ProposalRules } from './types'

const GEN = 10n ** 18n
const rules = (quorumBps: number, forFloorBps: number, thresholdNum: number, thresholdDen: number): ProposalRules => ({
  quorumBps, forFloorBps, thresholdNum, thresholdDen, requiresRiskReview: false, vetoWindow: 0, extendedVetoWindow: 0,
  reviewWindow: 0, executionWindow: 0, preparation: 0, votingPeriod: 0, lateQuorumWindow: 0,
})

describe('findings', () => {
  it('F1 election quorum: a turnout equal to the displayed requirement is reported as meeting it', () => {
    // Snapshot GES of 1,764,000 GEN plus 7 wei, quorum 10%. The requirement shown on the
    // Elections page is floored; the met flag and the verdict use exact cross-multiplication.
    const ges = 1_764_000n * GEN + 7n
    const required = electionQuorumRequired(1000, ges)
    // At 7267ca9 `required` is 176,400 GEN exactly (floored); the exact figure is 176,400 GEN + 0.7 wei.
    expect(electionQuorumMet(required, 1000, ges)).toBe(true) // fails: false
  })

  it('F1 (verdict form) electionVerdict agrees with the requirement it is shown beside', () => {
    const ges = 1_764_000n * GEN + 7n
    const required = electionQuorumRequired(1000, ges)
    const details: any = { turnout: required, quorumBps: 1000 }
    expect(electionVerdict(details, ges)).toBe('succeeded') // fails: 'failing'
  })

  it('F2 a passing tie is not explained as "a tie fails" (class threshold below one half)', () => {
    // Threshold 1/3, For = Against = 100 GEN, GES 1,000 GEN, quorum 10%, For floor 5%.
    const votes = { for: 100n * GEN, against: 100n * GEN, abstain: 0n }
    const checks = voteChecks(votes, rules(1000, 500, 1, 3), 1_000n * GEN)
    expect(checks.quorumMet && checks.floorMet && checks.thresholdMet).toBe(true)
    const verdict = voteVerdict(1, votes, checks)
    expect(verdict.headline).toBe('Passing so far')
    expect(verdict.reason).not.toMatch(/a tie fails/) // fails
    expect(verdict.reason).toMatch(/were all met/) // fails
  })

  it('F3 "quorum could not be met" is not shown when the quorum is met (quorumBps = 0)', () => {
    const votes = { for: 0n, against: 0n, abstain: 0n }
    const checks = voteChecks(votes, rules(0, 0, 1, 2), 1_000n * GEN)
    expect(checks.quorumMet).toBe(true)
    expect(voteVerdict(1, votes, checks).reason).not.toMatch(/quorum could not be met/) // fails
  })
})
