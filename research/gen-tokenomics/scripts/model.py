#!/usr/bin/env python3
"""Epoch-level yield and dilution model for GEN holders (method A). Standard library only.

The equations are frozen in PREREGISTRATION.md section 4. Every parameter has a label in
PARAM_SOURCES saying where its default comes from, or "assumption".

Nothing here is a price model. All amounts are in GEN; fee volume is a fraction of the 4.2B
genesis supply per year. Not financial advice.
"""
import math

GENESIS = 4.2e9          # INFLATION_BASE (bytecode) = guide's 4.2B genesis supply
CONTRACT_YEAR = 360      # per-epoch conversion constant in epochInflation: ln(1+r) * (1/360)

DEFAULTS = {
    "curve": "C",        # issuance shape, see rate()
    "E": 365,            # epochs per calendar year
    "years": 10,
    "sigma": 0.6,        # staked share of supply
    "omega": 0.3,        # validator self-stake share of all stake
    "phi0": 0.001,       # year-1 fee volume / genesis supply
    "g": 0.0,            # annual fee growth
    "n_idle": 0.0,       # idleness slashes per validator per year
    "n_fraud": 0.0,      # deterministic-violation (leader) slashes per validator per year
    "m": 1.0,            # delivered share of the curve (reduction factor 1/m)
    "base": "fixed",     # issuance base: fixed 4.2B (contract) or current supply
    "kappa": 1.0,        # share of time-unit fees going to contracts linked to a Developer NFT
    "s_stake": 0.75, "s_ops": 0.15, "s_dev": 0.10, "s_dao_infl": 0.0,
    "f_stake": 0.85, "f_dev": 0.10, "f_dao": 0.05,
    "idle_self": 0.008, "idle_del": 0.002,
    "fraud_self": 0.04, "fraud_del": 0.01,
    "caller": 0.01,
}

PARAM_SOURCES = {
    "curve": "C = bytecode constants INFLATION_INITIAL/FINAL/MID/STEEPNESS (data/clarke_constants.json); other shapes = assumption (sweep)",
    "E": "365 = Clarke README:63 '1 day' epochs (C4); docs D25 says 'at least 1 day', so fewer per year is possible (sweep)",
    "years": "assumption (backlog item 52: 10 years)",
    "sigma": "assumption (sweep); no source publishes a staking ratio",
    "omega": "assumption (sweep); no source publishes the self-stake share",
    "phi0": "assumption (sweep); no source publishes fee volume",
    "g": "assumption (sweep)",
    "n_idle": "assumption (sweep); rate per docs D16/D20 and on-chain 0.8%/0.2% (K1 file, stake-economics)",
    "n_fraud": "assumption (sweep); 5% leader per D17/W7/G6, split 80/20 per D20 applied by analogy (assumption)",
    "m": "1 = no reduction (assumption; inflationReductionFactor is storage-backed, value not in any public source); 0.5 in sweep",
    "base": "fixed = bytecode (epochInflation multiplies INFLATION_BASE, not supply); 'supply' = alternative reading of the guide's '9% a year' (sweep)",
    "kappa": "assumption; D27 says developer inflation is paid only up to 1x fees of NFT-linked contracts",
    "s_stake": "D11 / INFLATION_STAKER_BPS 7500", "s_ops": "D12 / INFLATION_VALIDATOR_BPS 1500",
    "s_dev": "D13, D26 / INFLATION_DEVELOPER_BPS 1000", "s_dao_infl": "D14 / INFLATION_DEEPTHOUGHT_BPS 0; G5",
    "f_stake": "D7 (split between owners and delegators pro rata to stake: assumption)",
    "f_dev": "D8", "f_dao": "D9; D10 says storage/receipt/message buckets are outside the split (all fees treated as time-unit fees: assumption)",
    "idle_self": "D16 x D20 (80% of 1%)", "idle_del": "D16 x D20 (20% of 1%)",
    "fraud_self": "D17 x D20 (assumption that 80/20 applies)", "fraud_del": "D17 x D20 (assumption)",
    "caller": "D22 / SLASH_CALLER_INCENTIVE_BPS 100",
}


def rate(curve, t):
    """Annual rate at contract epoch index t (t = epoch + 1, as in epochInflation)."""
    if curve == "C":
        return 0.04 + 0.05 / (1.0 + math.exp(0.003 * (t - 1440.0)))
    if curve == "L4":
        return 0.09 - 0.05 * min(1.0, t / 1440.0)
    if curve == "L8":
        return 0.09 - 0.05 * min(1.0, t / 2880.0)
    if curve == "X2":
        return 0.04 + 0.05 * 2.0 ** (-t / 720.0)
    if curve == "F9":
        return 0.09
    if curve == "F4":
        return 0.04
    if curve == "Z":
        return 0.0
    raise ValueError(curve)


def per_epoch_factor(r):
    return (1.0 + r) ** (1.0 / CONTRACT_YEAR) - 1.0


def simulate(**kw):
    p = dict(DEFAULTS)
    unknown = set(kw) - set(p)
    if unknown:
        raise KeyError(unknown)
    p.update(kw)
    E, sig, om = p["E"], p["sigma"], p["omega"]
    S = GENESIS
    d = o = k = 1.0      # one GEN delegated, one GEN self-staked, one GEN of the whole stake (all compounding)
    sl_self = (p["n_idle"] * p["idle_self"] + p["n_fraud"] * p["fraud_self"]) / E
    sl_del = (p["n_idle"] * p["idle_del"] + p["n_fraud"] * p["fraud_del"]) / E
    years = []
    e = 0
    for y in range(p["years"]):
        fee_y = p["phi0"] * GENESIS * (1.0 + p["g"]) ** y
        F = fee_y / E
        acc = dict(I=0.0, dev_burn=0.0, slash_burn=0.0, caller=0.0, to_pool=0.0, to_ops=0.0,
                   dev_paid_infl=0.0, dev_fees=0.0, dao=0.0, fees=0.0, dao_infl=0.0)
        S0, d0, o0, k0 = S, d, o, k
        for _ in range(E):
            base = GENESIS if p["base"] == "fixed" else S
            I = p["m"] * base * per_epoch_factor(rate(p["curve"], e + 1))
            P = sig * S
            pool = p["s_stake"] * I + p["f_stake"] * F
            ops = p["s_ops"] * I
            dev_fee = p["f_dev"] * F * p["kappa"]
            dev_infl_paid = min(p["s_dev"] * I, dev_fee)
            dev_burn = p["s_dev"] * I - dev_infl_paid
            dao_infl = p["s_dao_infl"] * I
            X = (sl_self * om + sl_del * (1.0 - om)) * P
            if P > 0:
                d *= 1.0 + pool / P - sl_del
                o *= 1.0 + pool / P + (ops / (om * P) if om > 0 else 0.0) - sl_self
                k *= 1.0 + (pool + ops) / P - X / P
            S = S + I - dev_burn - (1.0 - p["caller"]) * X
            acc["I"] += I; acc["dev_burn"] += dev_burn; acc["slash_burn"] += (1.0 - p["caller"]) * X
            acc["caller"] += p["caller"] * X; acc["to_pool"] += pool; acc["to_ops"] += ops
            acc["dev_paid_infl"] += dev_infl_paid; acc["dev_fees"] += dev_fee
            acc["dao"] += p["f_dao"] * F + dao_infl; acc["fees"] += F; acc["dao_infl"] += dao_infl
            e += 1
        gamma = S / S0 - 1.0
        yd, yo = d / d0 - 1.0, o / o0 - 1.0
        stake_avg = k / k0 - 1.0
        years.append(dict(year=y + 1, S_start=S0, S_end=S, supply_growth=gamma,
                          issuance=acc["I"], issuance_pct_genesis=acc["I"] / GENESIS,
                          issuance_pct_supply=acc["I"] / S0,
                          dev_burn=acc["dev_burn"], slash_burn=acc["slash_burn"], caller_incentive=acc["caller"],
                          to_pool=acc["to_pool"], to_ops=acc["to_ops"], dev_paid_infl=acc["dev_paid_infl"],
                          dev_fees=acc["dev_fees"], dao_income=acc["dao"], dao_from_inflation=acc["dao_infl"], fees=acc["fees"],
                          delegator_nominal=yd, owner_nominal=yo, staker_aggregate_nominal=stake_avg,
                          delegator_real=(1 + yd) / (1 + gamma) - 1, owner_real=(1 + yo) / (1 + gamma) - 1,
                          staker_aggregate_real=(1 + stake_avg) / (1 + gamma) - 1,
                          nonstaker_dilution=1 / (1 + gamma) - 1,
                          fee_to_replace_staking_issuance=(p["s_stake"] + p["s_ops"]) / p["f_stake"] * acc["I"] / GENESIS,
                          fee_equal_to_issuance=acc["I"] / GENESIS))
    Sg = S / GENESIS
    summary = dict(params=p, supply_end=S, supply_growth_total=Sg - 1,
                   delegator_wealth=d, owner_wealth=o, staker_aggregate_wealth=k,
                   delegator_real_total=d / Sg - 1, owner_real_total=o / Sg - 1, staker_aggregate_real_total=k / Sg - 1,
                   nonstaker_dilution_total=1 / Sg - 1)
    return dict(summary=summary, years=years)
