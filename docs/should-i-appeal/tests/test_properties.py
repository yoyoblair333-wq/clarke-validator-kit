"""S3: properties the theorems imply, on seeded random inputs (stdlib only)."""
import math
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import calc  # noqa: E402

SEED = 20261205
TRIALS = 2000


def rnd_terms(r):
    return dict(B=10 ** r.uniform(-2, 4), zeta=r.choice([0.5, 1.5, r.uniform(0, 3)]),
                m0=r.uniform(0, 50), lam=r.uniform(0, 0.5), x=r.uniform(-50, 50),
                f=r.uniform(0, 50), V=r.uniform(0, 200))


class TestThreshold(unittest.TestCase):
    def test_monotone(self):
        """q* rises with costs (m0, lam, f), falls with value (x, V) and reward (zeta): eq. (4) p.15."""
        r = random.Random(SEED)
        for _ in range(TRIALS):
            d = rnd_terms(r)
            q0 = calc.threshold(d)["q_star"]
            for k, sign in (("m0", 1), ("lam", 1), ("f", 1), ("x", -1), ("V", -1), ("zeta", -1)):
                d2 = dict(d)
                d2[k] = d[k] + r.uniform(0.01, 5)
                q1 = calc.threshold(d2)["q_star"]
                if sign > 0:
                    self.assertGreaterEqual(q1, q0 - 1e-12, (k, d))
                elif k in ("V", "zeta") and q0 < 0:
                    # a larger denominator moves a negative q* toward 0
                    self.assertLessEqual(abs(q1), abs(q0) + 1e-12)
                    self.assertLessEqual(q1, 1e-12)  # stays in the 'always' band
                else:
                    self.assertLessEqual(q1, q0 + 1e-12, (k, d))

    def test_B_cancels(self):
        """With no costs or private terms, q* = 1/(1+zeta) at every bond: §F.2 p.19."""
        r = random.Random(SEED + 1)
        for _ in range(TRIALS):
            zeta = r.uniform(0, 3)
            q = calc.threshold(dict(B=10 ** r.uniform(-3, 6), zeta=zeta))["q_star"]
            self.assertAlmostEqual(q, 1 / (1 + zeta), places=12)

    def test_cor_c3_cost_formula(self):
        """2/3 + 2m/(3B): Cor C.3 p.13, §4.1 p.7."""
        r = random.Random(SEED + 2)
        for _ in range(TRIALS):
            B, m = 10 ** r.uniform(-2, 4), r.uniform(0, 100)
            q = calc.threshold(dict(B=B, zeta=0.5, m0=m))["q_star"]
            self.assertTrue(math.isclose(q, 2 / 3 + 2 * m / (3 * B), rel_tol=1e-12))

    def test_sign_U_equals_sign_q_minus_qstar(self):
        """U is linear in q with positive slope; it vanishes at q*: eq. (1) p.11."""
        r = random.Random(SEED + 3)
        for _ in range(TRIALS):
            d = rnd_terms(r)
            d["q"] = r.random()
            qs = calc.threshold(d)["q_star"]
            U = calc.expected_value(d)["U"]
            scale = d["B"] * (1 + d["zeta"]) + d["V"]
            self.assertTrue(math.isclose(U, scale * (d["q"] - qs), rel_tol=1e-9, abs_tol=1e-9 * scale))

    def test_theorem_c2_identity(self):
        """With R from eq. (3), U(q) = (B + R)(q - q*): Theorem C.2 p.13."""
        r = random.Random(SEED + 4)
        for _ in range(TRIALS):
            qt, B, m, q = r.uniform(0.01, 0.99), 10 ** r.uniform(-2, 4), r.uniform(0, 20), r.random()
            R = calc.calibrated_reward(dict(q_target=qt, B=B, m=m))["R"]
            U = calc.expected_value(dict(q=q, B=B, zeta=R / B, m0=m))["U"]
            self.assertTrue(math.isclose(U, (B + R) * (q - qt), rel_tol=1e-9, abs_tol=1e-9 * (B + R)))

    def test_decide_consistency(self):
        r = random.Random(SEED + 5)
        for _ in range(TRIALS):
            d = rnd_terms(r)
            d["q"], d["K"] = r.random(), r.uniform(0, 2 * (d["B"] + d["f"]))
            o = calc.decide(d)
            self.assertEqual(o["affordable"], d["K"] >= d["B"] + d["f"])
            self.assertEqual(o["appeal"], o["affordable"] and o["U"] > 0)

    def test_misspec_regret(self):
        """Prop C.4 p.13: zero at t = q*, symmetric, quadratic."""
        r = random.Random(SEED + 6)
        for _ in range(TRIALS):
            k, q, d = r.uniform(0.1, 5), r.uniform(0.1, 0.9), r.uniform(0, 0.1)
            self.assertEqual(calc.misspec_regret(dict(kappa=k, t=q, q_star=q))["regret"], 0)
            a = calc.misspec_regret(dict(kappa=k, t=q + d, q_star=q))["regret"]
            b = calc.misspec_regret(dict(kappa=k, t=q - d, q_star=q))["regret"]
            self.assertTrue(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-15))


class TestEntry(unittest.TestCase):
    def rnd(self, r):
        N = r.randint(2, 40)
        v, s = r.uniform(0, 5), r.uniform(0, 5)
        return N, v, s

    def test_advantage_matches_enumeration_and_decreases(self):
        """D_N(p) closed form = Binomial enumeration; strictly decreasing: proof of Thm D.2 p.14."""
        r = random.Random(SEED + 7)
        for _ in range(500):
            N, v, s = self.rnd(r)
            g = r.uniform(0, v + s)
            ps = sorted(r.random() for _ in range(6))
            prev = None
            for p in ps:
                closed = calc._advantage(p, N, v, s, g)
                sub = wait = 0.0
                for k in range(N):
                    w = math.comb(N - 1, k) * p ** k * (1 - p) ** (N - 1 - k)
                    sub += w * (v + s / (k + 1) - g)
                    wait += w * (v if k > 0 else 0.0)
                self.assertTrue(math.isclose(closed, sub - wait, rel_tol=1e-9, abs_tol=1e-9))
                if prev is not None and p > prev[0] + 1e-9 and v + s > 1e-6:
                    self.assertLess(closed, prev[1] + 1e-12)
                prev = (p, closed)

    def test_regimes_and_bounds(self):
        r = random.Random(SEED + 8)
        for _ in range(TRIALS):
            N, v, s = self.rnd(r)
            if v + s <= 0:
                continue
            g = r.uniform(0, 1.2 * (v + s))
            o = calc.entry(dict(N=N, v=v, s=s, g=g))
            self.assertTrue(0 <= o["p"] <= 1)
            self.assertTrue(0 <= o["no_appeal"] <= 1)
            if g >= v + s:
                self.assertEqual((o["regime"], o["p"]), ("none", 0.0))
            elif g <= s / N:
                self.assertEqual(o["regime"], "full")
                self.assertEqual(o["redundant"], N - 1)
            else:
                self.assertEqual(o["regime"], "interior")
                self.assertGreater(o["no_appeal"], 0)
                self.assertGreater(o["redundant"], 0)
                # equilibrium condition D_N(p) = 0 (Thm D.2)
                self.assertLess(abs(calc._advantage(o["p"], N, v, s, g)), 1e-9 * (v + s + g))

    def test_p_nonincreasing_in_g(self):
        r = random.Random(SEED + 9)
        for _ in range(500):
            N, v, s = self.rnd(r)
            gs = sorted(r.uniform(0, 1.2 * (v + s)) for _ in range(8))
            ps = [calc.entry(dict(N=N, v=v, s=s, g=g))["p"] for g in gs]
            for a, b in zip(ps, ps[1:]):
                self.assertLessEqual(b, a + 1e-12)

    def test_volunteer_case(self):
        """s = 0 reduces Thm D.2 to the volunteer benchmark p = 1 - (g/v)^(1/(N-1)) (§D p.13)."""
        r = random.Random(SEED + 10)
        for _ in range(500):
            N, v = r.randint(2, 30), r.uniform(0.1, 5)
            g = r.uniform(0.001, 0.999) * v
            p = calc.entry(dict(N=N, v=v, s=0, g=g))["p"]
            self.assertTrue(math.isclose(p, 1 - (g / v) ** (1 / (N - 1)), rel_tol=1e-9, abs_tol=1e-12))

    def test_allpay(self):
        """Prop D.3 p.14: each spends s/N; total s; the CDF's mean bid is s/N."""
        r = random.Random(SEED + 11)
        for _ in range(200):
            N, s = r.randint(2, 30), r.uniform(0.1, 10)
            o = calc.allpay(dict(N=N, s=s))
            self.assertTrue(math.isclose(o["mean_bid"] * N, o["total"], rel_tol=1e-12))
            # integrate 1 - F(b) = 1 - (b/s)^(1/(N-1)) numerically
            M = 20000
            area = sum((1 - ((i + 0.5) / M) ** (1 / (N - 1))) for i in range(M)) * s / M
            self.assertTrue(math.isclose(area, s / N, rel_tol=2e-3))


class TestCapital(unittest.TestCase):
    def test_availability_bounds_and_monotone(self):
        """Prop D.5 eq. (5) p.15: A_N in [0,1], nonincreasing in B, nondecreasing in N."""
        r = random.Random(SEED + 12)
        for _ in range(TRIALS):
            med, sig = 10 ** r.uniform(0, 3), r.uniform(0.2, 3)
            B1 = 10 ** r.uniform(-1, 4)
            B2 = B1 * (1 + r.uniform(0, 3))
            N = r.randint(1, 50)
            a = calc.availability(dict(B=B1, N=N, median=med, sigma=sig))["A"]
            b = calc.availability(dict(B=B2, N=N, median=med, sigma=sig))["A"]
            c = calc.availability(dict(B=B1, N=N + 1, median=med, sigma=sig))["A"]
            for z in (a, b, c):
                self.assertTrue(0 <= z <= 1)
            self.assertLessEqual(b, a + 1e-12)
            self.assertGreaterEqual(c, a - 1e-12)

    def test_norm_cdf_against_stdlib(self):
        r = random.Random(SEED + 13)
        for _ in range(TRIALS):
            z = r.uniform(-12, 12)
            want = 0.5 * math.erfc(-z / math.sqrt(2))
            self.assertTrue(math.isclose(calc.norm_cdf(z), want, rel_tol=1e-12, abs_tol=1e-15), z)

    def test_rung_monotone_in_capital(self):
        r = random.Random(SEED + 14)
        for _ in range(TRIALS):
            W, f = 10 ** r.uniform(-2, 2), r.uniform(0, 100)
            K1 = r.uniform(0, 2000 * W)
            K2 = K1 + r.uniform(0, 500 * W)
            a = calc.afford_rung(dict(K=K1, W=W, f=f))["max_rung"]
            b = calc.afford_rung(dict(K=K2, W=W, f=f))["max_rung"]
            self.assertLessEqual(a, b)
            self.assertTrue(0 <= a <= 8)


class TestCredibility(unittest.TestCase):
    def test_e7_identities(self):
        """Prop E.7 p.17: chi = ac; 1 - chi = (1-a) + a(1-c); exact change formula."""
        r = random.Random(SEED + 15)
        for _ in range(TRIALS):
            a, c, a2, c2 = (r.random() for _ in range(4))
            o = calc.credibility(dict(a=a, c=c))
            o2 = calc.credibility(dict(a=a2, c=c2))
            self.assertTrue(math.isclose(1 - o["chi"], o["fail_no_appeal"] + o["fail_not_corrected"], abs_tol=1e-15))
            self.assertLessEqual(o["chi"], min(a, c) + 1e-15)
            delta = c * (a2 - a) + a * (c2 - c) + (a2 - a) * (c2 - c)
            self.assertTrue(math.isclose(o2["chi"] - o["chi"], delta, abs_tol=1e-12))

    def test_counts(self):
        r = random.Random(SEED + 16)
        for _ in range(TRIALS):
            E = r.randint(1, 500)
            A = r.randint(1, E)
            C = r.randint(0, A)
            o = calc.credibility_counts(dict(E=E, A=A, C=C))
            self.assertTrue(math.isclose(o["a_hat"] * o["c_hat"], o["chi_hat"], rel_tol=1e-12, abs_tol=1e-15))


if __name__ == "__main__":
    unittest.main()
