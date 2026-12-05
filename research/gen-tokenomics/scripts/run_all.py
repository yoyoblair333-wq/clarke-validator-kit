#!/usr/bin/env python3
"""Run the pre-registered controls, grid, one-at-a-time sensitivity and cross-check.

Usage:
  python3 scripts/run_all.py --controls-only   # negative controls only (run before freezing)
  python3 scripts/run_all.py                   # everything; writes data/results.json, CSVs, charts/
"""
import csv
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "data")
sys.path.insert(0, HERE)
import crosscheck  # noqa: E402
import model  # noqa: E402

PRE = json.load(open(os.path.join(ROOT, "prereg.json")))
TOL = PRE["tolerances"]
SERIES = [int(v) for v in json.load(open(os.path.join(D, "epoch_inflation_bytecode.json")))["values"]]


def controls():
    out = {}
    z = model.simulate(curve="Z", phi0=0.0)
    vals = [abs(y[k]) for y in z["years"] for k in ("delegator_nominal", "owner_nominal", "staker_aggregate_nominal",
                                                     "delegator_real", "supply_growth", "nonstaker_dilution")]
    out["NC1_zero_issuance_zero_fees"] = dict(max_abs=max(vals), supply_end=z["summary"]["supply_end"],
                                              ok=max(vals) == 0.0 and z["summary"]["supply_end"] == model.GENESIS)
    fs = model.DEFAULTS["s_ops"] / (model.DEFAULTS["s_stake"] + model.DEFAULTS["s_ops"])
    out["NC2_bradbury_flat_share"] = dict(value=fs, range=TOL["NC2_flat_share"],
                                          ok=TOL["NC2_flat_share"][0] <= fs <= TOL["NC2_flat_share"][1])
    s1 = model.simulate(sigma=1.0, phi0=0.0)
    mx = max(abs(y["staker_aggregate_real"]) for y in s1["years"])
    out["NC3_full_staking_aggregate_real_zero"] = dict(max_abs=mx, delegator_real_y1=s1["years"][0]["delegator_real"],
                                                       aggregate_nominal_y1=s1["years"][0]["staker_aggregate_nominal"],
                                                       supply_growth_y1=s1["years"][0]["supply_growth"],
                                                       ok=mx <= TOL["NC3_aggregate_real_abs"])
    z2 = model.simulate(curve="Z", phi0=0.01)
    out["NC4_fees_without_issuance_no_dilution"] = dict(
        supply_end=z2["summary"]["supply_end"], dilution=z2["summary"]["nonstaker_dilution_total"],
        delegator_nominal_y1=z2["years"][0]["delegator_nominal"],
        ok=z2["summary"]["supply_end"] == model.GENESIS and z2["summary"]["nonstaker_dilution_total"] == 0.0
        and z2["years"][0]["delegator_nominal"] > 0)
    mxr = 0.0
    for e, v in enumerate(SERIES):
        cf = model.GENESIS * model.per_epoch_factor(model.rate("C", e + 1)) * 1e18
        mxr = max(mxr, abs(cf - v) / v)
    out["NC5_closed_form_vs_bytecode"] = dict(epochs=len(SERIES), max_rel=mxr, ok=mxr <= TOL["NC5_closed_form_vs_bytecode_rel"])
    s100 = sum(SERIES[:100]) / 1e18
    out["NC6_bradbury_100_epochs"] = dict(sum_GEN=s100, range=TOL["NC6_bradbury_100_epochs_GEN"],
                                          ok=TOL["NC6_bradbury_100_epochs_GEN"][0] <= s100 <= TOL["NC6_bradbury_100_epochs_GEN"][1])
    worst = 0.0
    for kw in ({}, dict(n_idle=4.0, n_fraud=0.1), dict(phi0=0.05, g=0.5), dict(base="supply", kappa=0.0)):
        r = model.simulate(**kw)
        for y in r["years"]:
            a = (y["S_end"] - y["S_start"]) - (y["issuance"] - y["dev_burn"] - y["slash_burn"])
            b = (y["to_pool"] + y["to_ops"] + y["dev_paid_infl"] + y["dev_burn"] + y["dao_from_inflation"]
                 - model.DEFAULTS["f_stake"] * y["fees"]) - y["issuance"]
            worst = max(worst, abs(a) / y["S_start"], abs(b) / max(y["issuance"], 1.0))
    out["NC8_conservation"] = dict(max_rel=worst, ok=worst <= TOL["conservation_rel"])
    return out


def metrics(r):
    y1, s = r["years"][0], r["summary"]
    return dict(delegator_nominal_y1=y1["delegator_nominal"], delegator_real_y1=y1["delegator_real"],
                owner_nominal_y1=y1["owner_nominal"], delegator_real_total=s["delegator_real_total"],
                nonstaker_dilution_total=s["nonstaker_dilution_total"], supply_growth_total=s["supply_growth_total"],
                owner_real_total=s["owner_real_total"], issuance_pct_genesis_y1=y1["issuance_pct_genesis"],
                fee_to_replace_y1=y1["fee_to_replace_staking_issuance"],
                fee_to_replace_y10=r["years"][-1]["fee_to_replace_staking_issuance"])


def in_scope(p):
    return p["base"] == "fixed" and p["curve"] in PRE["crosscheck_scope"]["curve"]


def compare(r):
    b = crosscheck.annual(r["summary"]["params"])
    slash = r["summary"]["params"]["n_idle"] > 0 or r["summary"]["params"]["n_fraud"] > 0
    ys = max(abs(a["delegator_nominal"] - c["delegator_nominal"]) for a, c in zip(r["years"], b))
    yo = max(abs(a["owner_nominal"] - c["owner_nominal"]) for a, c in zip(r["years"], b))
    sr = max(abs(a["S_end"] - c["S_end"]) / a["S_end"] for a, c in zip(r["years"], b))
    tol_s = TOL["crosscheck_supply_rel_slash"] if slash else TOL["crosscheck_supply_rel_no_slash"]
    return dict(yield_abs_delegator=ys, yield_abs_owner=yo, supply_rel=sr, slash=slash,
                ok=ys <= TOL["crosscheck_yield_abs"] and yo <= TOL["crosscheck_yield_abs"] and sr <= tol_s)


def label(p):
    base = PRE["baseline"]
    diff = {k: v for k, v in p.items() if k in base and base[k] != v}
    return ",".join("%s=%s" % kv for kv in sorted(diff.items())) or "baseline"


# ---------------------------------------------------------------- charts (static SVG)
SERIES_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]


def svg_lines(path, title, xlabel, ylabel, series, xmin, xmax, ymin, ymax, yfmt, xticks, yticks):
    W, H, L, R, T, B = 760, 420, 70, 150, 50, 50
    pw, ph = W - L - R, H - T - B

    def X(x):
        return L + (x - xmin) / (xmax - xmin) * pw

    def Y(y):
        return T + (1 - (y - ymin) / (ymax - ymin)) * ph
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="sans-serif" font-size="12">' % (W, H, W, H),
         '<rect width="100%" height="100%" fill="#ffffff"/>',
         '<text x="%d" y="24" font-size="15" fill="#191919">%s</text>' % (L, title)]
    for yt in yticks:
        o.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#e6e6e6"/>' % (L, L + pw, Y(yt), Y(yt)))
        o.append('<text x="%d" y="%.1f" text-anchor="end" fill="#666666">%s</text>' % (L - 6, Y(yt) + 4, yfmt(yt)))
    for xt in xticks:
        o.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#666666">%s</text>' % (X(xt), T + ph + 18, xt))
    o.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="#999999"/>' % (L, L + pw, T + ph, T + ph))
    o.append('<text x="%d" y="%d" text-anchor="middle" fill="#666666">%s</text>' % (L + pw / 2, H - 10, xlabel))
    o.append('<text x="16" y="%d" fill="#666666" transform="rotate(-90 16 %d)" text-anchor="middle">%s</text>' % (T + ph / 2, T + ph / 2, ylabel))
    for i, (name, pts) in enumerate(series):
        c = SERIES_COLORS[i % len(SERIES_COLORS)]
        d = " ".join("%s%.1f,%.1f" % ("M" if j == 0 else "L", X(x), Y(y)) for j, (x, y) in enumerate(pts))
        o.append('<path d="%s" fill="none" stroke="%s" stroke-width="2"><title>%s</title></path>' % (d, c, name))
        for x, y in pts:
            o.append('<circle cx="%.1f" cy="%.1f" r="4" fill="%s" stroke="#ffffff" stroke-width="2"><title>%s: %s = %s</title></circle>' % (X(x), Y(y), c, name, x, yfmt(y)))
        ly = T + 14 + 20 * i
        o.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="%s" stroke-width="2"/>' % (L + pw + 14, L + pw + 34, ly, ly, c))
        o.append('<text x="%d" y="%d" fill="#191919">%s</text>' % (L + pw + 40, ly + 4, name))
    o.append("</svg>")
    open(path, "w").write("\n".join(o) + "\n")


def pct(v, nd=1):
    return ("%." + str(nd) + "f%%") % (100 * v)


def main(controls_only):
    ctl = controls()
    for k, v in ctl.items():
        print(("PASS " if v["ok"] else "FAIL ") + k, {kk: vv for kk, vv in v.items() if kk != "ok"})
    if controls_only:
        return
    base = dict(PRE["baseline"])
    runs = {}

    def go(p):
        key = label(p)
        if key not in runs:
            r = model.simulate(**p)
            runs[key] = dict(params=p, metrics=metrics(r), result=r)
        return runs[key]

    b0 = go(base)
    grid = []
    for c in PRE["grid"]["curve"]:
        for s in PRE["grid"]["sigma"]:
            for f in PRE["grid"]["phi0"]:
                p = dict(base, curve=c, sigma=s, phi0=f)
                grid.append(go(p))
    oat = []
    for k, vals in PRE["oat"].items():
        for v in vals:
            p = dict(base, **{k: v})
            x = go(p)
            oat.append(dict(param=k, value=v, metrics=x["metrics"]))
    cc = {}
    for key, x in runs.items():
        if in_scope(x["params"]):
            cc[key] = compare(x["result"])
    for kw in (dict(curve="Z", phi0=0.0), dict(sigma=1.0, phi0=0.0), dict(curve="Z", phi0=0.01)):
        p = dict(base, **kw)
        cc["control:" + label(p)] = compare(model.simulate(**p))
    cc_ok = all(v["ok"] for v in cc.values())
    print("cross-check scenarios:", len(cc), "all within tolerance:", cc_ok,
          "worst yield", max(max(v["yield_abs_delegator"], v["yield_abs_owner"]) for v in cc.values()),
          "worst supply", max(v["supply_rel"] for v in cc.values()))

    # curve facts
    r_t1 = model.rate("C", 1)
    y1_365 = sum(SERIES[:365]) / 1e18 / model.GENESIS
    y1_360 = sum(SERIES[:360]) / 1e18 / model.GENESIS
    floor_epoch = next(e for e in range(len(SERIES)) if model.rate("C", e + 1) <= 0.041)
    curve_years = []
    for E in (365, 360):
        for y in range(10):
            curve_years.append(dict(E=E, year=y + 1, issuance_pct_genesis=sum(SERIES[y * E:(y + 1) * E]) / 1e18 / model.GENESIS,
                                    rate_at_year_start=model.rate("C", y * E + 1)))
    facts = dict(rate_at_epoch1=r_t1, rate_at_mid=model.rate("C", 1440), per_epoch_at_epoch0_GEN=SERIES[0] / 1e18,
                 per_epoch_floor_GEN=model.GENESIS * model.per_epoch_factor(0.04),
                 year1_issuance_pct_genesis_E365=y1_365, year1_issuance_pct_genesis_E360=y1_360,
                 epoch_rate_within_0_1pp_of_floor=floor_epoch,
                 annualised_floor_E365=365 * model.per_epoch_factor(0.04),
                 annualised_ceiling_E365=365 * model.per_epoch_factor(0.09),
                 ten_year_issuance_pct_genesis_E365=sum(SERIES[:3650]) / 1e18 / model.GENESIS,
                 curve_years=curve_years)

    by = b0["result"]["years"]
    with open(os.path.join(D, "baseline_years.csv"), "w", newline="") as fh:
        cols = ["year", "issuance_pct_genesis", "issuance_pct_supply", "supply_growth", "delegator_nominal", "delegator_real",
                "owner_nominal", "owner_real", "staker_aggregate_nominal", "staker_aggregate_real", "nonstaker_dilution",
                "dev_burn", "dao_income", "fee_to_replace_staking_issuance", "fee_equal_to_issuance", "S_end"]
        w = csv.writer(fh)
        w.writerow(cols)
        for y in by:
            w.writerow([y["year"]] + ["%.10g" % y[c] for c in cols[1:]])
    mcols = ["delegator_nominal_y1", "delegator_real_y1", "owner_nominal_y1", "delegator_real_total", "owner_real_total",
             "nonstaker_dilution_total", "supply_growth_total", "issuance_pct_genesis_y1", "fee_to_replace_y1", "fee_to_replace_y10"]
    with open(os.path.join(D, "grid.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["curve", "sigma", "phi0"] + mcols)
        for x in grid:
            p = x["params"]
            w.writerow([p["curve"], p["sigma"], p["phi0"]] + ["%.10g" % x["metrics"][c] for c in mcols])
    with open(os.path.join(D, "sensitivity.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["param", "value"] + mcols)
        w.writerow(["baseline", ""] + ["%.10g" % b0["metrics"][c] for c in mcols])
        for x in oat:
            w.writerow([x["param"], x["value"]] + ["%.10g" % x["metrics"][c] for c in mcols])

    # charts
    shapes = PRE["grid"]["curve"]
    ser = []
    for c in shapes:
        r = runs[label(dict(base, curve=c))]["result"]
        ser.append((c, [(y["year"], y["issuance_pct_genesis"]) for y in r["years"]]))
    svg_lines(os.path.join(ROOT, "charts", "issuance_by_shape.svg"),
              "Issuance per calendar year, % of 4.2B genesis (365 one-day epochs)", "year", "issuance / genesis",
              ser, 1, 10, 0.03, 0.095, lambda v: pct(v), list(range(1, 11)), [0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.09])
    ser = []
    for f in PRE["grid"]["phi0"]:
        pts = []
        for s in PRE["grid"]["sigma"]:
            pts.append((s, runs[label(dict(base, sigma=s, phi0=f))]["metrics"]["delegator_real_y1"]))
        ser.append(("fees %s" % pct(f, 1), pts))
    lo = min(v for _, pts in ser for _, v in pts)
    hi = max(v for _, pts in ser for _, v in pts)
    lo_t, hi_t = math.floor(lo * 50) / 50, math.ceil(hi * 50) / 50
    svg_lines(os.path.join(ROOT, "charts", "delegator_real_yield_vs_staking.svg"),
              "Year-1 real delegator yield vs staking ratio (contract curve)", "staked share of supply",
              "real yield (vs supply growth)", ser, 0.2, 1.0, lo_t, hi_t, lambda v: pct(v), [0.2, 0.4, 0.6, 0.8, 1.0],
              [round(lo_t + i * 0.02, 4) for i in range(int(round((hi_t - lo_t) / 0.02)) + 1)])

    res = dict(controls=ctl, facts=facts, baseline=dict(params=base, metrics=b0["metrics"], years=by),
               grid=[dict(params={k: x["params"][k] for k in ("curve", "sigma", "phi0")}, metrics=x["metrics"]) for x in grid],
               oat=oat, crosscheck=dict(n=len(cc), all_ok=cc_ok, scenarios=cc),
               n_runs=len(runs), param_sources=model.PARAM_SOURCES)
    json.dump(res, open(os.path.join(D, "results.json"), "w"), indent=1)
    print("runs:", len(runs), "grid:", len(grid), "oat:", len(oat))
    print(json.dumps({k: v for k, v in facts.items() if k != "curve_years"}, indent=1))
    print(json.dumps(b0["metrics"], indent=1))


if __name__ == "__main__":
    main("--controls-only" in sys.argv)
