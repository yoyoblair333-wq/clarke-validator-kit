# Pre-registration: the governance POC's vote, quorum and council arithmetic

Written 5 Dec 2026, before any property test was written or run, and before the bodies of the functions under test were read. Only the exported names, the parameter lists and `src/lib/types.ts` (the shared type file) had been looked at. The machine-readable list of every property is `prereg.json`. The reference model (`model/reference.ts`, and its stdlib twin `model/reference.py`) is committed in the same commit, so it is fixed before it meets the code it checks. SHA-256 of all three is in `PREREGISTRATION.sha256`.

## System under test (pinned)

- `github.com/genlayerlabs/genlayer-consensus-governance` at commit `7267ca99752529753a4ddf503d0118563acee68d` (9 Nov 2026). Its own test suite passes unmodified at this commit (5 files, 59 tests), run on Node 22 before anything was added.
- Functions under test, all in `src/lib/governance.ts`: `voteChecks`, `voteVerdict`, `formatPercent`, `actionThreshold`, `encodeActionData`, `freezeKindOf`, `actionProposalId`, `isStaleRoster`, `electionCranks`, `electionQuorumRequired`, `electionQuorumMet`, `electionVerdict`, `electionBounds`, `electionStateOf`, `electionSubPhase`, `nominationCost`, `manifestoWithinLimit`, `descriptionHash`, `payloadHash`, `normalizeCore`, `normalizeRules`, `normalizeVotes`.

## Where the rules come from

There is no public prose specification of the governance arithmetic. The contract source (`genlayerlabs/genlayer-consensus`) is not public, and the GenLayer docs at `genlayer-docs@264e880` do not describe quorum, the For floor or council thresholds. The written sources are therefore:

1. **README** of the POC at the pinned commit (Phase 1 to 3 sections).
2. **ABI** of the deployed Clarke contracts: `genlayer-networks@f1f0c92`, folder `clarke/abi/governance/`, release `genlayer-consensus@02d00d1`. The ABIs carry no NatSpec, so what they state is names, types, struct fields, enums and error names.
3. Universal arithmetic facts that the ABI types imply: `uint256` values exceed `Number.MAX_SAFE_INTEGER`; "Bps" means parts per 10,000.

Every rule in the reference model cites one of these. Where the sources leave a choice open, the model does not pick one. It enumerates every admissible reading, and the test reports which reading the POC implements.

## Rules (frozen)

| id | rule | source |
|---|---|---|
| R1 | A proposal's quorum and For floor are fractions of the **snapshot GES**, given in basis points (`quorumBps`, `forFloorBps`, both `uint16`). | ABI `proposalRules` struct; README "snapshot GES, quorum, For floor" |
| R2 | Approval is an **exact rational** comparison of the tally against `thresholdNum / thresholdDen` (`uint16` each). | README "exact rational approval"; ABI `proposalRules` |
| R3 | Tallies and GES are `uint256`. The arithmetic must be exact over the whole `uint256` range. | ABI `proposalVotes`, `proposalSnapshot`, `quorum` return `uint256`; R2 "exact" |
| R4 | The README presents quorum, For floor and approval as three **independent** checks. A proposal passes the vote only if all three hold. | README Phase 1 bullet 4 |
| R5 | Council thresholds are four numbers: `standard`, `emergency`, `freeze.soft`, `freeze.hard`. EmergencyApprove uses `emergency`; Freeze uses `freeze.soft` or `freeze.hard` according to its kind; DesignateSpam, VoidProposal, RaiseClass and RiskReview use `standard`. | ABI `SecurityCouncil.thresholds()`; README Phase 2; action-type names from README and `types.ts` |
| R6 | An open action created under an older `membershipVersion` is **stale**. One whose version is unknown cannot be shown stale. | README Phase 2 "bound to an older membership version is flagged stale"; ABI `actionMeta().rosterVersion`, `membershipVersion()`, error `StaleRoster` |
| R7 | Elections offer **exactly one crank per phase**: Open endorsement in Nomination, Seal slate in Preparation, Cast ballot in Voting, Settle from Succeeded. No other state offers a crank. | README Phase 2 "Elections" |
| R8 | Election phase boundaries come from the **unfrozen offsets** plus the clock's **frozen total**. A freeze shifts every later boundary by the time frozen. | README Phase 2; ABI `elections()` fields `creationTime`, `fStart`, `registrationEnd`, `nominationEnd`, `voteStartOffset`, `voteEndOffset` |
| R9 | Election quorum is `quorumBps` of the GES; turnout either meets it or does not. | README "turnout against the settle-time quorum"; ABI `elections().quorumBps`, `turnout`; event `ElectionFailed(turnout, quorum, …)` |
| R10 | Nomination costs exactly bond + registration fee + manifesto storage, to the wei. | README Phase 2 and Phase 3 table; ABI `electionEconomics()`, error `WrongPayment` |
| R11 | `descriptionHash` and `payloadHash` are `bytes32` commitments that the UI "verifies locally" against the stored description and ordered operation list. | README Phase 1 bullet 3; ABI `ProposalCore.descriptionHash`, `payloadHash`, `Operation{target, selector, args, value}` |
| R12 | Decoded struct fields keep their exact value: `uint48` fields fit a JS number exactly; `uint64` and `uint256` fields need `bigint`. | ABI types; R3 |

## Choices the sources leave open (reported, never scored as defects)

| id | question | admissible readings |
|---|---|---|
| C1 | Which votes count toward quorum? | For+Against+Abstain; For+Abstain; For+Against |
| C2 | How is the quorum compared? | exact (`votes·10⁴ ≥ GES·bps`); floor (`votes ≥ ⌊GES·bps/10⁴⌋`); strict (`votes·10⁴ > GES·bps`) |
| C3 | How is the For floor compared? | same three as C2, on For votes |
| C4 | Approval denominator | For+Against; For+Against+Abstain |
| C5 | Approval comparison | `For·den ≥ num·D`; `For·den > num·D` |
| C6 | Approval when the denominator is zero (abstain-only or empty tally) | approved; not approved; follows C5 literally |
| C7 | Which threshold Unfreeze uses; what Freeze uses with an unknown kind | standard / soft / hard / undefined |
| C8 | Action types exempt from the stale-roster check | none; any subset |
| C9 | Election boundary instants: half-open `[start, end)` or closed | either, consistently |
| C10 | Election quorum rounding and comparison | as C2 |
| C11 | A free manifesto allowance before storage is billed; the manifesto size cap and whether it is inclusive | any constant; ≤ or < |
| C12 | `payloadHash` encoding | `keccak256(abi.encode(Operation[]))`; `keccak256(abi.encode(tuple(Operation[])))`; hash of concatenated per-operation hashes; `abi.encodePacked` variants |

## Properties

Full list with case counts in `prereg.json`. Groups:

- **V (votes, 9 properties):** the POC's three checks each match exactly one admissible reading across every case (V1 to V3); monotonicity in For, Against and GES (V4 to V6); no exception at `uint256` bounds, zero GES or abstain-only tallies (V7); the pass/fail verdict agrees with the three checks (V8); scale invariance, i.e. multiplying every tally and the GES by the same factor up to `uint256` never changes a check under the exact readings (V9).
- **P (display, 2):** `formatPercent(n, d, k)` is within one unit of the last shown digit of the exact value `100·n/d`, for all `n ≤ d < 2²⁵⁶` (P1); it never shows 100% for `n < d`, or 0% for `n > 0`, at the precision shown, unless rounding legitimately gives that (P2, reported as an observation).
- **C (council, 5):** `actionThreshold` follows R5 for the six determined cases (C1); it always returns one of the four configured numbers (C2); `encodeActionData` → `freezeKindOf` and → `actionProposalId` round-trip for every action type and every proposal id up to `2²⁵⁶−1` (C3, C4); `isStaleRoster` follows R6 (C5).
- **E (elections, 8):** at most one crank for every input (E1); R7's four phase-to-crank pairs (E2); no crank in Scheduled, Failed or Settled (E3); `electionQuorumMet(t) == (t ≥ electionQuorumRequired)` for every input, the UI's two quorum displays agreeing (E4); quorum follows one C10 reading (E5); boundary shift invariance under freezes (E6); phase monotone in elapsed time (E7); `electionVerdict` agrees with E4 (E8).
- **N (nomination, 2):** `bond + fees == total` and every term is exact in `uint256` (N1); the storage term matches one C11 reading (N2).
- **H (commitments, 3):** `descriptionHash(s) == keccak256(utf8(s))` for arbitrary strings including astral and lone-surrogate code units (H1); `payloadHash` matches exactly one C12 reading (H2); both re-derived by an independent Keccak-256 and ABI encoder written with the Python standard library only (H3).
- **D (decoding, 1):** `normalizeCore`, `normalizeRules`, `normalizeVotes` are lossless at every ABI bound (D1).

Every property runs **10⁶ generated cases** under fast-check 4.11 with a fixed seed, inside the repository's own vitest set-up, unless the input space is smaller, in which case it is enumerated exhaustively (stated per property in `prereg.json`).

## Expected outcomes (stated before the first run)

- All V, C, E, N, H and D properties hold (conformance). The ABI pre-check on 5 Dec found no signature drift, so any defect would have to be in logic or rounding.
- P1 is the one place a defect seems plausible: if `formatPercent` divides after a `Number()` conversion of a `uint256`, precision is lost above 2⁵³. We predict P1 holds only if the ratio is formed in `bigint` first. We do not know which.
- For the open choices we predict C1 = For+Against+Abstain, C2 = C3 = exact `≥`, C4 = For+Against, C5 = `≥`, C12 = `abi.encode(Operation[])`. A different answer is reported as a fact about the POC, not a defect.

## Classification

- **Finding:** a property in V, P1, C1 to C5, E1 to E8, N1, H1, H3 or D1 fails, the failure reproduces as a failing vitest case in the unmodified repository, and the rule it breaks is in the table above (stated in README or ABI, or R3/R12 arithmetic).
- **Question:** a mismatch that depends on an open choice (C1 to C12), or on a rule the sources only imply. Reported neutrally, with the minimal input.
- **Conformance:** a property with zero counterexamples in its full case count, reported as "conformance shown for N cases".

## Process rules

- Every counterexample is shrunk by fast-check and stored with its seed and path.
- Each finding gets a stand-alone failing test (`tests/findings.test.ts`) that runs against the unmodified repository.
- `verify.py` re-derives the headline results with the Python standard library only and shares no code with the TypeScript model.
- This file, `prereg.json` and `model/` are not edited after this commit. Adapters that map the POC's return shapes onto the model are written afterwards, in `tests/`, and change no model rule.
