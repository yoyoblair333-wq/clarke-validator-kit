import numpy as np
import pytest

from pom import model as M
from pom.attest import attestation_rates, network_false_flags
from pom import tokens as T


def synthetic(n_per=12, seed=0):
    rng = np.random.default_rng(seed)
    X, y, g, u = [], [], [], []
    for ci, c in enumerate(["a", "b", "c"]):
        for i in range(n_per):
            X.append(rng.normal(ci * 3.0, 1.0, 4)); y.append(c); g.append(f"{c}{i // 2}"); u.append(f"v{c}")
    return np.array(X), np.array(y), np.array(g), np.array(u)


def test_grouped_folds_keep_groups_together():
    g = ["t1", "t1", "t2", "t3", "t3", "t4"]
    f = M.grouped_folds(g, k=3)
    assert f[0] == f[1] and f[3] == f[4]


def test_cross_val_is_held_out_and_separable_data_is_learned():
    X, y, g, u = synthetic()
    folds = M.grouped_folds(list(g), k=4)
    P = M.cross_val_proba(X, y, folds, ["a", "b", "c"])
    assert np.allclose(P.sum(1), 1)
    assert (np.array(["a", "b", "c"])[P.argmax(1)] == y).mean() > 0.9


def test_wilson_and_bootstrap_bracket_the_estimate():
    lo, hi = M.wilson(45, 50)
    assert lo < 0.9 < hi
    lo, hi = M.cluster_bootstrap_acc([1, 1, 0, 1, 1, 1], ["a", "a", "b", "c", "d", "d"], B=300)
    assert lo <= 5 / 6 <= hi


def test_pooled_posterior_is_naive_bayes():
    L = np.log(np.array([[0.6, 0.4], [0.6, 0.4]]))
    p = M.pooled_posterior(L)
    assert p[0] == pytest.approx(0.36 / (0.36 + 0.16))


def test_accuracy_rises_with_k_on_noisy_data():
    rng = np.random.default_rng(3)
    y = np.array(["a"] * 30 + ["b"] * 30)
    P = np.where((y == "a")[:, None], [0.6, 0.4], [0.4, 0.6]) + rng.normal(0, 0.15, (60, 2))
    P = np.clip(P, 0.01, 1); P = P / P.sum(1, keepdims=True)
    units = np.array(["u1"] * 30 + ["u2"] * 30)
    r = M.accuracy_vs_k(P, y, units, ["a", "b"], [1, 9], draws=200)
    assert r[9][0] > r[1][0]


def test_attestation_honest_vs_substituted():
    y = np.array(["a"] * 10 + ["b"] * 10)
    P = np.where((y == "a")[:, None], [0.9, 0.1], [0.1, 0.9])
    units = np.array(["u1"] * 10 + ["u2"] * 10)
    r = attestation_rates(P, y, units, ["a", "b"], k=3, tau=0.05, draws=50)
    assert r["fpr"] == 0 and r["detect"] == 1 and r["pairs"] == 2


def test_network_false_flags():
    assert network_false_flags(0.01, 100, 52) == pytest.approx(52)


def test_token_offsets_recover_tokenizers():
    rng = np.random.default_rng(1)
    true = {"x": -0.3, "y": 0.0, "z": 0.3}
    rows = []
    for gi in range(40):
        g = rng.uniform(4, 7)
        for f, m in true.items():
            rows.append((gi, f, g + m + rng.normal(0, 0.02)))
    m, sd, _ = T.fit_offsets(rows)
    assert m["z"] - m["x"] == pytest.approx(0.6, abs=0.03)
    grp = [("x", 5 - 0.3), ("y", 5.0), ("z", 5.3)]
    assert T.attribute(grp, 2, m, sd)[0] == "z"
