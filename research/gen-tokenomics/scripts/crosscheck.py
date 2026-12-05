#!/usr/bin/env python3
"""Method B: an independent, year-level analytic calculation to check model.py (method A).

Shares no code with model.py. Differences by design:
- issuance for curve C comes from the bytecode execution series (data/epoch_inflation_bytecode.json),
  not from math.exp; flat curves use the per-epoch factor in closed form;
- supply is advanced one year at a time with the solution of dS/dt = Q - k S
  (Q = net issuance after developer burns, k = burned slash rate x staking ratio);
- holder growth uses the integral of reward/stake over the year, with 1/S integrated through the
  log-mean of supply, plus a second-order term for compounding within the year.
Only fixed-base scenarios with curves C, F9, F4 and Z are in scope (PREREGISTRATION.md 5.2).
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(os.path.dirname(HERE), "data")
G0 = 4_200_000_000.0
_series = None


def bytecode_series():
    global _series
    if _series is None:
        j = json.load(open(os.path.join(D, "epoch_inflation_bytecode.json")))
        _series = [int(v) / 1e18 for v in j["values"]]
    return _series


def epoch_issuance(curve, e, m):
    if curve == "C":
        return m * bytecode_series()[e]
    if curve == "Z":
        return 0.0
    r = {"F9": 0.09, "F4": 0.04}[curve]
    return m * G0 * math.expm1(math.log1p(r) / 360.0)


def annual(p):
    E, sig, om, m, kap = p["E"], p["sigma"], p["omega"], p["m"], p["kappa"]
    s_self = p["n_idle"] * p["idle_self"] + p["n_fraud"] * p["fraud_self"]      # per year
    s_del = p["n_idle"] * p["idle_del"] + p["n_fraud"] * p["fraud_del"]
    k = (1 - p["caller"]) * (om * s_self + (1 - om) * s_del) * sig            # burn per unit supply per year
    S, d, o = G0, 1.0, 1.0
    rows = []
    for y in range(p["years"]):
        Phi = p["phi0"] * G0 * (1 + p["g"]) ** y
        Ie = [epoch_issuance(p["curve"], y * E + i, m) for i in range(E)]
        I = sum(Ie)
        dev_burn = sum(max(0.0, p["s_dev"] * x - p["f_dev"] * kap * Phi / E) for x in Ie)
        Q = I - dev_burn
        S1 = S + Q if k == 0 else S * math.exp(-k) + Q * (1 - math.exp(-k)) / k
        lrec = (math.log(S1 / S) / (S1 - S)) if abs(S1 - S) > 1e-9 * S else 1.0 / S
        Xd = (p["s_stake"] * I + p["f_stake"] * Phi) / sig * lrec - s_del
        Xo = Xd + s_del + p["s_ops"] * I / (om * sig) * lrec - s_self
        gd = math.exp(Xd - 0.5 * Xd * Xd / E) - 1
        go = math.exp(Xo - 0.5 * Xo * Xo / E) - 1
        gamma = S1 / S - 1
        rows.append(dict(year=y + 1, S_end=S1, issuance=I, dev_burn=dev_burn, supply_growth=gamma,
                         delegator_nominal=gd, owner_nominal=go,
                         delegator_real=(1 + gd) / (1 + gamma) - 1, nonstaker_dilution=1 / (1 + gamma) - 1))
        S, d, o = S1, d * (1 + gd), o * (1 + go)
    return rows
