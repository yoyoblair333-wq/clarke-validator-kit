# Studio's fee settlement against the Labs fee simulator on every path: an offline, in-process differential

**New in this study:** it runs GenLayer Studio's own fee code against the Labs fee simulator on the **simulator's whole path space**, not on a sample forced live:
- Studio's settlement code is `backend/protocol_rpc/fees.py`, `settle_fee_accounting`, at tag `v0.123.6`. The simulator is `genlayer-fee-distribution-simulator` at `101c31e`.
- The path space is all 1,472 paths of 2 to 8 transitions, plus a variant with a different appellant per appeal and the simulator's October replay-origin jury cases.
- Both code bases are imported in the same Python process. There is no network, no database and no node. Transactions sent: **0**.

**Findings:**
- **Paths with no appeal:** the two code bases agree to the base unit on all 5.
- **Single-appeal paths:** they agree on 25 of 29 (H1 not supported).
- **Chained appeals:** they part ways on most chained-appeal paths (H2 supported). After the amendments, every difference on a protocol-valid public path falls into one of five root causes:
  - two are simulator-side issues;
  - three are rule disagreements between the two references, one of which the kit had already reported live as BR3.
- **Private report:** two further Studio-side classes affect where funds go. A related report went privately to the maintainers. Records of the paths they touch are committed here only as sha256 commitments.

Status: **done.** Pre-registered in [`PREREG.md`](PREREG.md) (sha256 in `PREREG.sha256`, pushed in `44790eac` before the first comparison). Amendments A1–A6 are in [`PREREG_AMENDMENTS.md`](PREREG_AMENDMENTS.md). `python3 -I verify.py` recomputes every table and verdict from `data/records`.

## Key numbers

| | |
|---|---|
| Paths (main set) | 1,472 (574 protocol-valid by the simulator's own `is_protocol_valid_path`) |
| Calibration gate (before any comparison) | **PASS**: Studio's 4 simulator-named tests (`test_studio_fees.py:5935, 9538, 9555, 9665`) and 4 adapter vectors, including all 27 fixture quotes |
| Registered rule, all paths | 135 agree / 758 diverge / 579 withheld (private report) / 0 exceptions |
| Amended rule (A2+A3), all paths | 252 agree / 641 diverge / 579 withheld |
| Amended rule, protocol-valid paths | 60 agree / 219 diverge / 295 withheld |
| H1 (every single-appeal path agrees) | **not supported**: 20/29 registered, 25/29 amended |
| H2 (≥1 chained or replay-origin class diverges) | **supported** under both rules |
| P1 (BR1 signature `VA->VA+` diverges on F3) | 12/12 public paths, simulator 3,500 vs Studio 5,500 |
| Negative controls | NC1 determinism 1,472/1,472 identical; NC2 BR1 surfaces unpatched and disappears with `BR1_fix.diff`; NC3 5/5 no-appeal paths agree on every field |
| Conservation (adapter sanity) | Studio identity and simulator identity hold on all 893 public records |
| Deposit quote (F5, secondary) | 893/893 public records agree |
| Funder variant (1,438 chained paths, one appellant per appeal) | 0 outcomes change; 0 per-address differences beyond bonds and payouts |
| Repro tests | 7 in Studio's test style: 2 pass, 5 strict-xfail on v0.123.6 |

## Divergence classes (amended rule, protocol-valid public paths)

| Class | What differs | Paths | Side | Repro |
|---|---|---:|---|---|
| C1 | Second validator appeal after a failed one: the simulator pays 2.5 × the **first** bond (3,500), Studio 2.5 × its own (5,500). The kit's BR1, confirmed live in `deep-appeal-paths`. | 77 | simulator | `test_chained_validator_appeal_pays_2_5x_its_own_bond` |
| C2 | A replay later overturned by an appeal: the simulator skips it, Studio pays it (1,300 for a leader-appeal replay, 750 for a leader-timeout replay). Studio's skip rule leaves rounds recorded under an appeal label alone. This is the kit's BR3 family. | 99 | rule disagreement | `test_replay_overturned_by_validator_jury_is_skipped`, `test_leader_timeout_replay_overturned_by_validator_jury_is_skipped` |
| C5 | A leader-appeal replay that ends with a validators-timeout majority: the simulator pays 50 (it labels the round `LEADER_TIMEOUT_50_PERCENT`), Studio 1,300 (leader + 6 timeout-aligned validators, its ordinary Validators Timeout rule). | 41 | rule disagreement (the simulator's label looks like the odd one) | `test_leader_appeal_replay_ending_in_validators_timeout` |
| C6 | A forfeited leader-appeal or leader-timeout-appeal bond, when a later leader appeal succeeds or a second one fails: the simulator **burns** it (2,300; 1,100); Studio pays it to the replay committee (dust to the sender) or splits it 50/50 between leader and sender. | 97 | rule disagreement | `test_failed_leader_appeal_bond_when_a_later_leader_appeal_succeeds`, `test_failed_leader_timeout_appeal_bond_when_a_later_one_succeeds` |
| C7 | A leader appeal after chained leader-timeout appeals: the simulator labels it `APPEAL_VALIDATOR_SUCCESSFUL` and charges 5,000; Studio quotes 100 + 47 × 200 = 9,500. | 4 | simulator | `test_leader_appeal_after_chained_leader_timeout_appeals_bond` |
| C0 | Registered run only: the adapter labelled a disagree-majority replay a successful appeal. Neither state machine does this (amendment A2). | – | adapter | – |
| withheld | Two Studio-side classes that affect where funds go. **A related report went privately to the maintainers.** | 295 | Studio | private |

Paths can carry more than one class. Full per-class, per-bucket and per-signature tables, for all paths and for protocol-valid paths under both rules, are in [`results/tables.md`](results/tables.md). The raw figures are in [`results/summary.json`](results/summary.json).

The simulator also burns validator stake on 866 public records (F8). Studio's fee module holds no stake, so this is reported but not scored.

## Method

1. **Adapter** ([`scripts/adapter.py`](scripts/adapter.py)). Each simulator path goes through the simulator's own `path_to_transaction_results`. Its rounds then become:
   - Studio's compact `consensus_history`, one entry per completed round, in the shape `decisions.py` writes;
   - a `record_appeal_bond` call per appeal, with the round and status Studio's admission computes;
   - a funded schedule.

   The mapping table, with the Studio line behind each row, is at the top of the file.
2. **Calibration gate** ([`scripts/calibration.py`](scripts/calibration.py)).
   - Studio's own four simulator-named tests, extracted verbatim, pass in-process.
   - Driven the way the differential drives it, the adapter reproduces their vectors: 50 paid / 1,050 refunded; leader-timeout bonds 1,100 and 3,300; all 27 fixture quotes; and a 10^30+1 bond paying bond × 5 // 2.
3. **Runner** ([`scripts/run_differential.py`](scripts/run_differential.py)). Every path is settled on both sides, and one JSON record per path is kept: the simulator's per-round and per-role flows, and Studio's settlement view.
4. **Comparison** ([`scripts/compare.py`](scripts/compare.py), standard library). All comparisons are exact integers:
   - F1: per-round payout;
   - F2: each appeal bond;
   - F3: each appeal payout;
   - F4: sender net;
   - F6: net per appellant address;
   - F7 / F7b: the forfeited-bond remainder;
   - F5: deposit quote (secondary).
5. **Controls.**
   - NC1: the main set re-run in a separate process.
   - NC2: the BR1 path with the unpatched simulator and with `research/deep-appeal-paths/bug_reports/BR1_fix.diff` applied.
   - NC3: the 5 no-appeal paths.
6. **Repro tests.** [`scripts/make_repro.py`](scripts/make_repro.py) writes [`repro/test_studio_fee_differential.py`](repro/test_studio_fee_differential.py). It holds literal histories and calls only `backend.protocol_rpc.fees`, ready to add to `tests/unit/test_studio_fees.py`.

## Amendments in one line each

- **A1:** fixed an adapter `KeyError` on appeals after a leader appeal (status of the replay). The first run's partial counts are not used.
- **A2:** a disagree-majority replay is `Leader Appeal Failed`, as both state machines say.
- **A3:** F7b scores only a burn; F7 compared a burn with a named refund.
- **A4:** protocol-valid paths reported separately.
- **A5:** root-cause rules written after the first run.
- **A6:** records touching the two privately reported classes are committed as hashes.

## Reproduce

```bash
git -C /tmp clone https://github.com/genlayerlabs/genlayer-studio studio && git -C /tmp/studio checkout v0.123.6
git -C /tmp clone https://github.com/genlayerlabs/genlayer-fee-distribution-simulator sim && git -C /tmp/sim checkout 101c31e
python3 -m venv /tmp/venv && /tmp/venv/bin/pip install rlp eth_abi "eth-hash[pycryptodome]" "pydantic>=2"
cd /tmp/sim
export STUDIO=/tmp/studio SIM=/tmp/sim S=<this folder>
/tmp/venv/bin/python $S/scripts/calibration.py                       # gate: PASS
for m in registered A2; do for v in main funders replay br1; do
  MAPPING=$m /tmp/venv/bin/python $S/scripts/run_differential.py $v /tmp/runs/${v}_$m.jsonl.gz; done; done
```

The runs take about 20 seconds each. Publishing into `data/records` needs the private withhold list (amendment A6). Without it, every record is public.

## Verify

```bash
python3 -I research/studio-fee-differential/verify.py
```

The script uses the standard library only and needs no checkout. It checks:
- the pre-registration hash and the frozen path set;
- the manifest;
- `results/` against a fresh recomputation from `data/records`;
- the README's key numbers;
- the withheld-record commitments;
- the repro cases against their records;
- wording and key hygiene.

## Limits

- **Studio is a development environment, not the consensus contracts.** A divergence shows that two Labs references disagree, not which one Clarke follows. The classes marked "rule disagreement" are questions for Labs: which reference is normative?
- **The adapter is the study.** The calibration gate is the defence, and it passed before and after A1. One label choice (A2) changed results, and both runs are reported.
- **Below admission.** The adapter calls the fee module directly, under Studio's admission checks. That is why protocol-invalid paths (an appeal after a terminal round) settle at all; they are reported separately. Pool-dependent admission inputs are left at their schedule defaults, because the simulator's pool is unbounded.
- **Per address.** Studio reports round totals, so per-address comparison covers the sender and the appellants, and validators are compared per round.
- **The October attribution ledger** (`attribution_vectors.py`) uses a separate schema that `process_transaction` does not drive. The funder variant tests attribution through the round engine instead.
