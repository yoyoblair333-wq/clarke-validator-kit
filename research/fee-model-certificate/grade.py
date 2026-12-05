"""Grade every pre-registered claim from the kept logs (no TLC needed).

Usage: python3 grade.py
Reads results/tlc/*.log, results/mut/*.log, results/census/*.log,
results/chain/*.log and results/xcheck.json; writes results/results.json,
results/margin_frontier.csv, results/mutants.csv and results/margin_map.svg.
"""
import csv
import json
import re
from pathlib import Path

from run import CFGS, outcome_matches, parse

HERE = Path(__file__).resolve().parent
RES = HERE / "results"


def load(sub, name):
    t = (RES / sub / f"{name}.log").read_text()
    code = int(re.search(r"^# exit (-?\d+)", t, re.M).group(1))
    body = "\n".join(l for l in t.splitlines() if not l.startswith("# "))
    return code, body, parse(code, body)


def main():
    plan = json.loads((HERE / "plan.json").read_text())["runs"]
    xc = json.loads((RES / "xcheck.json").read_text())
    out = {"deviations": []}

    # ---------- H1 ----------
    chain = json.loads((RES / "chain" / "exit_codes.json").read_text())
    l11 = (RES / "chain" / "11_check_paper_attraction_tla.log").read_text()
    l09 = (RES / "chain" / "09_verify_paper_payoff_kernel.log").read_text()
    spreads = dict(re.findall(r"(\w+_spread): (-?\d+)", l09))
    repro = {}
    for name, cfg, exp, prop in CFGS:
        code, body, r = load("tlc", "repro_" + name)
        repro[name] = dict(r, matches=outcome_matches(code, body, exp, prop))
    h1 = (all(v == 0 for v in chain.values()) and l11.count("PASS [") == 5
          and spreads == {"clear_majority_preservation_spread": "400", "no_majority_preservation_spread": "0",
                          "clear_reversal_correction_spread": "200", "no_majority_correction_spread": "0"}
          and all(v["matches"] for v in repro.values()))
    out["H1"] = {"chain_exit_codes": chain, "script11_pass_lines": l11.count("PASS ["), "spreads_09": spreads,
                 "own_runs": repro, "reproduced": sum(v["matches"] for v in repro.values()), "holds": h1}

    # ---------- margin map ----------
    rows, miss_b, miss_f, exitdev = [], [], [], 0
    for r in plan:
        if not r["group"].startswith("G"):
            continue
        code, body, t = load("tlc", r["run"])
        ok = t["verdict"] == r["expected"] and t["violated"] == r["expected_property"]
        if ok and r["expected"] == "violated" and code != r["expected_exit"]:
            exitdev += 1
        rows.append({"run": r["run"], "group": r["group"], "kind": r["kind"], "m": r["m"], "c": r["c"],
                     "s": r["s"], "k": r["k"], "M": r["closed_form_M"], "R": r["reserve_R"],
                     "expected": r["expected"], "expected_property": r["expected_property"],
                     "tlc": t["verdict"], "tlc_property": t["violated"], "tlc_exit": code,
                     "tlc_form": t.get("form", ""), "match": ok})
        if not ok:
            (miss_b if r["kind"] == "B" else miss_f).append(r["run"])
    nb = sum(1 for x in rows if x["kind"] == "B")
    out["H3a"] = {"runs": nb, "mismatches": miss_b, "holds": not miss_b}
    out["H3b"] = {"runs": len(rows) - nb, "mismatches": miss_f, "holds": not miss_f}
    if exitdev:
        out["deviations"].append({"id": "D1", "what": f"{exitdev} predicted-red margin runs violated the predicted property but with "
                                  "a different exit code than pre-registered: TLC evaluates constant-level invariants "
                                  "(RewardCorridor, CorrectionReserveFunded) once before exploring and stops with "
                                  "'The invariant of X is equal to FALSE' (exit 151), not a counterexample (exit 12). "
                                  "Graded on verdict and property; exit codes reported as observed."})
    # frontier table: observed first red along each scan vs closed form
    fr = []
    for kind in ("B", "F"):
        for m in range(5):
            for c in range(5 - m):
                for axis, grp in (("s", "G2s"), ("k", "G2k")):
                    pts = sorted((x[axis], x["tlc"]) for x in rows
                                 if x["group"] == grp and x["kind"] == kind and x["m"] == m and x["c"] == c)
                    obs = next((v for v, verdict in pts if verdict != "holds"), None)
                    pred = next(r[axis] for r in plan if r["group"] == grp and r["kind"] == kind and r["m"] == m
                                and r["c"] == c and r["expected"] == "violated")
                    last_green = max((v for v, verdict in pts if verdict == "holds"), default=None)
                    fr.append({"set": kind, "m": m, "c": c, "axis": axis,
                               "fixed": "k=50" if axis == "s" else "s=25",
                               "last_green_observed": last_green, "first_red_observed": obs,
                               "first_red_closed_form": pred, "exact": obs == pred})
    out["frontier"] = {"scans": len(fr), "exact": sum(f["exact"] for f in fr)}
    with open(RES / "margin_frontier.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fr[0]))
        w.writeheader(); w.writerows(fr)
    with open(RES / "margin_runs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    svg(rows)

    # ---------- rotation ----------
    rot, rmiss = [], []
    for r in plan:
        if not r["group"].startswith("ROT"):
            continue
        code, body, t = load("tlc", r["run"])
        ok = (t["verdict"] == r["expected"] and t["violated"] == r["expected_property"]
              and code == r["expected_exit"])
        rot.append({"run": r["run"], "expected": r["expected"], "tlc": t["verdict"], "property": t["violated"],
                    "exit": code, "distinct": t["distinct"], "trace_states": t["trace_states"], "match": ok})
        if not ok:
            rmiss.append(r["run"])
    ctrl = next(x for x in rot if x["run"] == "rot_control_R0")
    out["H4"] = {"runs": len(rot), "mismatches": rmiss, "holds": not rmiss,
                 "control_distinct": ctrl["distinct"], "green_distinct": repro["green"]["distinct"],
                 "control_ok": ctrl["match"] and ctrl["distinct"] == repro["green"]["distinct"], "table": rot}

    # ---------- mutants ----------
    def mut(sub, listfile, key):
        d = json.loads((HERE / "mutants" / listfile).read_text())
        ms = d["mutants"] + ([d["identity"]] if "identity" in d else [])
        res = []
        for m in ms:
            mid = m[key] if key in m else m["id"]
            camp, killed, crash = {}, False, False
            for name, cfg, exp, prop in CFGS:
                code, body, t = load(sub, f"{sub}_{mid}_{name}")
                good = outcome_matches(code, body, exp, prop)
                camp[name] = {"exit": code, "verdict": t["verdict"], "property": t["violated"], "as_published": good}
                if not good:
                    killed = True
                    if t["verdict"] in ("error", "timeout"):
                        crash = True
            killers = [n for n, v in camp.items() if not v["as_published"]]
            res.append({"id": mid, "census_id": m["id"], "category": m["category"], "line": m["line"],
                        "mutated": m["mutated"].strip(), "killed": killed,
                        "killed_only_by_crash": killed and all(camp[n]["verdict"] in ("error", "timeout") for n in killers),
                        "killed_by": killers, "campaigns": camp})
        return res
    graded = mut("mut", "sample.json", "graded_id")
    g20 = [x for x in graded if x["id"] != "M00"]
    ident = next(x for x in graded if x["id"] == "M00")
    k_all = sum(x["killed"] for x in g20)
    k_prop = sum(x["killed"] and not x["killed_only_by_crash"] for x in g20)
    out["H2"] = {"graded": len(g20), "killed": k_all, "killed_by_property": k_prop,
                 "share": k_all / len(g20), "identity_survives": not ident["killed"],
                 "holds": k_all >= 16 and not ident["killed"],
                 "survivors": [x["id"] for x in g20 if not x["killed"]], "table": graded}
    census = mut("census", "census.json", "id")
    out["census"] = {"mutants": len(census), "killed": sum(x["killed"] for x in census),
                     "killed_by_property": sum(x["killed"] and not x["killed_only_by_crash"] for x in census),
                     "survivors": [x["id"] for x in census if not x["killed"]]}
    with open(RES / "mutants.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["set", "id", "category", "line", "mutated", "killed", "killed_only_by_crash", "killed_by"])
        for setname, lst in (("graded", graded), ("census", census)):
            for x in lst:
                w.writerow([setname, x["id"], x["category"], x["line"], x["mutated"], x["killed"],
                            x["killed_only_by_crash"], "+".join(x["killed_by"])])

    # ---------- cross-check ----------
    agree, dis = 0, []
    for r in plan:
        name = r["run"]
        code, body, t = load("tlc", name)
        p = xc[name]
        ok = t["verdict"] == p["verdict"]
        if ok and t["verdict"] == "violated":
            if code == 13:     # temporal: same property, invariants all held
                ok = t["violated"] == p["violated"]
            elif t.get("form") == "constant-level":
                ok = p["shortest"].get(t["violated"]) == 1
            else:              # invariant: named invariant violated, same shortest length
                ok = t["trace_states"] == p["shortest"].get(t["violated"])
        complete = t["verdict"] == "holds" or (t["verdict"] == "violated" and code == 13)
        if ok and complete:
            ok = t["distinct"] == p["distinct"]
        agree += ok
        if not ok:
            dis.append({"run": name, "tlc": t, "python": {k: p[k] for k in ("verdict", "violated", "distinct", "shortest")}})
    out["cross_check"] = {"runs": len(plan), "agree": agree, "disagreements": dis}
    EQUIV = {"M04": "C011", "M05": "C012", "M14": "C041", "C011": "", "C012": "", "C040": "", "C041": ""}
    out["equivalent_mutants"] = {
        "ids": sorted(EQUIV),
        "why": "redundant guards: DoTask's deficit guard already forces slot + 1 <= EpochLength (C011, C012); "
               "slot = EpochLength is reachable only while epoch < MaxEpochs, so AdvanceEpoch's own epoch guard "
               "never binds (C040, C041). Each has the same verdict and distinct-state count as the original on "
               "all 5 published configurations."}
    ap = RES / "augment.json"
    if ap.exists():
        aug = json.loads(ap.read_text())
        surv = sorted(k for k, v in aug.items() if not v["killed_by"])
        out["A1_augmented"] = {
            "post_hoc": True, "targets": len(aug), "survivors": surv,
            "graded_non_equivalent_killed": f"{sum(1 for k in out['H2']['survivors'] if k not in EQUIV and aug[k]['killed_by'])}"
                                            f"/{sum(1 for k in out['H2']['survivors'] if k not in EQUIV)}",
            "census_non_equivalent_killed": f"{sum(1 for k in out['census']['survivors'] if k not in EQUIV and aug[k]['killed_by'])}"
                                            f"/{sum(1 for k in out['census']['survivors'] if k not in EQUIV)}",
            "only_equivalent_survive": set(surv) - {"ORIGINAL", "M00"} <= set(EQUIV)}
        print("A1", out["A1_augmented"])
    (RES / "results.json").write_text(json.dumps(out, indent=1) + "\n")
    print("H1", out["H1"]["reproduced"], "/5", out["H1"]["holds"])
    print("H2", k_all, "/20 killed;", k_prop, "by property; identity survives", not ident["killed"],
          "survivors", out["H2"]["survivors"])
    print("census", out["census"])
    print("H3a", nb, "B runs, mismatches", len(miss_b), "| H3b", len(rows) - nb, "F runs, mismatches", len(miss_f))
    print("frontier exact", out["frontier"])
    print("H4", len(rot), "mismatches", rmiss, "control", out["H4"]["control_ok"])
    print("xcheck", agree, "/", len(plan))
    print("deviations", out["deviations"])


def svg(rows):
    """Static heat grid of G1 (m=1, c=1). Blue = green in both sets; yellow =
    green for the behavioural set only; light gray = red in both."""
    pts = {}
    for x in rows:
        if x["group"] == "G1":
            pts.setdefault((x["s"], x["k"]), {})[x["kind"]] = x["tlc"] == "holds"
    ss = sorted({s for s, _ in pts})
    ks = sorted({k for _, k in pts})
    cw, ch, L, T = 26, 18, 70, 60
    W, H = L + cw * len(ss) + 330, T + ch * len(ks) + 70
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="system-ui, sans-serif" font-size="11">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         '<text x="10" y="20" font-size="14" fill="#191919">Margin map, README point m=1, c=1 (TLC, one run per cell and property set)</text>',
         '<text x="10" y="38" fill="#666666">x: shortcut saving per task s; y: capability cost per epoch k. Marker = the README point (s=25, k=50 falls between cells s=20/30).</text>']
    col = {(True, True): "#257de0", (True, False): "#f2a600", (False, False): "#e6e6e6", (False, True): "#ec4647"}
    for i, s in enumerate(ss):
        for j, k in enumerate(ks):
            b, f = pts[(s, k)].get("B"), pts[(s, k)].get("F")
            x, y = L + i * cw, T + (len(ks) - 1 - j) * ch
            tip = f"s={s} k={k}: behavioural {'green' if b else 'red'}, published config {'green' if f else 'red'}"
            o.append(f'<rect x="{x+1}" y="{y+1}" width="{cw-2}" height="{ch-2}" rx="2" fill="{col[(b, f)]}"><title>{tip}</title></rect>')
    for i, s in enumerate(ss):
        if s % 20 == 0:
            o.append(f'<text x="{L+i*cw+cw/2}" y="{T+len(ks)*ch+14}" text-anchor="middle" fill="#666666">{s}</text>')
    for j, k in enumerate(ks):
        if k % 100 == 0:
            o.append(f'<text x="{L-6}" y="{T+(len(ks)-1-j)*ch+ch/2+4}" text-anchor="end" fill="#666666">{k}</text>')
    o.append(f'<text x="{L+cw*len(ss)/2}" y="{T+len(ks)*ch+34}" text-anchor="middle" fill="#191919">s (shortcut saving per task)</text>')
    o.append(f'<text x="16" y="{T+len(ks)*ch/2}" fill="#191919" transform="rotate(-90 16 {T+len(ks)*ch/2})" text-anchor="middle">k (capability cost per epoch)</text>')
    # README point between s=20 and s=30, at k=50
    xr = L + (25 / 10) * cw + cw / 2
    yr = T + (len(ks) - 1 - ks.index(50)) * ch + ch / 2
    o.append(f'<circle cx="{xr}" cy="{yr}" r="5" fill="none" stroke="#191919" stroke-width="2"/>')
    lx = L + cw * len(ss) + 16
    leg = [("#257de0", "green in both sets"), ("#f2a600", "green only without the reserve check"),
           ("#e6e6e6", "red in both"), ("#ec4647", "published green, behaviour red (none expected)")]
    for n, (c, t) in enumerate(leg):
        o.append(f'<rect x="{lx}" y="{T+n*22}" width="14" height="14" rx="2" fill="{c}"/>')
        o.append(f'<text x="{lx+20}" y="{T+n*22+11}" fill="#191919">{t}</text>')
    o.append(f'<text x="{lx}" y="{T+4*22+14}" fill="#666666">Closed forms:</text>')
    o.append(f'<text x="{lx}" y="{T+4*22+30}" fill="#666666">behaviour: 600 - 4s - k &gt; 0</text>')
    o.append(f'<text x="{lx}" y="{T+4*22+46}" fill="#666666">reserve: 200 - 4s - k &gt; 0</text>')
    o.append("</svg>")
    (RES / "margin_map.svg").write_text("\n".join(o) + "\n")


if __name__ == "__main__":
    main()
