"""Full sweep (PREREG sections 4, 5, 7, 8, 9). Requires results/calibration.json to have passed."""
import json
import os
import sys
import time
from math import ceil

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model as m  # noqa: E402

R = m.ROOT
cal = json.load(open(os.path.join(R, "results/calibration.json")))
if not cal["passed"]:
    sys.exit("calibration gate failed: no results reported")

M_TYPES, NBOOT, GAMES = 10000, 200, 20000
KS = list(range(1, 11))
P0 = m.primary()
t0 = time.time()


def jdump(obj, name):
    json.dump(obj, open(os.path.join(R, "results", name), "w"), indent=1,
              default=lambda o: o.item() if hasattr(o, "item") else str(o))


def cell(prm, B, k, key, boot=False, play=False, extra=False):
    rng = np.random.default_rng(m.cell_seed(key))
    q, V, K = m.draw_types(rng, M_TYPES, prm)
    v, s, feas = m.payoffs(q, V, K, B, prm)
    roots = m.equilibria(v, s, feas, prm["g"], k)
    p = min(roots)
    race = m.race_outcomes(p, k, prm["g"], prm["mu"])
    hi = m.race_outcomes(max(roots), k, prm["g"], prm["mu"])
    sl = m.slots_myopic(v, s, feas, prm["g"], k)
    sl["corrections"] = (1 - sl["missed"]) * prm["mu"]
    res = dict(B=B, k=k, n_equilibria=len(roots), roots=roots, race=race,
               race_maxroot=dict(missed=hi["missed"], redundant=hi["redundant"]),
               slots=sl, priced_out=float(np.mean(~feas)),
               priced_out_exact=m.priced_out_exact(B, prm["cap"], prm["wgen"], prm["phi"]),
               allpay_rent=m.allpay_rent(s, feas))
    if extra:
        res["slots_wait"] = m.slots_wait(v, s, feas, prm["g"], k)
        res["slots_F"] = {F: m.slots_myopic(v, s, feas, prm["g"], k, F)["missed"]
                          for F in (0, 1, 2, k - 1)}
        res["slots_wait_F"] = {F: m.slots_wait(v, s, feas, prm["g"], k, F)["missed"]
                               for F in (0, 1, 2, k - 1)}
        # exploratory pooled-bond arm: P(sum of k capitals >= (1+phi)B)
        Kp = m.draw_capital(rng, 20000 * k, prm["cap"], prm["wgen"]).reshape(20000, k)
        res["pooled_feasible"] = float(np.mean(Kp.sum(1) >= (1 + prm["phi"]) * B))
        res["any_single_feasible"] = float(np.mean((Kp >= (1 + prm["phi"]) * B).any(1)))
    if boot:
        bm, br, bs, bd = [], [], [], []
        for b in range(NBOOT):
            idx = rng.integers(0, M_TYPES, M_TYPES)
            vb, sb, fb = v[idx], s[idx], feas[idx]
            pb = m.equilibrium_near(vb, sb, fb, prm["g"], k, p)
            rb = m.race_outcomes(pb, k, prm["g"], prm["mu"])
            sm = m.slots_myopic(vb, sb, fb, prm["g"], k)
            bm.append(rb["missed"]); br.append(rb["redundant"]); bs.append(sm["missed"])
            bd.append(sm["missed"] - rb["missed"])
        pc = lambda a, x: float(np.percentile(a, x))  # noqa: E731
        res["boot"] = dict(
            missed_R=[pc(bm, 1), pc(bm, 2.5), pc(bm, 97.5), pc(bm, 99)],
            redundant_R=[pc(br, 1), pc(br, 2.5), pc(br, 97.5), pc(br, 99)],
            missed_S=[pc(bs, 1), pc(bs, 2.5), pc(bs, 97.5), pc(bs, 99)],
            diff_S_minus_R=[pc(bd, 1), pc(bd, 2.5), pc(bd, 97.5), pc(bd, 99)],
            redundant_R_zero_share=float(np.mean(np.array(br) <= 0)))
    if play:
        # A: as pre-registered (fresh population types; includes type-sample error)
        mp, rp = m.direct_play(rng, prm, B, k, p, GAMES)
        se_m = np.sqrt(max(race["missed"] * (1 - race["missed"]), 1e-12) / GAMES)
        # B: agents drawn from the cell's own type sample (closed form given the strategy)
        mb, rb, share = m.direct_play_sample(rng, v, s, feas, prm["g"], k, p, GAMES)
        res["play"] = dict(missed=mp, redundant=rp, se_missed=float(se_m),
                           sample_missed=mb, sample_redundant=rb, sample_submit_share=share,
                           in_boot99=bool(res["boot"]["missed_R"][0] - 1e-12 <= mp <=
                                          res["boot"]["missed_R"][3] + 1e-12))
    return res


# ---------------- primary grid ----------------
primary = []
for B in m.RUNGS:
    for k in KS:
        primary.append(cell(P0, B, k, f"primary|{B}|{k}", boot=True, play=True, extra=True))
print("primary done", round(time.time() - t0), "s", flush=True)

# direct-play consistency: 99.9% intervals; redundant via variance bound from Bin(k, p)
Z999 = 3.290526731491926
ok = okB = okBoot = 0
for c in primary:
    p, k = c["race"]["p"], c["k"]
    se_r = np.sqrt(max(k * p * (1 - p), 1e-12) / GAMES) + 1e-12  # sd(max(n-1,0)) <= sd(n)
    in_m = abs(c["play"]["missed"] - c["race"]["missed"]) <= Z999 * c["play"]["se_missed"] + 1e-9
    in_r = abs(c["play"]["redundant"] - c["race"]["redundant"]) <= Z999 * se_r + 1e-9
    c["play"]["in999"] = bool(in_m and in_r)
    ok += c["play"]["in999"]
    # B: the strategy's own submit share equals p up to the fixed-point step (<= 1/M)
    pS = c["play"]["sample_submit_share"]
    mS, rS = (1 - pS) ** k, k * pS - (1 - (1 - pS) ** k)
    se_mB = np.sqrt(max(mS * (1 - mS), 1e-12) / GAMES)
    se_rB = np.sqrt(max(k * pS * (1 - pS), 1e-12) / GAMES) + 1e-12
    c["play"]["sample_in999"] = bool(abs(c["play"]["sample_missed"] - mS) <= Z999 * se_mB + 1e-9 and
                                     abs(c["play"]["sample_redundant"] - rS) <= Z999 * se_rB + 1e-9 and
                                     abs(pS - p) <= 1.0 / M_TYPES + 1e-9)
    okB += c["play"]["sample_in999"]
    okBoot += c["play"]["in_boot99"]
play_share = ok / len(primary)
play_share_B = okB / len(primary)
play_share_boot = okBoot / len(primary)
jdump(dict(params=P0, M=M_TYPES, nboot=NBOOT, games=GAMES, cells=primary,
           direct_play_in999_share=play_share, direct_play_sample_in999_share=play_share_B,
           direct_play_fresh_in_boot98_share=play_share_boot), "primary.json")

# ---------------- hypotheses ----------------
by = {(c["B"], c["k"]): c for c in primary}
h1_cells = {k: by[(7, k)]["boot"]["missed_R"][0] for k in range(3, 11)}
H1 = dict(test="1st percentile of missed rate >= 0.10 at 7W for every k in 3..10",
          lower1=h1_cells, point={k: by[(7, k)]["race"]["missed"] for k in range(3, 11)},
          held=all(x >= 0.10 for x in h1_cells.values()))

h2 = {"LN": m.priced_out_exact(385, "LN")}
frontier = {}
for cap in ("CG", "CS", "BS"):
    h2[cap] = {w: m.priced_out_exact(385, cap, w) for w in (1, 10, 100, 1000)}
    gen = np.sort(np.full(42, 42000.0) if cap == "CG" else m.stakes(
        "clarke" if cap == "CS" else "bradbury"))
    n = len(gen)
    frontier[cap] = {}
    for B in m.RUNGS:
        row = {}
        for share in (0.25, 0.5):
            j = ceil(share * n) - 1  # need j+1 values strictly below n'W
            row[str(share)] = float(gen[j] / B)  # priced-out share >= share once W > this
        frontier[cap][B] = row
H2 = dict(test="priced-out share at 385W >= 0.25 (primary: LN, exact)", values=h2,
          held=h2["LN"] >= 0.25, frontier_W_in_GEN=frontier)

h3 = []
for c in primary:
    if c["k"] < 2:
        continue
    red_R = c["race"]["redundant"]
    cut_ok = True if red_R <= 1e-15 else (red_R - 0.0) / red_R >= 0.5
    diff99 = c["boot"]["diff_S_minus_R"][3]
    h3.append(dict(B=c["B"], k=c["k"], redundant_R=red_R, cut_ok=cut_ok,
                   redundant_R_zero=red_R <= 1e-15, diff_99=diff99, noninf_ok=diff99 <= 0.005))
H3 = dict(test="slots cut redundant >= 50% and 99th pct of (missed_S - missed_R) <= 0.005, all k>=2, all rungs",
          cells=h3, n_cells=len(h3), cut_fail=sum(not x["cut_ok"] for x in h3),
          noninf_fail=sum(not x["noninf_ok"] for x in h3),
          redundant_R_zero_cells=sum(x["redundant_R_zero"] for x in h3),
          held=all(x["cut_ok"] and x["noninf_ok"] for x in h3))
jdump(dict(H1=H1, H2=H2, H3=H3, direct_play_in999_share=play_share,
           direct_play_gate_as_preregistered=play_share >= 0.99,
           direct_play_sample_in999_share=play_share_B,
           direct_play_sample_gate=play_share_B >= 0.99,
           direct_play_fresh_in_boot98_share=play_share_boot), "hypotheses.json")
print("H1", H1["held"], "H2", H2["held"], "H3", H3["held"], "play", play_share, play_share_B, play_share_boot, flush=True)

# ---------------- negative controls ----------------
nc = {}
nc["NC1_k1_redundant_max_abs"] = max(abs(by[(B, 1)]["race"]["redundant"]) for B in m.RUNGS)
nc["NC1_k1_redundant_zero"] = nc["NC1_k1_redundant_max_abs"] < 1e-12
pr = dict(P0, g=0.0, cap="INF", mu=0.9, kappa=1e6, zeta=1.5)  # q ~ 0.9 -> s > 0 everywhere
nc2 = [cell(pr, B, k, f"nc2|{B}|{k}") for B in (7, 385) for k in (2, 5, 10)]
nc["NC2_full_entry_missed_zero"] = all(c["race"]["missed"] == 0 and c["race"]["p"] == 1 for c in nc2)
inf = [cell(dict(P0, cap="INF"), B, 5, f"nc3i|{B}") for B in m.RUNGS]
zero = [cell(dict(P0, cap="ZERO"), B, 5, f"nc3z|{B}") for B in m.RUNGS]
nc["NC3_inf_capital_priced_out_zero"] = all(c["priced_out"] == 0 for c in inf)
nc["NC3_zero_capital_priced_out_one_missed_one"] = all(
    c["priced_out"] == 1 and c["race"]["missed"] == 1 and c["slots"]["missed"] == 1 for c in zero)
plac = [cell(P0, 7, 5, f"placebo|{B}") for B in m.RUNGS]  # same seed key per label differs
plac_same = [cell(P0, 7, 5, "placebo|fixed") for _ in m.RUNGS]
nc["NC4_placebo_flat"] = (len({round(c["priced_out_exact"], 12) for c in plac}) == 1 and
                          len({round(c["race"]["missed"], 12) for c in plac_same}) == 1 and
                          max(c["race"]["missed"] for c in plac) - min(c["race"]["missed"] for c in plac) < 0.02)
nc5 = []
for B in (7, 97, 769):
    for k in (2, 5, 10):
        rng = np.random.default_rng(m.cell_seed(f"nc5|{B}|{k}"))
        q, V, K = m.draw_types(rng, M_TYPES, P0)
        v, s, feas = m.payoffs(q, V, K, B, P0)
        nc5.append(abs(m.slots_myopic(v, s, feas, P0["g"], k, F=0)["missed"] -
                       m.race_outcomes(m.equilibria(v, s, feas, P0["g"], 1)[0], 1, P0["g"], P0["mu"])["missed"]))
nc["NC5_slots_F0_equals_k1"] = max(nc5) < 1e-12
nc["all_passed"] = all(v for x, v in nc.items() if isinstance(v, (bool, np.bool_)))
jdump(nc, "negative_controls.json")
print("NC", nc, flush=True)

# ---------------- sensitivity (one at a time) ----------------
variants = [("mu", x) for x in (0.3, 0.5, 0.8)] + [("zeta", 0.5)] + \
    [("kappa", x) for x in (2.0, 50.0)] + [("g", x) for x in (0.01, 1.0)] + \
    [("vmed", x) for x in (0.0, 100.0)] + [("lam", x) for x in (0.05, 0.2)] + [("phi", 5.75)]
caps = [("cap", c, w) for c in ("CG", "CS", "BS") for w in (1, 10, 100, 1000)]
sens = []
for name, val in variants:
    prm = dict(P0, **{name: val})
    for B in m.RUNGS:
        for k in KS:
            c = cell(prm, B, k, f"sens|{name}|{val}|{B}|{k}")
            sens.append(dict(param=name, value=val, B=B, k=k, missed_R=c["race"]["missed"],
                             redundant_R=c["race"]["redundant"], missed_S=c["slots"]["missed"],
                             priced_out=c["priced_out"], n_eq=c["n_equilibria"],
                             p=c["race"]["p"], rent=c["allpay_rent"]))
for _, cap, w in caps:
    prm = dict(P0, cap=cap, wgen=float(w))
    for B in m.RUNGS:
        for k in KS:
            c = cell(prm, B, k, f"sens|cap|{cap}|{w}|{B}|{k}")
            sens.append(dict(param="cap", value=f"{cap}@W={w}GEN", B=B, k=k,
                             missed_R=c["race"]["missed"], redundant_R=c["race"]["redundant"],
                             missed_S=c["slots"]["missed"], priced_out=c["priced_out"],
                             n_eq=c["n_equilibria"], p=c["race"]["p"], rent=c["allpay_rent"]))
    print("sens", cap, w, round(time.time() - t0), "s", flush=True)
jdump(sens, "sensitivity.json")
print("done", round(time.time() - t0), "s")
