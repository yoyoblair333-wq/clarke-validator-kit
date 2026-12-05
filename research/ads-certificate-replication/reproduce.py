#!/usr/bin/env python3
"""Reproduce every pre-registered test of this replication.

    python reproduce.py            full run (about 2-4 minutes on two cores)
    python reproduce.py --quick    200 runs per configuration, no extended run (smoke test only)

Reads prereg.json and refuses to run if its hash changed. Writes data/*.json, data/*.csv(.gz).
"""
import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))
import certificate as ct  # noqa: E402

DATA = os.path.join(HERE, "data")
KIT_RESEARCH = os.path.dirname(HERE)
PAPER_T2 = {  # Table 2 as printed: violations, target certified (%), mean bound
    "baseline_rho0": (0, 0.0000, 0.497),
    "baseline_rho0.9": (0, 0.0285, 0.496),
    "powered_rho0": (0, 0.8375, 0.610),
    "powered_rho0.9": (0, 0.8565, 0.610),
}


def load_prereg():
    p = json.load(open(os.path.join(HERE, "prereg.json")))
    s = json.dumps(p["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    h = hashlib.sha256(s.encode()).hexdigest()
    if h != p["sha256"]:
        sys.exit(f"prereg.json changed after registration: {h} != {p['sha256']}")
    return p["registration"], h


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cp_ci(x, n, level=0.95):
    a = 1 - level
    lo = 0.0 if x == 0 else stats.beta.ppf(a / 2, x, n - x + 1)
    hi = 1.0 if x == n else stats.beta.ppf(1 - a / 2, x + 1, n - x)
    return float(lo), float(hi)


# ----------------------------------------------------------------------------- Monte Carlo

class Design:
    def __init__(self, d):
        self.means = np.array(d["latent_means"])
        self.w = np.array(d["weights"])
        self.tau, self.delta, self.beta = d["tau"], d["delta"], d["beta"]
        self.eta_E, self.eta_G, self.xi_E = d["eta_E"], d["eta_G"], d["xi_E"]
        self.K = d["K_grid"]
        self._tables = {}

    def table(self, M, alpha):
        key = (M, alpha)
        if key not in self._tables:
            self._tables[key] = ct.cert_table(M, alpha, self.K, self.delta, self.tau)[0]
        return self._tables[key]


def run_config(D, rng, A, M, rho, reps, eval_means=None, plugin=False, true_means=None):
    """Return per-run arrays: mass bound (reps x |K|), familywise bound, violation flags."""
    eval_means = D.means if eval_means is None else np.asarray(eval_means)
    true_means = D.means if true_means is None else np.asarray(true_means)
    R_true = ct.known_coverage(true_means, D.w, D.K, D.delta, D.tau)
    nK = len(D.K)
    tab_mass = D.table(M, D.eta_E * D.xi_E)
    tab_fw = D.table(M, D.eta_E / A)
    if plugin:
        c = np.arange(M + 1) / M
        tab_plug = np.stack([ct.cert_from_interval(c, c, K, D.delta, D.tau) for K in D.K], axis=1)
    mass = np.empty((reps, nK))
    fw = np.empty((reps, nK))
    plug = np.empty((reps, nK)) if plugin else None
    kept = []
    for r in range(reps):
        cat, C = ct.sample_counts(rng, eval_means, M, rho, A, D.w)
        mass[r] = ct.mass_bound(tab_mass[C].mean(axis=0), D.xi_E, nK, D.eta_G, A)
        fw[r] = ct.familywise_bound(tab_fw[C].mean(axis=0), nK, D.eta_G, A)
        if plugin:
            plug[r] = tab_plug[C].mean(axis=0)
        if not plugin and ((mass[r] > R_true + 1e-12).any() or (fw[r] > R_true + 1e-12).any()):
            kept.append({"run": r, "A": A, "M": M, "category": cat.tolist(), "count": C.tolist()})
    out = {
        "kept_matrices": kept,
        "R_true": R_true,
        "mass": mass,
        "fw": fw,
        "viol_mass": (mass > R_true + 1e-12).any(axis=1),
        "viol_fw": (fw > R_true + 1e-12).any(axis=1),
    }
    if plugin:
        out["plug"] = plug
        out["viol_plug"] = (plug > R_true + 1e-12).any(axis=1)
    return out


def summarise(D, res, reps):
    i301 = D.K.index(301) if 301 in D.K else len(D.K) - 1
    b = res["mass"][:, i301]
    tgt = 1 - D.beta
    hits = int((b >= tgt - 1e-12).sum())
    any_hits = int((res["mass"] >= tgt - 1e-12).any(axis=1).sum())
    sd = float(b.std(ddof=1)) if reps > 1 else 0.0
    tq = stats.t.ppf(0.975, reps - 1) if reps > 1 else 0.0
    fwb = res["fw"][:, i301]
    return {
        "runs": reps,
        "violations": int(res["viol_mass"].sum()),
        "violation_detail": [
            {"run": int(r), "K": [int(D.K[k]) for k in np.flatnonzero(res["mass"][r] > res["R_true"] + 1e-12)],
             "bound": [round(float(res["mass"][r, k]), 6) for k in np.flatnonzero(res["mass"][r] > res["R_true"] + 1e-12)],
             "true_coverage": [float(res["R_true"][k]) for k in np.flatnonzero(res["mass"][r] > res["R_true"] + 1e-12)]}
            for r in np.flatnonzero(res["viol_mass"])],
        "violation_rate_cp95": cp_ci(int(res["viol_mass"].sum()), reps),
        "target_certified": hits / reps,
        "target_certified_count": hits,
        "target_certified_cp95": cp_ci(hits, reps),
        "target_certified_any_K": any_hits / reps,
        "mean_bound_301": float(b.mean()),
        "mean_bound_301_ci95": (float(b.mean() - tq * sd / math.sqrt(reps)), float(b.mean() + tq * sd / math.sqrt(reps))),
        "bound_301_p05_p95": (float(np.quantile(b, 0.05)), float(np.quantile(b, 0.95))),
        "mean_bound_by_K": dict(zip(map(str, D.K), map(float, res["mass"].mean(axis=0)))),
        "familywise": {
            "violations": int(res["viol_fw"].sum()),
            "violation_detail": [
                {"run": int(r), "K": [int(D.K[k]) for k in np.flatnonzero(res["fw"][r] > res["R_true"] + 1e-12)],
                 "bound": [round(float(res["fw"][r, k]), 6) for k in np.flatnonzero(res["fw"][r] > res["R_true"] + 1e-12)]}
                for r in np.flatnonzero(res["viol_fw"])],
            "target_certified": float((fwb >= tgt - 1e-12).mean()),
            "mean_bound_301": float(fwb.mean()),
        },
    }


# ----------------------------------------------------------------------------- real data

def load_jury(path):
    cols = defaultdict(lambda: [0, 0])  # item -> [yes, total]
    fam = {}
    for line in open(path):
        r = json.loads(line)
        if r.get("arm") != "jury" or r.get("role") not in ("leader", "validator"):
            continue
        if r.get("answer") not in ("yes", "no"):
            continue
        c = cols[r["item"]]
        c[0] += r["answer"] == "yes"
        c[1] += 1
        fam[r["item"]] = r["type"]
    return cols, fam


def load_noise(path):
    cols = defaultdict(lambda: [0, 0])
    fam = {}
    for r in csv.DictReader(open(path, newline="")):
        if r["arm"] != "main" or r["vote"] not in ("agree", "disagree"):
            continue
        c = cols[r["pid"]]
        c[0] += r["vote"] == "agree"
        c[1] += 1
        fam[r["pid"]] = r["class"]
    return cols, fam


def min_unanimous_M(alpha, K, delta, tau):
    """Smallest M at which a unanimous column (c = M) certifies K."""
    for M in range(1, 100000):
        L = (alpha / 2) ** (1.0 / M)  # Clopper-Pearson lower limit at c = M
        if L >= tau and ct.e_acc(K, L, tau) <= delta:
            return M
    return None


def certify_family(units, rd, label):
    """Corollary E.9 with equal weights; familywise Clopper-Pearson at eta_E / A."""
    K = rd["K_grid"]
    tau, delta, beta, eta_E = rd["tau"], rd["delta"], rd["beta"], rd["eta_E"]
    A = len(units)
    alpha = eta_E / A
    rows = []
    flags = np.zeros((A, len(K)), bool)
    for i, (uid, (c, M)) in enumerate(sorted(units.items())):
        L, U = ct.clopper_pearson(np.array([c]), M, alpha)
        L, U = float(L[0]), float(U[0])
        f = np.array([bool(ct.cert_from_interval(L, U, k, delta, tau)) for k in K])
        flags[i] = f
        first = next((k for k, ok in zip(K, f) if ok), None)
        rows.append({"family": label, "unit": uid, "yes_or_agree": c, "M": M, "p_hat": c / M,
                     "cp_lo": L, "cp_hi": U, "side": "accept" if L >= tau else ("reject" if U < tau else "straddles"),
                     "first_certified_K": first})
    curve = flags.mean(axis=0)
    cert_K = next((k for k, v in zip(K, curve) if v >= 1 - beta - 1e-12), None)
    Ms = sorted(m for _, m in units.values())
    medM = Ms[len(Ms) // 2]
    need = min_unanimous_M(alpha, K[0], delta, tau)
    if cert_K is not None:
        verdict = f"certified at K={cert_K}"
    elif medM < need:
        verdict = "underpowered"
    else:
        verdict = "not certified"
    return rows, {"family": label, "A": A, "alpha": alpha, "median_M": medM, "min_M": Ms[0], "max_M": Ms[-1],
                  "curve": dict(zip(map(str, K), map(float, curve))), "certified_K": cert_K,
                  "min_unanimous_M_for_K5": need, "verdict": verdict}


def real_data(reg):
    rd = reg["real_data"]
    out_units, out_fam = [], []
    for spec in rd["inputs"]:
        p = os.path.join(KIT_RESEARCH, spec["path"].split("research/", 1)[1])
        got = sha_file(p)
        if got != spec["sha256"]:
            sys.exit(f"input changed since registration: {spec['path']}")
    params = dict(rd["parameters"])
    params["K_grid"] = list(params["K_grid"])
    for name, loader, rel in (("R1 jury-vs-single", load_jury, "jury-vs-single/data/seats.jsonl"),
                              ("R2 consensus-noise-floor", load_noise, "consensus-noise-floor/data/seats.csv")):
        cols, fam = loader(os.path.join(KIT_RESEARCH, rel))
        groups = defaultdict(dict)
        for u, (c, m) in cols.items():
            groups[fam[u]][u] = (c, m)
        groups["ALL"] = {u: tuple(v) for u, v in cols.items()}
        for g in sorted(groups):
            rows, s = certify_family(groups[g], params, f"{name} / {g}")
            out_units += rows
            out_fam.append(s)
    return out_units, out_fam


# ----------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    reg, h = load_prereg()
    d = reg["design_as_read_from_paper"]
    D = Design(d)
    seeds = reg["seeds"]
    reps = 200 if args.quick else d["reps_per_config"]
    os.makedirs(DATA, exist_ok=True)
    summary = {"prereg_sha256": h, "quick": args.quick, "tests": {}}

    # T1 exact coverage
    R = ct.known_coverage(D.means, D.w, D.K, D.delta, D.tau)
    want = [0.30 if k <= 61 else 0.70 for k in D.K]
    summary["exact_coverage"] = dict(zip(map(str, D.K), map(float, R)))
    summary["exact_panel_error"] = {str(k): dict(zip(map(str, D.means), map(float, ct.panel_error(k, D.means, D.tau)))) for k in D.K}
    summary["tests"]["T1"] = {"pass": bool(np.allclose(R, want, atol=1e-12)), "ours": list(map(float, R)), "paper": want}

    # certification cut-offs per (M, alpha, K): certified iff c <= reject_max or c >= accept_min
    cut = []
    for M, alpha, lab in sorted({(c["M"], D.eta_E * D.xi_E, "mass") for c in d["configs"]} | {(c["M"], D.eta_E / c["A"], "familywise") for c in d["configs"]}):
        tab = D.table(M, alpha)
        for i, k in enumerate(D.K):
            cs = np.flatnonzero(tab[:, i])
            acc = [int(c) for c in cs if c > M / 2]
            rej = [int(c) for c in cs if c <= M / 2]
            cut.append({"M": M, "alpha": alpha, "kind": lab, "K": k, "accept_min": min(acc) if acc else None, "reject_max": max(rej) if rej else None,
                        "contiguous": (not acc or acc == list(range(min(acc), M + 1))) and (not rej or rej == list(range(0, max(rej) + 1)))})
    summary["cert_cutoffs"] = cut

    # Monte Carlo: Table 2
    ss = np.random.SeedSequence(seeds["master"]).spawn(7)
    mc = {}
    kept_all = []
    per_run_path = os.path.join(DATA, "mc_per_run.csv.gz")
    with gzip.open(per_run_path, "wt", newline="") as gz:
        w = csv.writer(gz)
        w.writerow(["config", "run"] + [f"mass_bound_K{k}" for k in D.K] + ["violation_mass", "familywise_bound_K301", "violation_familywise"])
        for j, cfg in enumerate(d["configs"]):
            rng = np.random.Generator(np.random.PCG64(ss[j]))
            res = run_config(D, rng, cfg["A"], cfg["M"], cfg["rho"], reps)
            kept_all += [dict(k, config=cfg["name"], set="table2") for k in res["kept_matrices"]]
            mc[cfg["name"]] = summarise(D, res, reps)
            mc[cfg["name"]].update(cfg)
            for r in range(reps):
                w.writerow([cfg["name"], r] + [f"{x:.6f}" for x in res["mass"][r]] + [int(res["viol_mass"][r]), f"{res['fw'][r, -1]:.6f}", int(res["viol_fw"][r])])
            print(f"{cfg['name']}: viol={mc[cfg['name']]['violations']} power={mc[cfg['name']]['target_certified']:.4f} mean={mc[cfg['name']]['mean_bound_301']:.4f}", flush=True)
    summary["table2"] = mc
    json.dump(kept_all, open(os.path.join(DATA, "violating_runs_counts.json"), "w"))

    # extended run (power precision only)
    if not args.quick:
        ext = {}
        ss2 = np.random.SeedSequence(seeds["extended_master"]).spawn(4)
        for j, cfg in enumerate(d["configs"]):
            rng = np.random.Generator(np.random.PCG64(ss2[j]))
            res = run_config(D, rng, cfg["A"], cfg["M"], cfg["rho"], seeds["extended_reps_per_config"])
            kept_all += [dict(k, config=cfg["name"], set="extended") for k in res["kept_matrices"]]
            ext[cfg["name"]] = summarise(D, res, seeds["extended_reps_per_config"])
            print(f"extended {cfg['name']}: viol={ext[cfg['name']]['violations']} power={ext[cfg['name']]['target_certified']:.4f}", flush=True)
        summary["table2_extended"] = ext
        json.dump(kept_all, open(os.path.join(DATA, "violating_runs_counts.json"), "w"))

    # T2, T3, T4
    t2, t3, t4 = {}, {}, {}
    for name, (pv, pp, pm) in PAPER_T2.items():
        s = mc[name]
        n = s["runs"]
        fisher_v = stats.fisher_exact([[s["violations"], n - s["violations"]], [pv, 2000 - pv]])[1]
        t2[name] = {"ours": f"{s['violations']}/{n}", "paper": f"{pv}/2000", "fisher_p": float(fisher_v),
                    "exactly_zero": s["violations"] == 0, "cp95_upper": s["violation_rate_cp95"][1],
                    "pass": bool(fisher_v >= 0.05 and s["violation_rate_cp95"][1] <= 0.05 + 1e-12)}
        lo, hi = s["target_certified_cp95"]
        px = round(pp * 2000)
        fisher_p = stats.fisher_exact([[s["target_certified_count"], n - s["target_certified_count"]], [px, 2000 - px]])[1]
        inside = lo - 1e-12 <= pp <= hi + 1e-12
        t3[name] = {"ours": s["target_certified"], "ours_cp95": [lo, hi], "paper": pp, "inside_ci": bool(inside),
                    "two_sample_fisher_p": float(fisher_p),
                    "classification": "pass" if inside else ("Monte Carlo noise" if fisher_p >= 0.05 else "discrepancy"),
                    "extended": summary.get("table2_extended", {}).get(name, {}).get("target_certified"),
                    "extended_cp95": summary.get("table2_extended", {}).get(name, {}).get("target_certified_cp95")}
        mlo, mhi = s["mean_bound_301_ci95"]
        t4[name] = {"ours": s["mean_bound_301"], "ours_ci95": [mlo, mhi], "paper": pm,
                    "pass": bool(mlo - 0.0005 <= pm <= mhi + 0.0005),
                    "extended": summary.get("table2_extended", {}).get(name, {}).get("mean_bound_301")}
    summary["tests"]["T2"] = {"pass": all(v["pass"] for v in t2.values()), "total": f"{sum(mc[k]['violations'] for k in mc)}/{sum(mc[k]['runs'] for k in mc)}", "by_config": t2}
    summary["tests"]["T3"] = {"pass": all(v["classification"] != "discrepancy" for v in t3.values()),
                              "strict_inside_ci_all": all(v["inside_ci"] for v in t3.values()), "by_config": t3}
    summary["tests"]["T4"] = {"pass": all(v["pass"] for v in t4.values()), "by_config": t4}

    # Controls
    ctrl = {}
    nrep = 100 if args.quick else 500
    rng = np.random.Generator(np.random.PCG64(ss[4]))
    half = np.full(8, 0.5)
    res = run_config(D, rng, 2000, 3000, 0.9, nrep, eval_means=half, true_means=half)
    ctrl["N0"] = {"runs": nrep, "max_bound_any_K": float(res["mass"].max()), "violations": int(res["viol_mass"].sum()),
                  "true_coverage": list(map(float, res["R_true"])), "pass": bool(res["mass"].max() == 0.0)}
    rng = np.random.Generator(np.random.PCG64(ss[5]))
    res = run_config(D, rng, 500, 1500, 0.0, nrep, plugin=True)
    v = int(res["viol_plug"].sum())
    ctrl["N1"] = {"runs": nrep, "violations": v, "rate": v / nrep, "cp95": cp_ci(v, nrep), "correct_certificate_violations_same_runs": int(res["viol_mass"].sum()),
                  "pass": bool(cp_ci(v, nrep)[0] > 0.05)}
    rng = np.random.Generator(np.random.PCG64(ss[6]))
    polar = np.where(D.means >= 0.5, D.means + 0.10, D.means - 0.10)
    res = run_config(D, rng, 2000, 3000, 0.0, nrep, eval_means=polar)
    v = int(res["viol_mass"].sum())
    ctrl["N2"] = {"runs": nrep, "violations": v, "rate": v / nrep, "cp95": cp_ci(v, nrep), "eval_means": list(map(float, polar)),
                  "mean_bound_by_K": dict(zip(map(str, D.K), map(float, res["mass"].mean(axis=0)))),
                  "pass": bool(cp_ci(v, nrep)[0] > 0.05)}
    for k in ("N0", "N1", "N2"):
        summary["tests"][k] = ctrl[k]
    summary["tests"]["S1"] = {k: mc[k]["familywise"] for k in mc}

    # T5 deterministic
    t5 = {
        "sizing_0.10_0.025": ct.sizing_rule(8, 0.025, 0.10, 0.025),
        "sizing_0.05_0.01": ct.sizing_rule(8, 0.025, 0.05, 0.01),
        "S1_K23": round(float(ct.mass_bound(44 / 50, 0.05, 18, 0.025, 50)), 4),
        "S1_K47": round(float(ct.mass_bound(46 / 50, 0.05, 18, 0.025, 50)), 4),
        "S1_K95plus": round(float(ct.mass_bound(47 / 50, 0.05, 18, 0.025, 50)), 4),
        "E8_example": round(0.01 + 0.99 * 0.40, 3),
    }
    want5 = {"sizing_0.10_0.025": 513, "sizing_0.05_0.01": 1803, "S1_K23": 0.5735, "S1_K47": 0.6135, "S1_K95plus": 0.6335, "E8_example": 0.406}
    summary["tests"]["T5"] = {"pass": all(abs(t5[k] - want5[k]) < 1e-9 for k in want5), "ours": t5, "paper": want5}

    # T6 (conditional on the authors' ledger being publicly obtainable)
    # Attempted 2026-12-05: the companion repository named in S6.2 (github.com/genlayerlabs/prob-bft-paper)
    # asks for credentials over git (not public), and github.com/genlayerlabs/research at 9ffae92 holds no
    # ledger. Per the pre-registration, T6 is therefore reported as NOT RUN, never as a pass.
    summary["tests"]["T6"] = {
        "pass": None,
        "status": "NOT RUN: global_verdicts.csv (companion commit 2ca2b85) not publicly obtainable on 2026-12-05",
        "attempts": [
            "git clone https://github.com/genlayerlabs/prob-bft-paper.git -> credentials requested (not public)",
            "github.com/genlayerlabs/research @ 9ffae92cf4d102a8527a074eafbbd830af2ea721 -> no CSV ledger in tree",
        ],
        "partial_substitute": "The Table S1 lower-bound numbers (0.5735, 0.6135, 0.6335) are recomputed from eq. (2) in T5.",
    }

    # Real data
    units, fams = real_data(reg)
    with open(os.path.join(DATA, "real_data_units.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(units[0].keys()))
        w.writeheader()
        w.writerows(units)
    summary["real_data"] = fams

    json.dump(summary, open(os.path.join(DATA, "summary.json"), "w"), indent=1)
    for k, v in summary["tests"].items():
        if isinstance(v, dict) and "pass" in v:
            print(k, "PASS" if v["pass"] else ("NOT RUN" if v["pass"] is None else "FAIL"))
    for f in fams:
        print(f"{f['family']}: A={f['A']} medM={f['median_M']} -> {f['verdict']}")


if __name__ == "__main__":
    main()
