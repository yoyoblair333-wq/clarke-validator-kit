"""Monte Carlo of GenLayer rounds when one LLM provider fails or changes behaviour.

Per seat, a validator ends up in one of four states:
  BASE    answers with an unaffected model (the answer the network would give
          without the incident)
  CHANGED answers with a model whose behaviour changed (systematically
          different answer; all CHANGED seats give the same answer)
  NOISE   ordinary honest dissent unrelated to the incident (matches nobody)
  DOWN    no usable model: times out (node docs) or, in "error_agree" mode,
          returns an error result that matches other DOWN seats (Studio)

A round seats `committee` validators drawn without replacement with weights
`weight` (uniform on Studio; sqrt(stake) on Bradbury), and one seat, chosen
uniformly, leads. The leader proposes its answer. Each other seat agrees if
its answer equals the leader's. The round is accepted when agreeing seats,
leader included, are a strict majority of the committee (3 of 5, 4 of 7).
A leader that is DOWN times out (no proposal) unless error_agree is on.
A round that is not accepted is followed by a new round with a new leader
and a fresh committee, up to `rotations` more rounds; then the transaction
is UNDETERMINED (stalled).

Seat states are independent across seats given the incident: each seat walks
its own fallback chain, and an affected candidate fails with probability
`severity` per call (1.0 = full outage). With fallback="fail_fast" a failed
call moves to the next candidate; with fallback="hang" the seat runs out of
time and is DOWN (no fallback in time).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Callable, Sequence

import numpy as np

from .chains import Candidate

BASE, CHANGED, NOISE, DOWN = 0, 1, 2, 3
STATES = ("BASE", "CHANGED", "NOISE", "DOWN")

Pred = Callable[[Candidate], bool]
NEVER: Pred = lambda c: False


@dataclass
class Incident:
    name: str
    outage: Pred = NEVER        # candidates that fail
    changed: Pred = NEVER       # candidates whose answers change
    severity: float = 1.0       # share of calls to an affected candidate that fail
    fallback: str = "fail_fast"  # or "hang"


@dataclass
class Network:
    chains: Sequence[Sequence[Candidate]]
    weight: np.ndarray
    committee: int = 5
    rotations: int = 3
    noise_dissent: float = 0.0   # P(honest unrelated dissent) per answering seat
    noise_timeout: float = 0.0   # P(seat times out for unrelated reasons)
    error_agree: bool = False    # DOWN seats return matching error results
    appeal_committee: int = 7
    studio_secondary: bool = False  # Studio: after its own chain, a seat tries one other
                                    # validator's provider, drawn at random (node/llm.lua)
    labels: Sequence[str] = field(default_factory=list)


def seat_probs(chain: Sequence[Candidate], inc: Incident, noise_dissent=0.0, noise_timeout=0.0) -> np.ndarray:
    """P(BASE, CHANGED, NOISE, DOWN) for one validator under an incident."""
    p = np.zeros(4)
    reach = 1.0
    for cand in chain:
        if reach <= 0:
            break
        fail = inc.severity if inc.outage(cand) else 0.0
        ans = reach * (1.0 - fail)
        p[CHANGED if inc.changed(cand) else BASE] += ans
        if inc.fallback == "hang" and fail > 0:
            p[DOWN] += reach * fail
            reach = 0.0
        else:
            reach *= fail
    p[DOWN] += reach
    # unrelated noise on top: a timeout takes the seat, then dissent replaces an answer
    answered = p[BASE] + p[CHANGED]
    out = np.array([p[BASE], p[CHANGED], 0.0, p[DOWN]]) * (1 - noise_timeout)
    out[DOWN] += noise_timeout
    if answered > 0:
        out[NOISE] = (out[BASE] + out[CHANGED]) * noise_dissent
        out[BASE] *= 1 - noise_dissent
        out[CHANGED] *= 1 - noise_dissent
    return out / out.sum()


def state_matrix(net: Network, inc: Incident) -> np.ndarray:
    if not net.studio_secondary:
        return np.array([seat_probs(c, inc, net.noise_dissent, net.noise_timeout) for c in net.chains])
    raw = np.array([seat_probs(c, inc) for c in net.chains])        # no noise yet
    n = len(raw)
    rows = []
    for i in range(n):
        p = raw[i].copy()
        # a hung primary leaves no time for the secondary; a fast failure does
        left = p[DOWN] if inc.fallback == "fail_fast" else 0.0
        if left > 0 and n > 1:
            others = np.delete(raw, i, axis=0).mean(axis=0)
            p[DOWN] -= left
            p += left * others
        rows.append(p)
    out = []
    for p in rows:
        q = np.array([p[BASE], p[CHANGED], 0.0, p[DOWN]]) * (1 - net.noise_timeout)
        q[DOWN] += net.noise_timeout
        q[NOISE] = (q[BASE] + q[CHANGED]) * net.noise_dissent
        q[BASE] *= 1 - net.noise_dissent
        q[CHANGED] *= 1 - net.noise_dissent
        out.append(q / q.sum())
    return np.array(out)


def _draw_committees(rng, weight, n, k, exclude=None):
    """n committees of k distinct validators, weight-proportional (Gumbel top-k)."""
    logw = np.log(np.asarray(weight, float))
    g = logw[None, :] + rng.gumbel(size=(n, len(weight)))
    if exclude is not None:
        g[exclude] = -np.inf
    return np.argsort(-g, axis=1)[:, :k]


def _draw_states(rng, P, members):
    cum = np.cumsum(P, axis=1)[members]            # (n, k, 4)
    u = rng.random(members.shape)[..., None]
    return (u > cum).sum(axis=-1).clip(0, 3)       # state index


def _tally(states, leader_col, k, error_agree):
    """Return accepted mask and the accepted answer for one round."""
    n = states.shape[0]
    lead = states[np.arange(n), leader_col]
    match = states == lead[:, None]
    match &= (states != NOISE)
    if not error_agree:
        match &= states != DOWN
    agree = match.sum(axis=1)                       # leader counts itself if it matches
    proposed = lead != NOISE
    if not error_agree:
        proposed &= lead != DOWN
    # a NOISE leader still proposes; nobody can match it, so it is never accepted
    accepted = (agree > k // 2) & proposed
    return accepted, lead


def simulate(net: Network, inc: Incident, n_tx: int, seed: int) -> dict:
    """Outcome shares over n_tx transactions."""
    rng = np.random.default_rng(seed)
    P = state_matrix(net, inc)
    k = net.committee
    done = np.zeros(n_tx, bool)
    outcome = np.full(n_tx, -1)                     # accepted answer state, -1 = undetermined
    first_round_ok = None
    rounds_used = np.zeros(n_tx, int)
    for r in range(net.rotations + 1):
        idx = np.flatnonzero(~done)
        if idx.size == 0:
            break
        mem = _draw_committees(rng, net.weight, idx.size, k)
        st = _draw_states(rng, P, mem)
        leader = rng.integers(0, k, idx.size)
        acc, ans = _tally(st, leader, k, net.error_agree)
        if r == 0:
            first_round_ok = acc.mean()
        rounds_used[idx] = r + 1
        outcome[idx[acc]] = ans[acc]
        done[idx[acc]] = True
    res = {
        "accepted_base": float((outcome == BASE).mean()),
        "accepted_changed": float((outcome == CHANGED).mean()),
        "accepted_error": float((outcome == DOWN).mean()),
        "undetermined": float((outcome == -1).mean()),
        "first_round_accepted": float(first_round_ok),
        "mean_rounds": float(rounds_used.mean()),
        "seat_share_down": float(P[:, DOWN].mean()),
        "seat_share_changed": float(P[:, CHANGED].mean()),
    }
    # Appeal of a CHANGED (flipped) result: 7 fresh validators, re-check; overturn if a
    # strict majority answers BASE (they disagree with the changed result).
    if net.appeal_committee and len(net.weight) >= net.appeal_committee and (outcome == CHANGED).any():
        m = int((outcome == CHANGED).sum())
        am = _draw_committees(rng, net.weight, m, net.appeal_committee)
        ast = _draw_states(rng, P, am)
        res["appeal_overturns_flip"] = float(((ast == BASE).sum(axis=1) > net.appeal_committee // 2).mean())
    else:
        res["appeal_overturns_flip"] = None
    return res


def run_seeds(net: Network, inc: Incident, n_tx=20000, seeds=range(10)) -> dict:
    """Mean and 95% interval (2.5th-97.5th percentile over seeds) of each metric."""
    runs = [simulate(net, inc, n_tx, 20261204 + s) for s in seeds]
    out = {}
    for key in runs[0]:
        vals = [r[key] for r in runs if r[key] is not None]
        if not vals:
            out[key] = None
            continue
        a = np.array(vals)
        out[key] = {"mean": float(a.mean()), "lo": float(np.percentile(a, 2.5)),
                    "hi": float(np.percentile(a, 97.5))}
    return out


def exact_first_round(net: Network, inc: Incident) -> dict:
    """Exact single-round outcome shares for UNIFORM weights, by enumeration.

    Used to check the Monte Carlo. Enumerates every committee and leader seat,
    and every joint state through the product of per-seat probabilities."""
    P = state_matrix(net, inc)
    n, k = len(P), net.committee
    tot = {"accepted_base": 0.0, "accepted_changed": 0.0, "accepted_error": 0.0, "not_accepted": 0.0}
    combos = list(combinations(range(n), k))
    for com in combos:
        sub = P[list(com)]
        # distribution over joint states via iteration (4^k terms, k <= 7)
        for lead in range(k):
            # P(leader state s) * P(others matching count > k//2 - 1)
            for s in range(4):
                ps = sub[lead, s]
                if ps == 0:
                    continue
                proposes = s in (BASE, CHANGED) or (s == DOWN and net.error_agree)
                if not proposes:
                    tot["not_accepted"] += ps / k / len(combos)
                    continue
                # distribution of number of other seats in state s
                dist = np.array([1.0])
                for j in range(k):
                    if j == lead:
                        continue
                    q = sub[j, s]
                    dist = np.convolve(dist, [1 - q, q])
                need = k // 2  # others needed, leader counts as one
                p_acc = dist[need:].sum()
                key = {BASE: "accepted_base", CHANGED: "accepted_changed", DOWN: "accepted_error"}[s]
                tot[key] += ps * p_acc / k / len(combos)
                tot["not_accepted"] += ps * (1 - p_acc) / k / len(combos)
    return tot
