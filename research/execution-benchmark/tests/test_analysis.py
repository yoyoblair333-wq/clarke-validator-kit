"""Plan, receipt parsing and statistics: offline tests (no network)."""
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze as A  # noqa: E402
import plan  # noqa: E402
import receipts as R  # noqa: E402


# ------------------------------------------------------------------ plan

class TestPlan:
    def test_budget_under_150(self):
        assert plan.total_tx() <= 150

    def test_every_cell_gets_n_jobs_and_unique_ids(self):
        js = plan.jobs()
        ids = [j["job"] for j in js]
        assert len(ids) == len(set(ids))
        for cid, c in plan.CELLS.items():
            assert sum(1 for j in js if j["cell"] == cid) == c["n"]

    def test_rep0_is_a_pilot_of_every_cell(self):
        js = plan.jobs()
        first = js[:len(plan.CELLS)]
        assert {j["cell"] for j in first} == set(plan.CELLS)

    def test_shuffle_is_reproducible(self):
        assert plan.jobs() == plan.jobs()
        assert plan.jobs(seed=1) != plan.jobs()

    @pytest.mark.parametrize("n", [1, 19, 1024, 65536])
    def test_expand_arg(self, n):
        s = plan.expand_arg(f"@{n}")
        assert len(s) == n and s.startswith("benchmark-calldata"[:n])
        assert plan.expand_arg(7) == 7 and plan.expand_arg("web") == "web"

    def test_every_cell_has_a_label_and_order(self):
        for cid in plan.CELLS:
            assert cid in A.ORDER and cid in A.LABEL


# ------------------------------------------------------------------ receipts

def fake_tx(rounds=1, votes=("agree", "idle", "agree", "agree"), eq_len=8, msg=0, kids=()):
    mon = {"PENDING": 100.0, "PROPOSING": 100.1, "COMMITTING": 101.0, "REVEALING": 102.5, "ACCEPTED": 103.0,
           "PROPOSING.LEADER.RUN_START": 100.2, "PROPOSING.LEADER.RUN_END": 100.7,
           "COMMITTING.VALIDATOR_0.RUN_START": 101.1, "COMMITTING.VALIDATOR_0.RUN_END": 101.9,
           "COMMITTING.VALIDATOR_1.RUN_START": 101.2, "COMMITTING.VALIDATOR_1.RUN_END": 102.4}
    rb = 1024 + eq_len
    gas = A.predicted_gas(rb)
    fee = gas * 250_000_000
    raw = {
        "hash": "0xabc", "status": "FINALIZED", "result_name": "MAJORITY_AGREE",
        "txExecutionResultName": "FINISHED_WITH_RETURN", "triggered_transactions": list(kids),
        "tx_data": "x" * 50, "data": {"calldata": "y" * 30, "fee_accounting": {
            "primary_fee_spent": str(fee * rounds + 1058), "message_fee_consumed": str(msg),
            "paid_fee_value": str(10 ** 17), "total_refunded": str(10 ** 17 - fee * rounds - 1058 - msg),
            "execution_fee_consumed": str(fee * rounds), "time_unit_overlay_spent": "158",
            "settlement_rounds": [{"rule": "normal", "timeUnitAmount": 900}],
            "historical_execution_attempts": [{"receiptFee": fee}] * rounds,
            "execution_fee_report": {"chargeableExecution": {"receipt": fee * rounds, "storage": 0},
                                     "proposalReceipt": {"fee": fee, "estimatedGas": gas, "receiptBytes": rb,
                                                         "eqBlocksOutputsLength": eq_len},
                                     "genvmBuckets": {"nondeterministicOutputBytes": 0}}}},
        "consensus_history": {"current_monitoring": {"FINALIZED": 140.0}, "consensus_results": [
            {"consensus_round": "Accepted" if i == rounds - 1 else "Leader Rotation", "monitoring": mon,
             "leader_result": [{"mode": "leader", "vote": None, "processing_time": 500, "execution_stats": {"call_counts": {"STORAGE_READ": 6}},
                                "eq_outputs": {"0": "AAA"}, "calldata": "z" * 99, "contract_state": {"a": "b"},
                                "node_config": {"primary_model": {"model": "m1"}}},
                               {"mode": "validator", "vote": "agree", "processing_time": 400}],
             "validator_results": [{"vote": v, "processing_time": 1} for v in votes]} for i in range(rounds)]},
        "sim_config": {"signed_rollup_transaction": "q" * 1000},
    }
    return raw


class TestReceipts:
    def test_trim_drops_bulk_but_keeps_what_analysis_reads(self):
        t = R.trim(fake_tx())
        s = json.dumps(t)
        assert "sim_config" not in t and "zzzz" not in s and "qqqq" not in s
        assert t["calldata_chars"] == 30 and t["tx_data_chars"] == 50
        assert t["rounds"][0]["leader"][0]["eq_outputs_n"] == 1
        assert t["fee_accounting"]["primary_fee_spent"]

    def test_metrics_seats_times_fees(self):
        m = R.metrics({"job": "base|0", "cell": "base", "lane": "main0"}, R.trim(fake_tx()))
        assert m["seats"] == 5 and m["idle_seats"] == 1 and m["validator_seats"] == 4
        assert m["agree"] == 3 and m["rounds"] == 1 and m["accepted_first_round"]
        assert m["t_decided_s"] == pytest.approx(3.0) and m["t_finalized_s"] == pytest.approx(40.0)
        assert m["t_leader_run_s"] == pytest.approx(0.5)
        assert m["t_validator_run_median_s"] == pytest.approx(1.0)
        assert m["charged"] == 78_628_000_000_000 + 1058 and m["charged_check"]
        assert m["estimated_gas"] == 314_512 and m["receipt_bytes"] == 1032

    def test_metrics_multi_round_counts_every_round(self):
        m = R.metrics({"job": "x", "cell": "x"}, R.trim(fake_tx(rounds=3)))
        assert m["rounds"] == 3 and m["seats"] == 15 and m["idle_seats"] == 3
        assert not m["accepted_first_round"]
        assert len(m["attempt_fees"]) == 3

    def test_message_fee_is_part_of_the_charge(self):
        m = R.metrics({"job": "x", "cell": "x"}, R.trim(fake_tx(msg=12345)))
        assert m["message_fee"] == 12345 and m["charged"] == m["primary_fee"] + 12345 and m["charged_check"]

    def test_decision_falls_back_to_undetermined(self):
        assert R._decided_at({"UNDETERMINED": 5.0}) == 5.0
        assert R._decided_at({}) is None


# ------------------------------------------------------------------ statistics and fee model

class TestStats:
    def test_wilson_known_values(self):
        lo, hi = A.wilson(10, 10)
        assert hi == 1.0 and lo == pytest.approx(0.7225, abs=1e-3)
        lo, hi = A.wilson(0, 5)
        assert lo == 0.0 and hi == pytest.approx(0.4345, abs=1e-3)
        assert A.wilson(0, 0) == (None, None)

    def test_quantile(self):
        assert A.median([3, 1, 2]) == 2
        assert A.quantile([1, 2, 3, 4], 0.5) == 2.5
        assert A.quantile([None, 1], 0.5) == 1
        assert A.median([]) is None

    def test_ols_slope_exact_line(self):
        assert A.ols_slope([0, 1, 2, 3], [1, 3, 5, 7]) == pytest.approx(2.0)
        assert A.ols_slope([1, 1], [2, 3]) is None

    def test_slope_ci_recovers_known_slope(self):
        rnd = random.Random(3)
        groups = {k: [{"y": 2 + 1.5 * k + rnd.gauss(0, 0.2)} for _ in range(12)] for k in range(4)}
        s, (lo, hi) = A.slope_ci(groups, "y")
        assert s == pytest.approx(1.5, abs=0.15) and lo < 1.5 < hi

    def test_bootstrap_is_seeded(self):
        xs = [1.0, 2.0, 3.0, 4.0, 10.0]
        assert A.boot(A.median, [xs]) == A.boot(A.median, [xs])

    def test_diff_median(self):
        d, (lo, hi) = A.diff_median_ci([5, 6, 7], [1, 2, 3])
        assert d == 4 and lo <= 4 <= hi

    @pytest.mark.parametrize("eq,gas", [(8, 314_512), (18, 314_672), (38, 314_992), (4121, 380_320)])
    def test_fee_formula_matches_observed_receipts(self, eq, gas):
        # receipts seen on studionet: noop, 1 web block, 3 web blocks, 1 block with 4 KB output
        assert A.predicted_gas(1024 + eq) == gas

    def test_fee_model_check_flags_a_mismatch(self):
        good = R.metrics({"job": "a", "cell": "a"}, R.trim(fake_tx(eq_len=18)))
        bad = dict(good, estimated_gas=good["estimated_gas"] + 1, tx="0xbad")
        out = A.fee_model_check([good, bad])
        assert out["gas_formula_exact"] == 1 and out["misses"] == ["0xbad"]


class TestFisher:
    def test_known_values(self):
        assert A.fisher(18, 24, 24, 24) == pytest.approx(0.0221, abs=1e-3)   # as in ../equivalence-benchmark
        assert A.fisher(5, 10, 5, 10) == pytest.approx(1.0)
