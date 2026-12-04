"""Atlas invariants, statistics and the analysis protocol, on the committed data files."""
import csv
import gzip
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas import analyze, stats  # noqa: E402

DATA = ROOT / "data"


def rows(name):
    with gzip.open(DATA / name, "rt") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def atlas():
    return rows("atlas_tx.csv.gz"), rows("atlas_rounds.csv.gz"), rows("atlas_seats.csv.gz")


def test_one_row_per_transaction(atlas):
    tx, _, _ = atlas
    hs = [t["hash"] for t in tx]
    assert len(hs) == len(set(hs)) and all(len(h) == 66 for h in hs)


def test_every_seat_and_round_belongs_to_a_transaction(atlas):
    tx, rounds, seats = atlas
    hs = {t["hash"] for t in tx}
    assert {s["hash"] for s in seats} <= hs and {r["hash"] for r in rounds} <= hs


def test_studionet_only(atlas):
    tx, _, seats = atlas
    addrs = {s["address"] for s in seats if s["address"]}
    assert len(addrs) == 20                       # studionet's 20 validators, nothing from a testnet
    assert all(not any(k in t["studies"].lower() for k in ("bradbury", "4221")) for t in tx)


def test_votes_are_normalised(atlas):
    _, _, seats = atlas
    assert {s["vote"] for s in seats} <= {"", "agree", "disagree", "timeout", "idle", "det_violation", "not_voted"}


def test_summary_matches_tables(atlas):
    tx, rounds, seats = atlas
    s = json.load(open(DATA / "summary.json"))
    assert (s["transactions"], s["rounds"], s["seats"]) == (len(tx), len(rounds), len(seats))
    assert s["origin_studies"] == len({t["origin_study"] for t in tx}) >= 30


def test_field_coverage_records_what_is_missing():
    cov = json.load(open(DATA / "field_coverage.json"))
    assert set(cov) == {"overall", "per_study", "unavailable_by_study"}
    assert any(cov["unavailable_by_study"].values())


def test_cmh_against_scipy_on_one_stratum():
    from scipy.stats import chi2_contingency
    r = stats.cmh([(30, 70, 10, 90)])
    chi2, p, _, _ = chi2_contingency([[30, 70], [10, 90]], correction=True)
    # one stratum: CMH uses n-1 in the variance, Pearson n; they differ by n/(n-1)
    assert math.isclose(r["chi2"], chi2 * 199 / 200, rel_tol=1e-9)
    assert math.isclose(r["or_mh"], (30 * 90) / (70 * 10))


def test_bh_and_holm():
    q = stats.bh([0.01, 0.04, 0.03, 0.5])
    assert q == pytest.approx([0.04, 0.0533333, 0.0533333, 0.5], rel=1e-4)
    assert stats.holm([0.01, 0.02]) == pytest.approx([0.02, 0.02])


def test_compress_is_lossless():
    rnd = random.Random(1)
    tabs = {i: [rnd.randint(0, 3) for _ in range(4)] for i in range(200)}
    w = analyze.compress(tabs)
    assert sum(x[4] for x in w) == 200
    assert analyze.cmh_w(w)["or_mh"] == pytest.approx(stats.cmh([tuple(t) for t in tabs.values()])["or_mh"])


def _sim(p_x, seed):
    rnd = random.Random(seed)
    rows_ = []
    for k in range(600):
        for j in range(4):
            lvl = "X" if j == 0 else f"o{j}"
            p = p_x if lvl == "X" else 0.15
            rows_.append({"rid": k, "lvl": lvl, "y": rnd.random() < p,
                          "session": "A" if k < 300 else "B", "study_half": k % 2})
    return analyze.both_splits("t", rows_, ["X", "o1", "o2", "o3"], lambda r: r["lvl"], lambda r: r["rid"],
                               lambda r: r["y"])


def test_protocol_finds_a_planted_effect():
    assert "X" in _sim(0.45, 7)["survives_both_splits"]


def test_protocol_finds_nothing_in_noise():
    for seed in range(5):
        assert _sim(0.15, seed)["survives_both_splits"] == []


def test_discoveries_have_held_out_checks():
    d = json.load(open(DATA / "discoveries.json"))
    for name, fam in d["families"].items():
        for split in ("by_session", "by_study"):
            if split in fam:
                for r in fam[split]["results"]:
                    if r["survives"]:
                        assert r["passes_discovery"] and r["holm_held_out"] < 0.05


def test_slices_reproduce_their_statistics():
    claims = json.load(open(DATA / "claims.json"))
    for c in claims["claims"]:
        if c["test"] != "cmh":
            continue
        lines = (ROOT / c["slice_path"]).read_text().strip().split("\n")[1:]
        w = [tuple(map(int, ln.split(","))) for ln in lines]
        st = analyze.cmh_w(w)
        assert (st["or_mh"] < 1) == (c["params"]["direction"] == "less") or c["params"]["direction"] == "none" or not c["truth"]


def test_claim_sentences_carry_the_slice_numbers():
    claims = {c["id"]: c for c in json.load(open(DATA / "claims.json"))["claims"]}
    s = json.load(open(DATA / "summary.json"))
    assert f"{s['claude_sonnet_timeouts']['exposed'][0]} of {s['claude_sonnet_timeouts']['exposed'][1]}" in claims["C2"]["claim"]
    assert str(s["early_quorum"]["exactly_two_cancelled"]) in claims["C6"]["claim"]
