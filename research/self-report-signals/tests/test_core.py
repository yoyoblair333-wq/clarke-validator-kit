"""Integer scoring: exact against a float reference; the SP rule cannot move a unanimous round."""
import itertools
import random

from srs import core


def test_brier_and_ece_match_float_reference():
    rng = random.Random(1)
    rows = [(rng.randint(0, 1), rng.randint(0, 1), rng.choice(core.CONF_SET)) for _ in range(200)]
    t = core.table(rows)
    py = [(c / 100 if l else 1 - c / 100) for g, l, c in rows]
    b = sum((p - g) ** 2 for p, (g, l, c) in zip(py, rows)) / len(rows)
    assert t["brier_ppm"] == int(b * 1e6 + 1e-6)
    ece = sum(abs(cb - nb * bb / 100) for bb, nb, cb in t["bins"]) / len(rows)
    assert t["ece_ppm"] == int(ece * 1e6 + 1e-6)
    assert sum(nb for _, nb, _ in t["bins"]) == len(rows)


def test_sp_never_flips_unanimous():
    for n in range(1, 7):
        for shares in itertools.product(range(0, 101, 10), repeat=min(n, 3)):
            s = sum(shares) + (n - len(shares)) * 50
            assert core.sp_label(n, s, 1) == 1      # all yes
            assert core.sp_label(0, s, 0) == 0      # all no


def test_sp_flips_minority_when_underpredicted():
    # 2 of 5 say yes, but on average they predicted only 20% yes -> yes is surprisingly popular
    assert core.sp_label(2, 100, 0) == 1
    assert core.sp_label(2, 300, 0) == 0
    assert core.sp_label(2, 200, 0) == 0 and core.sp_label(2, 200, 1) == 1   # tie keeps the leader


def test_parse_rejects_bad_lines():
    import pytest
    for bad in ["SRS v1\n", "SRS-SCORE v1\nX a 1 1 90 50\n", "SRS-SCORE v1\nL a 2 1 90 50\n",
                "SRS-SCORE v1\nL a 1 1 90 55\n"]:
        with pytest.raises(ValueError):
            core.parse_score_text(bad)
