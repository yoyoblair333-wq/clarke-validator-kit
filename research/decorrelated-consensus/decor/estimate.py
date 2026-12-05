"""Correlation ledger from the gold seat table: gold-free (votes + canary subset) and gold (all labels)."""
import hashlib
import math
from itertools import combinations

from . import core


def stance(r):
    return "agree" if r["vote"] in ("lead", "agree") else "disagree"


def canary_rounds(round_ids, frac_ppm=250_000, salt=b"decorr-canary-v1"):
    """Seeded 25% subset of rounds treated as blind canaries (gold visible only there)."""
    out = set()
    for rid in round_ids:
        h = int.from_bytes(hashlib.sha256(salt + rid.encode()).digest()[:8], "big") % core.S
        if h < frac_ppm:
            out.add(rid)
    return out


def ledger(by_round, round_ids, canaries):
    """Counters: pairs {(a,b): [n, d, both_wrong]}, canary {a: [c, w]}, allgold {a: [c, w]}."""
    pairs, can, allg = {}, {}, {}
    for rid in round_ids:
        seats = {}
        for r in by_round[rid]:
            seats.setdefault(r["seat"], r)
        for a, r in seats.items():
            g = allg.setdefault(a, [0, 0])
            g[0] += 1
            g[1] += r["err"]
            if rid in canaries:
                c = can.setdefault(a, [0, 0])
                c[0] += 1
                c[1] += r["err"]
        for a, b in combinations(sorted(seats), 2):
            ra, rb = seats[a], seats[b]
            v = pairs.setdefault((a, b), [0, 0, 0])
            v[0] += 1
            differ = stance(ra) != stance(rb)
            assert differ == (ra["err"] != rb["err"]), (rid, a, b)   # binary identity the estimator relies on
            v[1] += int(differ)
            v[2] += ra["err"] * rb["err"]
    return pairs, can, allg


def gold_free(units, pairs, can):
    """Integer estimates exactly as the contract computes them. units: sorted addresses."""
    idx = {a: i for i, a in enumerate(units)}
    p = {(idx[a], idx[b]): (v[0], v[1]) for (a, b), v in pairs.items() if a in idx and b in idx}
    c = {idx[a]: (v[0], v[1]) for a, v in can.items() if a in idx}
    e, phi, e0, p0 = core.estimates(list(range(len(units))), p, c)
    return e, phi, e0, p0


def gold(units, pairs, allg, k_e=core.K_E, k_phi=core.K_PHI):
    """Float estimates from labels everywhere (both-wrong counted). Same shrinkage constants."""
    idx = {a: i for i, a in enumerate(units)}
    c_tot = sum(v[0] for v in allg.values())
    w_tot = sum(v[1] for v in allg.values())
    e0 = w_tot / c_tot
    e = {}
    for a in units:
        c, w = allg.get(a, (0, 0))
        e[idx[a]] = (w + k_e * e0) / (c + k_e)
    raw = {}
    for i in range(len(units)):
        for j in range(i + 1, len(units)):
            v = pairs.get((units[i], units[j]))
            if not v:
                raw[(i, j)] = (None, 0)
                continue
            n, _, bw = v
            ea, eb = e[i], e[j]
            p11 = min(max(bw / n, max(0.0, ea + eb - 1)), min(ea, eb))
            den = math.sqrt(ea * (1 - ea) * eb * (1 - eb))
            raw[(i, j)] = ((p11 - ea * eb) / den if den else 0.0, n)
    tot = sum(n for r, n in raw.values() if r is not None)
    p0 = sum(n * r for r, n in raw.values() if r is not None) / tot if tot else 0.0
    phi = {k: (p0 if r is None else (n * r + k_phi * p0) / (n + k_phi)) for k, (r, n) in raw.items()}
    return e, phi, e0, p0


def raw_gold_phi(pairs, allg, min_n=5):
    """Unshrunk gold phi per pair with n >= min_n (pair key = addresses)."""
    out = {}
    for (a, b), (n, _, bw) in pairs.items():
        if n < min_n:
            continue
        ca, wa = allg[a]
        cb, wb = allg[b]
        ea, eb = wa / ca, wb / cb
        den = math.sqrt(ea * (1 - ea) * eb * (1 - eb))
        if den == 0:
            continue
        out[(a, b)] = (bw / n - ea * eb) / den
    return out


def pooled_icc(by_round, round_ids):
    """Pooled error correlation over all co-seated pairs (the replicate-od-security ICC definition)."""
    n = bw = seats = wrong = pw = 0
    for rid in round_ids:
        s = {}
        for r in by_round[rid]:
            s.setdefault(r["seat"], r["err"])
        seats += len(s)
        wrong += sum(s.values())
        for a, b in combinations(sorted(s), 2):
            n += 1
            bw += s[a] * s[b]
            pw += s[a] + s[b]
    ep = pw / (2 * n) if n else 0.0   # pair-weighted error rate (big rounds weigh more in pairs than in seats)
    icc = (bw / n - ep * ep) / (ep * (1 - ep)) if 0 < ep < 1 else None
    return {"seat_error": wrong / seats, "pair_weighted_error": ep, "pairs": n, "both_wrong": bw,
            "icc": icc, "seats": seats}
