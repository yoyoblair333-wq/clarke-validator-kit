"""Part 2, §3.1 and Appendix A.4: the exactly solved four-round planner.

Fixed-column ladder N = (5, 7, 11, 13). The latent population decision D is 0 or 1
with probability 1/2 each. Persistent evaluator agreement p takes 0.60, 0.75, 0.90
with probabilities 0.40, 0.40, 0.20, independently of D. Given (D, p), an Accept
ballot has probability q = p if D = 1 and 1 - p if D = 0, independently across
ballots and rounds. Loss L for a final decision that differs from D, seat price g,
zero latency price. The output at a stop is the strict majority of the last round;
the planner may use the whole public history (sufficient state (r, A_r, d_r)).
"""
from functools import lru_cache
from math import comb

import numpy as np

PANELS = (5, 7, 11, 13)
P_VALUES = (0.60, 0.75, 0.90)
P_WEIGHTS = (0.40, 0.40, 0.20)
TYPES = [(d, p, 0.5 * w) for d in (0, 1) for p, w in zip(P_VALUES, P_WEIGHTS)]


def q_accept(d, p):
    return p if d == 1 else 1.0 - p


def posterior(A, N):
    """Posterior over (d, p) after A Accept ballots out of N in total."""
    w = np.array([rho * q_accept(d, p) ** A * (1 - q_accept(d, p)) ** (N - A) for d, p, rho in TYPES])
    return w / w.sum()


def majority(k, n):
    return 1 if 2 * k > n else 0


class Planner:
    def __init__(self, L=100.0, g=1.0, panels=PANELS):
        self.L, self.g, self.panels = float(L), float(g), tuple(panels)
        self.R = len(panels) - 1
        self.cum = np.cumsum(panels)
        self._V = lru_cache(maxsize=None)(self._V_impl)

    # conditional loss from stopping at (r, A, d)
    def stop_value(self, r, A, d):
        post = posterior(A, int(self.cum[r]))
        return self.L * sum(post[i] for i, (dd, p, _) in enumerate(TYPES) if dd == 1 - d)

    def predictive(self, r, A):
        """Posterior predictive law of the Accept count of round r + 1."""
        n = self.panels[r + 1]
        post = posterior(A, int(self.cum[r]))
        m = np.zeros(n + 1)
        for i, (d, p, _) in enumerate(TYPES):
            q = q_accept(d, p)
            m += post[i] * np.array([comb(n, k) * q ** k * (1 - q) ** (n - k) for k in range(n + 1)])
        return m

    def continue_value(self, r, A):
        n = self.panels[r + 1]
        m = self.predictive(r, A)
        return self.g * n + sum(m[k] * self._V(r + 1, A + k, majority(k, n)) for k in range(n + 1))

    def _V_impl(self, r, A, d):
        s = self.stop_value(r, A, d)
        if r == self.R:
            return s
        return min(s, self.continue_value(r, A))

    def bellman_continues(self, r, A, d):
        """Optimal action; ties stop (pre-registered choice)."""
        if r == self.R:
            return False
        return self.continue_value(r, A) < self.stop_value(r, A, d)

    # ---------- policy evaluation ----------
    def evaluate(self, policy):
        """Ex ante (expected seats, error probability, objective) of policy(r, A, d) -> bool."""
        def rec(r, A, d):
            if r == self.R or not policy(r, A, d):
                return 0.0, self.stop_value(r, A, d) / self.L if self.L > 0 else self._err(r, A, d)
            n = self.panels[r + 1]
            m = self.predictive(r, A)
            seats, err = float(n), 0.0
            for k in range(n + 1):
                s2, e2 = rec(r + 1, A + k, majority(k, n))
                seats += m[k] * s2
                err += m[k] * e2
            return seats, err
        n0 = self.panels[0]
        m0 = self.prior_predictive0()
        seats, err = float(n0), 0.0
        for k in range(n0 + 1):
            s2, e2 = rec(0, k, majority(k, n0))
            seats += m0[k] * s2
            err += m0[k] * e2
        return seats, err, self.g * seats + self.L * err

    def _err(self, r, A, d):
        post = posterior(A, int(self.cum[r]))
        return sum(post[i] for i, (dd, p, _) in enumerate(TYPES) if dd == 1 - d)

    def prior_predictive0(self):
        n = self.panels[0]
        m = np.zeros(n + 1)
        for d, p, rho in TYPES:
            q = q_accept(d, p)
            m += rho * np.array([comb(n, k) * q ** k * (1 - q) ** (n - k) for k in range(n + 1)])
        return m

    def round0_table(self):
        n0 = self.panels[0]
        return [(k, self.stop_value(0, k, majority(k, n0)), self.continue_value(0, k)) for k in range(n0 + 1)]

    # ---------- Bellman gaps (used by the Part 4 identity test) ----------
    def q_values(self, r, A, d):
        stop = self.stop_value(r, A, d)
        cont = self.continue_value(r, A) if r < self.R else np.inf
        return stop, cont

    def regret_by_gaps(self, policy):
        """E_pi[ sum over visited histories of Q*(h, a) - min_a' Q*(h, a') ]  (Part 4 §2.1)."""
        def rec(r, A, d):
            stop, cont = self.q_values(r, A, d)
            best = min(stop, cont)
            act = r < self.R and policy(r, A, d)
            gap = (cont if act else stop) - best
            if not act:
                return gap
            n = self.panels[r + 1]
            m = self.predictive(r, A)
            return gap + sum(m[k] * rec(r + 1, A + k, majority(k, n)) for k in range(n + 1))
        n0 = self.panels[0]
        m0 = self.prior_predictive0()
        return sum(m0[k] * rec(0, k, majority(k, n0)) for k in range(n0 + 1))

    def optimal_objective(self):
        n0 = self.panels[0]
        m0 = self.prior_predictive0()
        return self.g * n0 + sum(m0[k] * self._V(0, k, majority(k, n0)) for k in range(n0 + 1))


def stop_after_five(r, A, d):
    return False


def buy_all(r, A, d):
    return True


def table(L=100.0, g=1.0):
    pl = Planner(L, g)
    return {
        "stop5": pl.evaluate(stop_after_five),
        "bellman": pl.evaluate(pl.bellman_continues),
        "buyall": pl.evaluate(buy_all),
        "round0": pl.round0_table(),
        "continue_set": [k for k in range(6) if pl.bellman_continues(0, k, majority(k, 5))],
    }
