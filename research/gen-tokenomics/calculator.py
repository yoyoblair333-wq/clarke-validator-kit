#!/usr/bin/env python3
"""GEN holder calculator: one file, offline, standard library only.

Prints year-by-year supply, issuance, nominal and real yield for a delegator and a validator
owner, and the dilution of a holder who does not stake, under the published Clarke issuance
curve (or another shape) and your own assumptions.

    python3 calculator.py                          # baseline from RESULTS.md
    python3 calculator.py --sigma 0.4 --fees 0.01  # 40% staked, fees 1% of genesis a year
    python3 calculator.py --help

Not financial advice. No prices, no predictions: every output is in GEN or in percent, and is
only as good as the assumptions you pass in. The equations are those of PREREGISTRATION.md
section 4; verify.py checks this file against scripts/model.py.
"""
import argparse
import math

G = 4.2e9  # INFLATION_BASE in the Clarke bytecode; the guide's 4.2B genesis supply


def rate(curve, t):
    if curve == "C":   # Clarke bytecode: 9% -> 4%, logistic, midpoint 1440 epochs, steepness 0.003
        return 0.04 + 0.05 / (1.0 + math.exp(0.003 * (t - 1440.0)))
    return {"L4": lambda: 0.09 - 0.05 * min(1.0, t / 1440.0),
            "L8": lambda: 0.09 - 0.05 * min(1.0, t / 2880.0),
            "X2": lambda: 0.04 + 0.05 * 2.0 ** (-t / 720.0),
            "F9": lambda: 0.09, "F4": lambda: 0.04, "Z": lambda: 0.0}[curve]()


def run(curve="C", E=365, years=10, sigma=0.6, omega=0.3, fees=0.001, growth=0.0, idle=0.0, fraud=0.0,
        m=1.0, base="fixed", kappa=1.0):
    S, d, o = G, 1.0, 1.0
    s_self = (idle * 0.008 + fraud * 0.04) / E
    s_del = (idle * 0.002 + fraud * 0.01) / E
    e, rows = 0, []
    for y in range(years):
        F = fees * G * (1.0 + growth) ** y / E
        S0, d0, o0, I_y = S, d, o, 0.0
        for _ in range(E):
            I = m * (G if base == "fixed" else S) * ((1.0 + rate(curve, e + 1)) ** (1.0 / 360) - 1.0)
            P = sigma * S
            pool = 0.75 * I + 0.85 * F
            burn_dev = 0.10 * I - min(0.10 * I, 0.10 * F * kappa)
            X = (s_self * omega + s_del * (1.0 - omega)) * P
            if P > 0:
                d *= 1.0 + pool / P - s_del
                o *= 1.0 + pool / P + (0.15 * I / (omega * P) if omega > 0 else 0.0) - s_self
            S = S + I - burn_dev - 0.99 * X
            I_y += I
            e += 1
        gam = S / S0 - 1
        rows.append(dict(year=y + 1, supply=S, issuance_pct_genesis=I_y / G, supply_growth=gam,
                         delegator_nominal=d / d0 - 1, delegator_real=(d / d0) / (1 + gam) - 1,
                         owner_nominal=o / o0 - 1, owner_real=(o / o0) / (1 + gam) - 1,
                         nonstaker_dilution=1 / (1 + gam) - 1,
                         fee_to_replace_issuance=0.90 / 0.85 * I_y / G))
    return rows


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--curve", default="C", choices=["C", "L4", "L8", "X2", "F9", "F4", "Z"])
    a.add_argument("--epochs-per-year", type=int, default=365, dest="E")
    a.add_argument("--years", type=int, default=10)
    a.add_argument("--sigma", type=float, default=0.6, help="staked share of supply")
    a.add_argument("--omega", type=float, default=0.3, help="validator self-stake share of all stake")
    a.add_argument("--fees", type=float, default=0.001, help="year-1 fees as a share of 4.2B GEN")
    a.add_argument("--growth", type=float, default=0.0, help="annual fee growth")
    a.add_argument("--idle", type=float, default=0.0, help="idleness slashes per validator per year")
    a.add_argument("--fraud", type=float, default=0.0, help="leader fraud slashes per validator per year")
    a.add_argument("--m", type=float, default=1.0, help="delivered share of the curve (1 = no reduction)")
    a.add_argument("--base", default="fixed", choices=["fixed", "supply"])
    a.add_argument("--kappa", type=float, default=1.0, help="share of fees from Developer-NFT-linked contracts")
    k = vars(a.parse_args())
    rows = run(**k)
    print("Not financial advice. Assumptions:", k)
    print("%4s %14s %8s %8s %9s %9s %9s %9s %9s %9s" % ("year", "supply GEN", "issued", "growth", "deleg.nom", "deleg.real",
                                                        "owner.nom", "owner.real", "dilution", "fee=iss."))
    for r in rows:
        print("%4d %14.0f %7.2f%% %7.2f%% %8.2f%% %8.2f%% %8.2f%% %8.2f%% %8.2f%% %8.2f%%" % (
            r["year"], r["supply"], 100 * r["issuance_pct_genesis"], 100 * r["supply_growth"], 100 * r["delegator_nominal"],
            100 * r["delegator_real"], 100 * r["owner_nominal"], 100 * r["owner_real"], 100 * r["nonstaker_dilution"],
            100 * r["fee_to_replace_issuance"]))


if __name__ == "__main__":
    main()
