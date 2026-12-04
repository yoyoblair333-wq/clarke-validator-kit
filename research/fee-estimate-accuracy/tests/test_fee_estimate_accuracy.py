"""Regression tests for the fee-estimate-accuracy study.

    pytest -q tests/                      # data tests (no network)
    SIM=/path/to/genlayer-fee-distribution-simulator pytest -q tests/   # + simulator tests
"""
import csv
import gzip
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
SIM = os.environ.get("SIM", "/tmp/labsim")
HAVE_SIM = os.path.isdir(os.path.join(SIM, "src", "fee_simulator"))


def txs():
    with gzip.open(os.path.join(ROOT, "data", "transactions.jsonl.gz"), "rt") as f:
        return [json.loads(l)["tx"] for l in f]


def runs():
    return [json.loads(l) for l in open(os.path.join(ROOT, "data", "runs.jsonl"))]


def rows():
    return list(csv.DictReader(open(os.path.join(ROOT, "results", "per_tx.csv"))))


def test_every_recorded_send_is_accounted_for():
    have = {t["hash"].lower() for t in txs()}
    for r in runs():
        if r.get("tx"):
            assert r["tx"].lower() in have, r["tx"]
        else:  # a send that never produced a GenLayer transaction must say why
            assert r.get("send_error") or r.get("fatal") or r.get("error"), r


def test_charged_equals_locked_minus_refunded():
    for t in txs():
        fa = t["data"]["fee_accounting"]
        charged = int(fa["primary_fee_spent"]) + int(fa.get("message_fee_consumed") or 0)
        assert int(fa["paid_fee_value"]) - int(fa["total_refunded"]) == charged, t["hash"]
        assert fa["status"] == "settled"


def test_receipt_fee_is_gas_times_price_and_linear_in_receipt_bytes():
    # fee = receiptGasPrice * (314,512 + 16 * (receiptBytes - 1,032)) on every transaction
    for t in txs():
        pr = t["data"]["fee_accounting"]["execution_fee_report"]["proposalReceipt"]
        price = int(t["data"]["fee_accounting"]["locked_prices"]["receiptGasPrice"])
        assert pr["fee"] == pr["estimatedGas"] * price
        assert pr["estimatedGas"] == 314512 + 16 * (pr["receiptBytes"] - 1032), t["hash"]


def test_every_attempt_fee_is_a_whole_receipt_size():
    n = 0
    for t in txs():
        for a in t["data"]["fee_accounting"]["historical_execution_attempts"]:
            gas, rem = divmod(int(a["receiptFee"]), int(a["receiptGasPrice"]))
            assert rem == 0 and gas >= 314512 and (gas - 314512) % 16 == 0, t["hash"]
            n += 1
    assert n == 91


def test_storage_is_not_charged_on_studionet():
    for t in txs():
        assert t["data"]["fee_accounting"]["execution_fee_report"]["chargeableExecution"]["storage"] == 0


def test_simulation_point_estimate_matches_every_costliest_attempt_within_0_01_percent():
    checked = 0
    for r in rows():
        if r["ratio_exec_point_vs_max_attempt"]:
            assert 1.0 <= float(r["ratio_exec_point_vs_max_attempt"]) < 1.0001, r["tx"]
            checked += 1
    assert checked == 61


def test_targeted_estimate_never_under_funded_a_main_run():
    for r in rows():
        if r["tag"] == "main" and r["est_targeted"]:
            assert r["budget_exceeded"] == "False"
            assert float(r["ratio_targeted"]) >= 1.0


def test_studio_default_fee_overruns_on_web_fetch():
    probes = [r for r in rows() if r["tag"] == "lowfee" and r["type"] == "fetch"]
    assert len(probes) == 3
    for r in probes:
        assert r["status"] == "FINALIZED" and r["rounds"] == "Accepted"
        assert int(r["budget_overrun"]) == 72_000_000_000
        assert int(r["exec_uncollected"]) == 72_000_000_000


def test_budget_below_floor_is_rejected_at_submission():
    errs = [r for r in runs() if r.get("tag") == "scale08"]
    assert len(errs) == 2 and all("BudgetTooLow" in r["send_error"] for r in errs)


@pytest.mark.skipif(not HAVE_SIM, reason="set SIM to a genlayer-fee-distribution-simulator checkout")
def test_simulator_rebuild_matches_settled_time_units():
    import sim_predict as S
    n = 0
    for t in txs():
        post, why = S.rebuild(t)
        if post is None:
            continue
        tu = sum(int(r["timeUnitAmount"]) for r in t["data"]["fee_accounting"]["settlement_rounds"])
        assert post["sender_net"] == tu, t["hash"]
        assert post["invariants"] == "pass"
        n += 1
    assert n == 69


@pytest.mark.skipif(not HAVE_SIM, reason="set SIM to a genlayer-fee-distribution-simulator checkout")
def test_per_tx_csv_is_reproducible():
    import analyze
    raw = analyze.load_raw()
    by_tx = {r["tx"]: r for r in rows()}
    n = 0
    for rec in runs():
        h = (rec.get("tx") or "").lower()
        if h not in raw:
            continue
        if rec["type"].startswith("appeal_"):
            rec = {**rec, "type": rec["type"][len("appeal_"):], "source": "appeal_attempt"}
        new = analyze.row_for(rec, raw[h])
        old = by_tx[raw[h]["hash"]]
        for k in ("charged", "locked", "time_units", "max_attempt_fee", "est_targeted", "sim_aposteriori_tu"):
            assert str(new[k]) == old[k] or (new[k] is None and old[k] == ""), (h, k)
        n += 1
    assert n == len(by_tx)
