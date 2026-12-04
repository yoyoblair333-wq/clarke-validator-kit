"""Part 2: a security budget. How much stake does a coordinated group need before it holds
a majority of a committee with probability p?

Framing: this is the stake an honest network must keep out of any single coordinated
group's hands, per committee size, for mainnet planning. Probabilities are of *holding a
majority of seats*; they are not probabilities of getting a wrong result accepted or
finalized (that also needs a wrong proposal, the honest seats to be outvoted, and the
result to survive the appeal window).

Model (labelled in the README):
  * honest validators: Bradbury's 48 stakes after the epoch-10 prime, weight sqrt(stake);
  * the group adds stake S (a newcomer; S is also reported as a share of the new total),
    split equally over k identities of at least the 42,000 GEN minimum. Under sqrt weights
    total weight k*sqrt(S/k) = sqrt(kS) grows with k, so the cheapest budget is found by
    searching k exactly (it is the largest split, or next to it);
  * committees of n by weighted draws without replacement (successive sampling);
  * majority = more than half the seats; leader = uniform among the members (observed on
    Bradbury; the docs' stake-weighted leader is a sensitivity case).
All probabilities are exact (jury.sampling) and cross-checked by Monte Carlo.
"""
from __future__ import annotations

import math

import numpy as np

from .inputs import MIN_STAKE
from .sampling import (majority, mc_attacker_seats, p_at_least, p_majority, p_majority_and_leader,
                       seat_distribution)
from .stats import wilson

TARGETS = (0.01, 0.10, 0.50)

# Committee ladder. 5, 7 and 11 are documented (appeal-process.mdx); 13 and 23 are appeal
# sizes seen on chain 4221 (full-history: Bradbury 13; retired deployment 11, 13, 21, 23,
# 43-49) and match genlayer-studio's appeal formula (2*f*n + 1) + 2 for f = 1, 2; 21 is the
# observed expanded normal round. Validator-appeal rounds have no leader.
LADDER = [
    {"n": 5, "kind": "normal", "source": "docs: first normal round"},
    {"n": 7, "kind": "appeal", "source": "docs: N + 2 fresh validators"},
    {"n": 11, "kind": "normal", "source": "docs: next expanded normal round"},
    {"n": 13, "kind": "appeal", "source": "observed on chain 4221; Studio formula"},
    {"n": 21, "kind": "normal", "source": "observed on chain 4221 (retired deployment)"},
    {"n": 23, "kind": "appeal", "source": "observed on chain 4221; Studio formula"},
]


class Budget:
    def __init__(self, honest_stake, beta: float = 0.5, min_stake: float = MIN_STAKE, nodes: int = 160):
        self.h_stake = np.asarray(honest_stake, float)
        self.beta = beta
        self.min_stake = float(min_stake)
        self.hw = self.h_stake ** beta
        self.T = float(self.h_stake.sum())
        self.nodes = nodes

    # -- probabilities ---------------------------------------------------------------
    def w(self, s):
        return float(s) ** self.beta

    def p(self, k: int, s: float, n: int, leader: bool = False) -> float:
        if leader:
            return p_majority_and_leader(k, self.w(s), self.hw, n, self.nodes)
        return p_majority(k, self.w(s), self.hw, n, self.nodes)

    # -- inverse: cheapest stake for a target ----------------------------------------
    def _s_star(self, k, n, target, leader, s_hi=1e12):
        """Smallest per-identity stake s >= min with P(k, s) >= target, or None."""
        lo = self.min_stake
        if self.p(k, lo, n, leader) >= target:
            return lo
        if self.p(k, s_hi, n, leader) < target:
            return None
        hi = s_hi
        for _ in range(80):
            mid = math.sqrt(lo * hi)
            if self.p(k, mid, n, leader) >= target:
                hi = mid
            else:
                lo = mid
            if hi / lo < 1 + 1e-7:
                break
        return hi

    def cheapest(self, n: int, target: float, leader: bool = False, k_window: int = 60):
        """Exact minimum total stake S = k * s over integer k, for P(majority[, leader]) >= target."""
        m = majority(n)
        # k0: fewest minimum-stake identities that reach the target
        lo, hi = m, m
        while self.p(hi, self.min_stake, n, leader) < target:
            lo, hi = hi, hi * 2
            if hi > 200_000:
                return None
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.p(mid, self.min_stake, n, leader) >= target:
                hi = mid
            else:
                lo = mid
        k0 = hi if self.p(hi, self.min_stake, n, leader) >= target else lo
        best = (k0 * self.min_stake, k0, self.min_stake)
        for k in range(max(m, k0 - k_window), k0):
            s = self._s_star(k, n, target, leader)
            if s is not None and k * s < best[0]:
                best = (k * s, k, s)
        S, k, s = best
        return self.describe(S, k, s, n, leader)

    def describe(self, S, k, s, n, leader=False):
        aw = k * self.w(s)
        return {"n": n, "leader_too": leader, "stake_GEN": S, "identities": int(k), "stake_per_identity": s,
                "share_of_total_stake": S / (self.T + S), "share_of_selection_weight": aw / (aw + self.hw.sum()),
                "p_exact": self.p(k, s, n, leader)}

    # -- curve: probability against share of stake, maximum split --------------------
    def curve(self, n, shares, leader=False):
        out = []
        for f in shares:
            S = f * self.T / (1 - f)
            k = max(1, int(S // self.min_stake))
            out.append(self.p(k, S / k, n, leader) if k >= majority(n) else 0.0)
        return np.array(out)


def mc_check(b: Budget, row: dict, rng, reps: int):
    """Monte Carlo cross-check of one budget row (seat majority; leader rows add a uniform
    leader draw)."""
    k, s, n = row["identities"], row["stake_per_identity"], row["n"]
    seats = mc_attacker_seats(k, b.w(s), b.hw, n, reps, rng)
    hit = seats >= majority(n)
    if row["leader_too"]:
        hit &= rng.random(reps) < seats / n
    x = int(hit.sum())
    lo, hi = wilson(x, reps)
    return {"mc": x / reps, "mc_lo": lo, "mc_hi": hi, "reps": reps,
            "exact_inside_95ci": bool(lo <= row["p_exact"] <= hi)}


def mc_leader_weighted(b: Budget, row: dict, rng, reps: int, beta_leader: float = 0.5):
    """Docs variant: the leader is chosen among the members with weight stake^beta_leader."""
    k, s, n = row["identities"], row["stake_per_identity"], row["n"]
    w = np.concatenate([np.full(k, b.w(s)), b.hw])
    lw = np.concatenate([np.full(k, s ** beta_leader), b.h_stake ** beta_leader])
    hits = 0
    done = 0
    while done < reps:
        r = min(100_000, reps - done)
        keys = rng.exponential(size=(r, len(w))) / w
        idx = np.argpartition(keys, n - 1, axis=1)[:, :n]
        att = idx < k
        maj = att.sum(axis=1) >= majority(n)
        lws = lw[idx]
        pl = (lws * att).sum(axis=1) / lws.sum(axis=1)
        hits += int((maj & (rng.random(r) < pl)).sum())
        done += r
    return hits / reps


def ladder_survival(b: Budget, k: int, s: float, sizes, rng, reps: int):
    """P(the group holds a majority in every committee of `sizes`, each drawn fresh from the
    validators not used before in the same transaction)."""
    w = np.concatenate([np.full(k, b.w(s)), b.hw])
    N = len(w)
    alive = np.ones(reps, bool)
    used = np.zeros((reps, N), bool)
    out = []
    for n in sizes:
        keys = rng.exponential(size=(reps, N)) / w
        keys[used] = np.inf
        avail = (~used).sum(axis=1)
        if (avail < n).any():
            out.append(None)
            break
        idx = np.argpartition(keys, n - 1, axis=1)[:, :n]
        alive &= (idx < k).sum(axis=1) >= majority(n)
        np.put_along_axis(used, idx, True, axis=1)
        out.append(float(alive.mean()))
    return out
