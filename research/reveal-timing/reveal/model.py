"""Exact maths for the questions the saved data can answer.

1. When can the last revealer matter?  Votes are sealed by a hash commitment
   keccak256(sender, voteType, nonce) before the reveal phase opens (reference contracts,
   genlayer-studio hardhat/contracts/v2_contracts/ConsensusMain.sol, revealVote), so the last
   revealer cannot change its vote. Its reveal can only matter if the other seats' votes do not
   already contain a majority. We call such a seat *pivotal*.
2. Re-roll arithmetic: if a party that learns a draw early may withhold k times (each withhold
   hands the step to someone else and yields a fresh, unpredictable draw), an outcome of
   probability p is obtained with probability 1 - (1 - p)^(k + 1).
"""
from __future__ import annotations

from itertools import permutations

AGREE, DISAGREE, TIMEOUT = "A", "D", "T"


def majority_threshold(n: int) -> int:
    """More than half the seats (3 of 5, 4 of 7, ...)."""
    return n // 2 + 1


def has_majority(votes, n_seats: int) -> bool:
    m = majority_threshold(n_seats)
    counts = {}
    for v in votes:
        counts[v] = counts.get(v, 0) + 1
    return any(c >= m for c in counts.values())


def pivotal_share_of_seats(votes) -> float:
    """Share of the round's seats that would be pivotal if that seat revealed last.

    A seat is pivotal when the other seats' votes do not already reach a majority of the full
    committee. Under a uniformly random reveal order this is the probability that the last
    reveal of the round is pivotal."""
    n = len(votes)
    piv = 0
    for i in range(n):
        others = votes[:i] + votes[i + 1:]
        if not has_majority(others, n):
            piv += 1
    return piv / n


def pivotal_share_brute(votes) -> float:
    """Same quantity by enumerating every reveal order (used only by the tests)."""
    n = len(votes)
    tot = piv = 0
    for order in permutations(range(n)):
        tot += 1
        others = [votes[j] for j in order[:-1]]
        piv += not has_majority(others, n)
    return piv / tot


def pivot_from_disagree_counts(counts_by_k):
    """Expected number of rounds whose last reveal is pivotal, from the distribution of the
    number of disagree votes per 5-seat round (all other seats treated as agree).

    Treating every non-disagree seat as agree is a LOWER bound: replacing an agree vote with a
    timeout never takes a majority away from the other seats (checked exhaustively in tests)."""
    n = len(counts_by_k) - 1
    exp = 0.0
    for k, rounds in enumerate(counts_by_k):
        votes = [DISAGREE] * k + [AGREE] * (n - k)
        exp += rounds * pivotal_share_of_seats(votes)
    return exp


def pivot_upper_bound_rounds(disagree_counts, timeout_counts, mixed_contested_with_timeouts):
    """Upper bound on rounds whose last reveal can be pivotal, for 5-seat rounds.

    Pivotal needs the other four seats to hold no 3 equal votes, so at least two of them are
    not agree, so the round has at least two non-agree seats. Such a round has >= 2 disagree,
    or >= 2 timeouts, or exactly one of each plus agree votes (a contested round with a
    timeout). Union bound over the three."""
    d2 = sum(disagree_counts[2:])
    t2 = sum(timeout_counts[2:])
    return d2 + t2 + mixed_contested_with_timeouts


def reroll_probability(p: float, withholds: int) -> float:
    return 1.0 - (1.0 - p) ** (withholds + 1)


def expected_last_share(n: int) -> float:
    return 1.0 / n


def binom_sf(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p)."""
    from scipy.stats import binom
    return float(binom.sf(k - 1, n, p))
