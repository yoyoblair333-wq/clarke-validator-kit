"""Analysis helpers, the receipt return-value decoder, the plan, and that data/summary.json is
exactly what scripts/analyze.py computes from data/metrics.jsonl."""
import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze  # noqa: E402
import plan  # noqa: E402
import receipts  # noqa: E402


def test_decode_return():
    e = lambda b: base64.b64encode(b).decode()  # noqa: E731
    assert receipts.decode_return(e(b"\x00\x10")) is True
    assert receipts.decode_return(e(b"\x00\x08")) is False
    assert receipts.decode_return(e(b"\x00" + bytes([(5 << 3) | 1]))) == 5
    assert receipts.decode_return(e(b"\x01\x10")) is None
    assert receipts.decode_return(None) is None


def test_wilson_and_bootstrap():
    assert analyze.wilson(10, 10)[1] == 1.0
    lo, hi = analyze.wilson(5, 10)
    assert lo < 0.5 < hi
    ci = analyze.boot_diff([2.0, 2.1, 2.2], [1.0, 1.1, 1.2])
    assert 0.79 <= ci[0] <= 1.0 <= ci[1] <= 1.21
    assert analyze.boot_diff([1, 2, 3], [1, 2, 3]) == analyze.boot_diff([1, 2, 3], [1, 2, 3])   # fixed seed


def test_plan_within_budget():
    jobs = plan.jobs()
    assert len(jobs) + 1 <= plan.BUDGET
    assert len({j["job"] for j in jobs}) == len(jobs)
    first = jobs[:len(plan.cells())]
    assert {j["cell"] for j in first} == set(plan.cells())       # rep 0 covers every cell first


def test_summary_matches_metrics():
    m = ROOT / "data" / "metrics.jsonl"
    rows = [json.loads(x) for x in open(m)]
    S = analyze.compute(rows, analyze.load_txs(), analyze.load_runs())
    shipped = json.load(open(ROOT / "data" / "summary.json"))
    assert json.loads(json.dumps(S, sort_keys=True)) == shipped


def test_raw_data_hashes():
    import hashlib
    raw = ROOT / "data" / "raw"
    for line in open(raw / "SHA256SUMS"):
        sha, name = line.split()
        assert hashlib.sha256((raw / name).read_bytes()).hexdigest() == sha, name


def test_controls_hold():
    """Null/control expectations, pre-stated in the README: tampered signatures are rejected,
    the receipt fee does not move with the verifier, and every transaction agreed in round 1."""
    S = json.load(open(ROOT / "data" / "summary.json"))
    assert S["success"]["tampered_rejected"] == S["success"]["tampered_n"] == 11
    assert S["success"]["valid_accepted"] == S["success"]["valid_n"] == 66
    assert len(S["receipt_fee_values"]) == 1 and S["fee_formula_predicted"] == S["fee_rows"] == 89
    assert S["all_accepted_round1"] == S["transactions"] == 90


def test_fixed_effects_recovers_known_slopes():
    """The estimator on synthetic data with node offsets and bimodal jitter."""
    import random
    rnd = random.Random(1)
    obs = []
    for i in range(300):
        node = ("n%d" % (i % 7), "V")
        reps = rnd.choice([0, 1, 8])
        jitter = rnd.choice([0, 150])
        y = 200 + 30 * (i % 7) + 25.0 * reps + jitter + rnd.gauss(0, 5)
        obs.append(("tx%d" % i, "c%d" % reps, node, {"v:x": float(reps)} if reps else {}, y))
    beta = analyze.fe_fit(obs)["v:x"]
    assert 20 < beta < 30
