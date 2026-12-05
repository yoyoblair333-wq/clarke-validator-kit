"""The seven unit-test families listed in Part 4 §S2 (p.21)."""
import os
import sys
import unittest
from fractions import Fraction

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from companion import part2_planner as PL  # noqa: E402
from companion import part4_games as G  # noqa: E402

SEED = 20261205


class T1BellmanGapIdentity(unittest.TestCase):
    """Reg(π) = J(π) − J(π*) = E_π[Σ Bellman gaps] (Part 4 §2.1, Lemma A.2), on the Part 2 planner."""

    def check(self, L, policy):
        pl = PL.Planner(L, 1.0)
        regret = pl.evaluate(policy)[2] - pl.optimal_objective()
        self.assertAlmostEqual(regret, pl.regret_by_gaps(policy), places=9)
        self.assertGreaterEqual(regret, -1e-12)

    def test_benchmarks(self):
        for L in (10.0, 100.0, 450.0):
            for pol in (PL.stop_after_five, PL.buy_all):
                self.check(L, pol)

    def test_optimal_has_zero_regret(self):
        pl = PL.Planner(100.0, 1.0)
        self.assertAlmostEqual(pl.regret_by_gaps(pl.bellman_continues), 0.0, places=12)
        self.assertAlmostEqual(pl.evaluate(pl.bellman_continues)[2], pl.optimal_objective(), places=10)

    def test_random_policies(self):
        rng = np.random.default_rng(SEED)
        for _ in range(5):
            table = {}
            def pol(r, A, d, table=table):
                key = (r, A, d)
                if key not in table:
                    table[key] = bool(rng.random() < 0.5)
                return table[key]
            self.check(100.0, pol)


class T2CalibratedRewardSigns(unittest.TestCase):
    """Theorem C.2: with R from (3), U(q) = (B + R)(q − q*) and sign U = sign(q − q*)."""

    def test_signs(self):
        rng = np.random.default_rng(SEED)
        for _ in range(500):
            qs, B, m = rng.uniform(0.05, 0.95), rng.uniform(0.1, 100), rng.uniform(0, 10)
            R = G.calibrated_reward(qs, B, m)
            for q in rng.uniform(0, 1, 20):
                U = G.trigger_payoff(q, B, R, m)
                self.assertAlmostEqual(U, (B + R) * (q - qs), delta=1e-9 * (B + R))
                if abs(q - qs) > 1e-9:
                    self.assertEqual(np.sign(U), np.sign(q - qs))
            self.assertAlmostEqual(G.trigger_payoff(qs, B, R, m), 0.0, delta=1e-9 * (B + R))


class T3TwoThirdsThreshold(unittest.TestCase):
    """Corollary C.3 and §4.1: gross 1.5B gives 2/3; with cost m, 2/3 + 2m/(3B); D.5 reduces to 2/3."""

    def test_exact(self):
        self.assertEqual(G.private_threshold(Fraction(3, 2)), Fraction(2, 3))
        for B in (1, 7, 769):
            for m in (0, 1, Fraction(1, 3)):
                self.assertEqual(G.private_threshold(Fraction(3, 2), m, B), Fraction(2, 3) + Fraction(2) * m / (3 * B))
        self.assertAlmostEqual(G.capital_threshold(769.0), 2 / 3, places=15)

    def test_payoff_form(self):
        for q in np.linspace(0, 1, 11):
            self.assertAlmostEqual(G.trigger_payoff(q, 1.0, 0.5), 1.5 * q - 1)


class T4PreemptionRegimes(unittest.TestCase):
    """Theorem D.2: regimes, the interior root, and the two coexisting failures."""

    def test_regimes(self):
        N, v, s = 10, 1.0, 0.3
        self.assertEqual(G.entry_equilibrium(N, v, s, 1.3), 0.0)
        self.assertEqual(G.entry_equilibrium(N, v, s, 0.03), 1.0)
        self.assertEqual(G.entry_outcomes(N, v, s, 0.01)["redundant"], N - 1)
        for g in np.linspace(0.031, 1.299, 60):
            o = G.entry_outcomes(N, v, s, g)
            self.assertTrue(0 < o["p"] < 1)
            self.assertGreater(o["no_appeal"], 0)
            self.assertGreater(o["redundant"], 0)
            self.assertAlmostEqual(G.entry_advantage(o["p"], N, v, s, g), 0, delta=1e-9)

    def test_closed_form_matches_definition(self):
        rng = np.random.default_rng(SEED)
        for _ in range(200):
            N = int(rng.integers(2, 15))
            v, s, g, p = rng.uniform(0, 2), rng.uniform(0, 1), rng.uniform(0, 2), rng.uniform(0.001, 0.999)
            self.assertAlmostEqual(G.entry_advantage(p, N, v, s, g), G.entry_advantage_bruteforce(p, N, v, s, g), places=10)

    def test_strictly_decreasing(self):
        ps = np.linspace(0, 1, 501)
        d = [G.entry_advantage(p, 10, 1.0, 0.3, 0.5) for p in ps]
        self.assertTrue(all(a > b for a, b in zip(d, d[1:])))


class T5AllPayRentDissipation(unittest.TestCase):
    """Proposition D.3: zero expected rent, mean bid s/N, total expenditure s."""

    def test_dissipation(self):
        for N in (2, 3, 5, 10):
            s = 2.0
            mean = G.allpay_mean_bid(N, s)
            self.assertAlmostEqual(mean, s / N, places=4)
            self.assertAlmostEqual(N * mean, s, places=3)
            for b in np.linspace(0, s, 9):  # indifference across the support
                self.assertAlmostEqual(s * G.allpay_cdf(b, N, s) ** (N - 1) - b, 0.0, places=12)

    def test_monte_carlo(self):
        rng = np.random.default_rng(SEED)
        N, s, n = 4, 1.0, 400_000
        bids = s * rng.random((n, N)) ** (N - 1)  # inverse of F(b) = (b/s)^{1/(N-1)}
        self.assertAlmostEqual(bids.sum(1).mean(), s, delta=0.01)


class T6CapitalAvailability(unittest.TestCase):
    """Proposition D.5: A_N(B) = 1 − Π P(K_i < B), nonincreasing in B, ≥ in N; ladder 7 → 769."""

    def test_formula_and_monotonicity(self):
        B = np.logspace(0, 3.3, 300)
        for N in (1, 5, 20):
            a = [G.availability(b, N) for b in B]
            self.assertTrue(all(x >= y - 1e-15 for x, y in zip(a, a[1:])))
        for b in B:
            self.assertLessEqual(G.availability(b, 1), G.availability(b, 5) + 1e-15)
        self.assertAlmostEqual(G.availability(100.0, 1), 0.5, places=15)
        self.assertEqual(G.appeal_ladder(), list(G.LADDER))
        self.assertEqual(round(769 / 7, 1), 109.9)

    def test_monte_carlo(self):
        rng = np.random.default_rng(SEED)
        K = np.exp(np.log(100) + rng.standard_normal((200_000, 5)))
        for b in (50, 200, 500):
            self.assertAlmostEqual((K >= b).any(1).mean(), G.availability(b, 5), delta=0.005)


class T7JointDispersion(unittest.TestCase):
    """Proposition B.3: exact regret expression, its bound, and the uniform case Δ A / 4."""

    def test_uniform_independent(self):
        rng = np.random.default_rng(SEED)
        Ls, A, d = 50.0, 20.0, 0.3
        L = rng.uniform(Ls - A, Ls + A, 1_000_000)
        for pr in (0.1, 0.5, 0.9):
            x = rng.random(L.size) < pr  # appellant action independent of L
            r = G.joint_dispersion_regret(L, x.astype(float), Ls, 0.5, d)
            self.assertAlmostEqual(r, d * A / 4, delta=0.02)

    def test_bounds_and_perfect_alignment(self):
        rng = np.random.default_rng(SEED)
        L = rng.normal(10, 4, 100_000)
        x = L - 10 + rng.normal(0, 1, L.size)
        r = G.joint_dispersion_regret(L, x, 10, 0, 0.2)
        self.assertGreaterEqual(r, 0)
        self.assertLessEqual(r, 0.2 * np.mean(np.abs(L - 10)))
        self.assertEqual(G.joint_dispersion_regret(L, L - 10, 10, 0, 0.2), 0.0)

    def test_misspecification_quadratic(self):
        """Proposition C.4 under a uniform belief, checked by numerical integration."""
        k, qs, t = 2.0, 0.4, 2 / 3
        q = np.linspace(min(t, qs), max(t, qs), 100_001)
        num = k * np.trapezoid(np.abs(q - qs), q)
        self.assertAlmostEqual(num, G.misspecification_regret_uniform(k, t, qs), places=8)


if __name__ == "__main__":
    unittest.main()
