#!/usr/bin/env python3
"""Run the pre-registered benchmark (prereg.json) and write results.json, cells.csv,
curves.csv, RESULTS.md and run_log.txt. numpy + scipy; offline; deterministic."""
import csv
import json
import math
import sys
import time

import numpy as np
from scipy import stats

import fpb

T0 = time.time()
LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    LOG.append(s)
    print(s, flush=True)


def fmt(x):
    if x is None:
        return "n/a"
    if isinstance(x, float) and (math.isinf(x) or math.isnan(x)):
        return str(x)
    return f"{x:.4g}"


SNAPSHOT = sys.argv[1] if len(sys.argv) > 1 else "data/inputs/validators_block811932.csv"
pools = fpb.load_pools(SNAPSHOT)
log("snapshot:", SNAPSHOT)
for k, p in pools.items():
    log(f"pool {k}: N={p['N']} alpha={p['alpha']:.6f} design={p['design']} role={p['role']}")

# ---------------------------------------------------------------- G0: Remark C.7 table
C7_PRINTED = {95: (1.000, 1.000, 1.000), 383: (0.981, 0.981, 0.981), 767: (0.791, 0.791, 0.791), 1535: (0.007, 0.045, 0.453)}
g0 = []
for n, row in C7_PRINTED.items():
    for a, printed in zip((0.9, 0.5, 0.1), row):
        d = min(1.0, fpb.c6_opt(n, 1543, a, 1.0, 0.10))
        d_alt = min(1.0, fpb.c6_opt(n, 1543, a, 1.0, 0.10, alt=True))
        g0.append(dict(n=n, alpha=a, printed=printed, derived=d, ok=abs(d - printed) <= 0.0005,
                       derived_alt=d_alt, ok_alt=abs(d_alt - printed) <= 0.0005))
G0 = all(r["ok"] for r in g0)
log("G0 Remark C.7:", "PASS" if G0 else "FAIL", f"{sum(r['ok'] for r in g0)}/12", [(r["n"], r["alpha"], r["printed"], round(r["derived"], 4)) for r in g0])
log("   C6alt (AMENDMENT-1, post hoc):", f"{sum(r['ok_alt'] for r in g0)}/12", [round(r["derived_alt"], 4) for r in g0])

# ---------------------------------------------------------------- G3: brute force sub-pool
br = pools["BR"]
sub_idx = [0, 5, 10, 15, 20, 25, 30, 35, br["N"] - 1]
sub_w = [br["w"][i] for i in sub_idx]
g3 = []
for shape in fpb.SHAPES:
    pf = fpb.profile(shape, 0.7, len(sub_w))
    pe = fpb.profile(shape, 0.7, len(sub_w), exact=True)
    e, info = fpb.exact_ppswor_all(sub_w, pf)
    for n in (1, 3, 5, 7):
        bf = fpb.brute_ppswor_fraction([fpb.Fraction(x) for x in sub_w], pe, n)
        g3.append(dict(shape=shape, n=n, quad=e[n], brute=float(bf), absdiff=abs(e[n] - float(bf))))
G3 = all(r["absdiff"] <= 1e-12 for r in g3)
log("G3 brute force:", "PASS" if G3 else "FAIL", "max |diff| =", max(r["absdiff"] for r in g3))

# ---------------------------------------------------------------- main grid
cells, curves, conv = [], [], []
mc_store = {}
for pk, pool in pools.items():
    N, w, alpha = pool["N"], pool["w"], pool["alpha"]
    pi = fpb.inclusion_probs(w) if pool["design"] == "ppswor" else None
    if pi is not None:
        log(f"  {pk}: sum pi_i(n) - n max |.| = {np.max(np.abs(pi.sum(axis=0) - np.arange(N + 1))):.2e}")
    for pbar in fpb.MEANS:
        for shape in fpb.SHAPES:
            p = fpb.profile(shape, pbar, N)
            pa = np.array(p)
            Delta = float(pa.max() - pa.min())
            if Delta < 1e-12:
                Delta = 0.0
            gamma = float(pa.mean()) - 0.5
            if pool["design"] == "uniform":
                ex = fpb.exact_uniform_all(p)
                info = dict(converged=True, max_abs_diff=0.0, mass_err=0.0)
                ex_unif = ex
            else:
                ex, info = fpb.exact_ppswor_all(w, p)
                ex_unif = fpb.exact_uniform_all(p)
            conv.append(dict(pool=pk, pbar=pbar, shape=shape, **{k: v for k, v in info.items() if k != "n"}))
            mc = fpb.monte_carlo(w, p, seed=fpb.SEED)
            mc_store[(pk, pbar, shape)] = mc
            for n in range(3, N, 2):
                gw = float(pi[:, n] @ pa) / n - 0.5 if pi is not None else gamma
                b = dict(
                    C4opt=fpb.c4_opt(n, N, gamma),
                    C4coarse=fpb.c4_coarse(n, gamma),
                    C6opt=fpb.c6_opt(n, N, alpha, Delta, gw) if pool["design"] == "ppswor" else None,
                    C6alt=fpb.c6_opt(n, N, alpha, Delta, gw, alt=True) if pool["design"] == "ppswor" else None,
                    NU=fpb.nu_bound(n, N, alpha, gamma) if pool["design"] == "ppswor" else None,
                )
                row = dict(pool=pk, role=pool["role"], design=pool["design"], N=N, alpha=alpha, pbar=pbar, shape=shape,
                           n=n, ladder=n in fpb.LADDER, Delta=Delta, gamma=gamma, gamma_w=gw,
                           exact=float(ex[n]), exact_uniform=float(ex_unif[n]),
                           mc_err=int(mc[n]), mc_draws=fpb.DRAWS)
                for name, raw in b.items():
                    row[name + "_raw"] = raw
                    row[name] = None if raw is None else min(1.0, raw)
                    row[name + "_ratio_raw"] = None if raw is None else raw / row["exact"]
                curves.append(row)
                if row["ladder"]:
                    cells.append(row)
            log(f"  {pk} pbar={pbar} {shape:5s} Delta={Delta:.3f} conv={info['converged']} "
                f"n=5 exact={ex[5]:.4g} n={max(x for x in fpb.LADDER if x < N)} exact={ex[max(x for x in fpb.LADDER if x < N)]:.4g}  t={time.time()-T0:.0f}s")

# ---------------------------------------------------------------- G1: Monte Carlo
primary = [c for c in cells if c["role"] == "primary"]
K = len(primary)
z95 = stats.norm.ppf(0.975)
zb = stats.norm.ppf(1 - 0.025 / K)
miss95, missb = [], []
for c in cells:
    lo, hi = fpb.wilson(c["mc_err"], c["mc_draws"], z95)
    lob, hib = fpb.wilson(c["mc_err"], c["mc_draws"], zb)
    c["mc_rate"] = c["mc_err"] / c["mc_draws"]
    c["mc_lo95"], c["mc_hi95"] = lo, hi
    c["mc_in95"] = lo <= c["exact"] <= hi
    c["mc_inbonf"] = lob <= c["exact"] <= hib
    if c["role"] == "primary":
        if not c["mc_in95"]:
            miss95.append(c)
        if not c["mc_inbonf"]:
            missb.append(c)
allowed = int(stats.binom.ppf(0.99, K, 0.05))
G1 = len(miss95) <= allowed and not missb
log(f"G1 Monte Carlo: K={K} outside 95%: {len(miss95)} (allowed {allowed}); outside Bonferroni (z={zb:.3f}): {len(missb)} ->",
    "PASS" if G1 else "FAIL")
sec = [c for c in cells if c["role"] == "secondary"]
log(f"   secondary CA: outside 95% {sum(not c['mc_in95'] for c in sec)}/{len(sec)}, outside Bonferroni {sum(not c['mc_inbonf'] for c in sec)}")

# ---------------------------------------------------------------- G2: bounds >= exact
THEOREM = {"uniform": ("C4opt", "C4coarse"), "ppswor": ("C6opt", "C6alt", "NU")}
viol, transfer_fail = [], []
for c in curves:
    for b in THEOREM[c["design"]]:
        raw = c[b + "_raw"]
        if raw is not None and raw < c["exact"] * (1 - 1e-9):
            viol.append(dict(pool=c["pool"], pbar=c["pbar"], shape=c["shape"], n=c["n"], bound=b, value=raw, exact=c["exact"]))
    if c["design"] == "ppswor":
        for b in ("C4opt", "C4coarse"):
            raw = c[b + "_raw"]
            if raw < c["exact"] * (1 - 1e-9):
                transfer_fail.append(dict(pool=c["pool"], pbar=c["pbar"], shape=c["shape"], n=c["n"], ladder=c["ladder"],
                                          bound=b, value=raw, exact=c["exact"], ratio=raw / c["exact"]))
G2 = not viol
log(f"G2 theorem bounds >= exact on all {len(curves)} (pool, profile, odd n) rows:", "PASS" if G2 else f"FAIL ({len(viol)})")
log(f"   uniform reference C.4 below exact on weighted pools: {len(transfer_fail)} rows "
    f"({sum(1 for r in transfer_fail if r['ladder'])} on ladder sizes)")

# ---------------------------------------------------------------- hypotheses
h1_cells = [c for c in cells if c["pool"] == "CG" and c["n"] >= 23]
H1 = all(c["C4opt_ratio_raw"] <= 10 for c in h1_cells)
h1r = [c["C4opt_ratio_raw"] for c in h1_cells]
log(f"H1 (CG, n>=23, C4opt within 10x): {'HOLDS' if H1 else 'DOES NOT HOLD'}; {sum(r <= 10 for r in h1r)}/{len(h1r)} cells; "
    f"ratio min {min(h1r):.3g} median {np.median(h1r):.3g} max {max(h1r):.3g}")
h2_all = [c for c in cells if c["pool"] == "BR" and c["n"] <= 13]
h2_app = [c for c in h2_all if c["C6opt"] is not None]
H2 = all(c["C6opt"] >= 1 for c in h2_app)
H2_alt = all(c["C6alt"] >= 1 for c in h2_app)
log(f"H2 (BR, n<=13, C6opt vacuous): {'HOLDS' if H2 else 'DOES NOT HOLD'}; vacuous {sum(c['C6opt'] >= 1 for c in h2_app)}/{len(h2_app)} applicable; "
    f"not applicable (gamma_w<=0): {len(h2_all) - len(h2_app)}")

# ---------------------------------------------------------------- scores and ratios
score, ratios = {}, {}
for pk in pools:
    pc = [c for c in cells if c["pool"] == pk]
    for b in ("C4opt", "C4coarse", "C6opt", "C6alt", "NU"):
        app = [c for c in pc if c[b] is not None]
        if not app:
            continue
        inf = sum(c[b] < 0.5 for c in app)
        score[f"{pk}:{b}"] = dict(informative=inf, cells=len(app), share=inf / len(app),
                                  theorem=b in THEOREM[pools[pk]["design"]])
        rr = [c[b + "_ratio_raw"] for c in app]
        ratios[f"{pk}:{b}"] = dict(min=min(rr), median=float(np.median(rr)), max=max(rr))
for k, v in score.items():
    log(f"score {k:12s} informative {v['informative']:3d}/{v['cells']:3d} = {v['share']:.3f}  ratio_raw min {ratios[k]['min']:.3g} "
        f"median {ratios[k]['median']:.3g} max {ratios[k]['max']:.3g}{'' if v['theorem'] else '   (reference only, not a theorem here)'}")

# ---------------------------------------------------------------- sizing penalty (secondary)
sizing = []
for pk in pools:
    for pbar in fpb.MEANS:
        for shape in fpb.SHAPES:
            rows = [c for c in curves if c["pool"] == pk and c["pbar"] == pbar and c["shape"] == shape]
            for delta in (0.10, 0.01):
                def first(key):
                    for c in rows:
                        v = c[key]
                        if v is not None and v <= delta:
                            return c["n"]
                    return None
                d = dict(pool=pk, pbar=pbar, shape=shape, delta=delta, exact=first("exact"))
                for b in ("C4opt", "C4coarse", "C6opt", "C6alt", "NU"):
                    d[b] = first(b)
                sizing.append(d)

# uniform vs PPSWOR on CS
cs_gap = [abs(c["exact"] - c["exact_uniform"]) / c["exact_uniform"] for c in cells if c["pool"] == "CS"]
log(f"CS exact PPSWOR vs uniform design: max relative difference {max(cs_gap):.3%} over {len(cs_gap)} cells")

# ---------------------------------------------------------------- write
with open("data/cells.csv", "w", newline="") as f:
    keys = list(cells[0].keys())
    wr = csv.DictWriter(f, fieldnames=keys)
    wr.writeheader()
    for c in cells:
        wr.writerow({k: ("" if c[k] is None else (repr(c[k]) if isinstance(c[k], float) else c[k])) for k in keys})
with open("data/curves.csv", "w", newline="") as f:
    keys = [k for k in curves[0].keys() if not k.startswith("mc_")]
    wr = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
    wr.writeheader()
    for c in curves:
        wr.writerow({k: ("" if c[k] is None else (repr(c[k]) if isinstance(c[k], float) else c[k])) for k in keys})
with open("data/sizing.csv", "w", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(sizing[0].keys()))
    wr.writeheader()
    for d in sizing:
        wr.writerow({k: ("" if v is None else v) for k, v in d.items()})

pool_meta = {k: dict(N=p["N"], alpha=p["alpha"], design=p["design"], role=p["role"],
                     w_min=min(p["w"]), w_max=max(p["w"])) for k, p in pools.items()}
res = dict(
    pools=pool_meta,
    gates=dict(G0=dict(passed=G0, rows=g0), G1=dict(passed=G1, K=K, outside95=len(miss95), allowed=allowed,
                                                    outside_bonferroni=len(missb), z_bonferroni=zb,
                                                    misses=[dict(pool=c["pool"], pbar=c["pbar"], shape=c["shape"], n=c["n"],
                                                                 exact=c["exact"], mc=c["mc_rate"]) for c in miss95]),
               G2=dict(passed=G2, violations=viol), G3=dict(passed=G3, max_absdiff=max(r["absdiff"] for r in g3), subpool=sub_idx)),
    hypotheses=dict(
        H1=dict(holds=H1, cells=len(h1r), within=sum(r <= 10 for r in h1r), ratio_min=min(h1r), ratio_median=float(np.median(h1r)),
                ratio_max=max(h1r), worst=max(h1_cells, key=lambda c: c["C4opt_ratio_raw"])["shape"] + "@" +
                str(max(h1_cells, key=lambda c: c["C4opt_ratio_raw"])["pbar"]) + ",n=" + str(max(h1_cells, key=lambda c: c["C4opt_ratio_raw"])["n"])),
        H2=dict(holds=H2, applicable=len(h2_app), vacuous=sum(c["C6opt"] >= 1 for c in h2_app),
                not_applicable=len(h2_all) - len(h2_app), min_bound=min(c["C6opt"] for c in h2_app) if h2_app else None,
                holds_under_C6alt=H2_alt)),
    score=score, ratios=ratios,
    transfer_failures_uniform_reference=transfer_fail,
    cs_uniform_vs_ppswor_max_rel=max(cs_gap),
    convergence=dict(all_converged=all(c["converged"] for c in conv), max_mass_err=max(c["mass_err"] for c in conv)),
    runtime_s=round(time.time() - T0, 1),
)
json.dump(res, open("results.json", "w"), indent=1, default=float)
open("run_log.txt", "w").write("\n".join(LOG) + "\n")
log(f"done in {time.time()-T0:.0f}s")
