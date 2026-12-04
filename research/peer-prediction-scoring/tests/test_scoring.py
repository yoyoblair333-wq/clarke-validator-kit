"""Scoring code: exact vs float CA, CA theory checks, DMI, on the study's own matrix and on tiny hand cases."""
import csv
import random
from fractions import Fraction
from pathlib import Path

import pytest

from pps.ca import ca_exact, ca_float, ppm
from pps.dmi import dmi_scores
from pps.analyze import majority_scores, probe_rows, bottom3, PROBES

ROOT = Path(__file__).resolve().parents[1]


def real_rows():
    return [(r["item"], r["vid"], int(r["report"]), "real") for r in csv.DictReader(open(ROOT / "data" / "reports.csv"))]


def test_exact_and_float_agree_on_the_study_matrix():
    rows = real_rows()
    ex, pe, ie, _ = ca_exact(rows)
    fl, pf, if_, _ = ca_float(rows)
    assert pe == pf and ie == if_
    assert max(abs(float(ex[a]) - fl[a]) for a in ex) < 1e-12


def test_delta_sign_matrix_is_identity_on_this_data():
    _, _, _, info = ca_exact(real_rows())
    assert info["S"] == {"00": 1, "01": 0, "10": 0, "11": 1}


def test_constant_reporter_on_every_item_scores_exactly_zero():
    rows = real_rows()
    items = sorted({t for t, *_ in rows})
    for const in (0, 1):
        sc, *_ = ca_exact(rows + [(t, "C", const, "probe") for t in items])
        assert sc["C"] == 0


def test_copy_of_a_peer_beats_its_own_noise():
    # a seat that copies an informative agent scores above a seat that reports noise, on a toy world
    rng = random.Random(1)
    rows = []
    for t in range(200):
        truth = int(rng.random() < 0.7)
        for a in range(4):
            rows.append((t, f"h{a}", truth if rng.random() < 0.85 else 1 - truth, "real"))
        rows.append((t, "noise", int(rng.random() < 0.5), "probe"))
    sc, *_ = ca_float(rows)
    assert min(sc[f"h{a}"] for a in range(4)) > sc["noise"]


def test_probes_never_change_real_scores():
    rows = real_rows()
    items = sorted({t for t, *_ in rows})
    a, *_ = ca_exact(rows)
    b, *_ = ca_exact(rows + probe_rows(items, {t: 1 for t in items}, 7))
    assert all(a[k] == b[k] for k in a)


def test_ppm_floors_towards_minus_infinity():
    assert ppm(Fraction(-1, 3)) == -333334 and ppm(Fraction(1, 3)) == 333333


def test_dmi_rewards_agreement_and_ignores_constants():
    rows = []
    for t in range(16):
        x = (t // 2) % 2                     # both halves of the alternating split see both signals
        rows += [(f"i{t:02d}", "a", x, "real"), (f"i{t:02d}", "b", x, "real"), (f"i{t:02d}", "c", 1, "real"),
                 (f"i{t:02d}", "d", 1 - x, "real")]
    sc, n = dmi_scores(rows)
    assert sc["c"] == 0                        # a constant reporter's count matrix is singular
    assert sc["a"] > 0 and sc["b"] > 0
    ex, _ = dmi_scores(rows, exact=True)
    assert all(abs(float(ex[k]) - sc[k]) < 1e-12 for k in sc)


def test_dmi_needs_four_shared_items():
    rows = [(f"i{t}", a, t % 2, "real") for t in range(3) for a in ("a", "b")]
    assert dmi_scores(rows)[0] == {}


def test_majority_counts_the_leader_as_endorse():
    rows = [("t", "a", 0, "real"), ("t", "b", 1, "real")]       # 1 + leader = 2 endorse vs 1 reject
    assert majority_scores(rows) == {"a": 0.0, "b": 1.0}


def test_bottom3_is_strict():
    sc = {"S_always_agree": 0.0, "S_constant_yes": -1.0, "S_random": -2.0, "V1": 0.0, "V2": 1.0}
    assert not bottom3(sc, ["V1", "V2"])
    sc["V1"] = 0.1
    assert bottom3(sc, ["V1", "V2"])
