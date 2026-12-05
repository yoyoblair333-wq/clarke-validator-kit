#!/usr/bin/env python3
"""Standard-library-only verification of appeal-games-real-bonds.

Re-derives every checkable number from the stored results and the measured inputs:
hashes, the measured parameters, Theorem D.2 at Figure 1's parameters, the race and
slot closed forms for every primary cell, the pricing-out values and frontier, the
hypothesis verdicts, the negative controls, and every number quoted in README.md.
Exit code 0 only if every check passes.
"""
import csv
import hashlib
import json
import os
import re
import sys
from math import ceil, erf, log, sqrt

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "results")
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


def load(n):
    return json.load(open(os.path.join(R, n)))


# 1. manifest
bad = []
for line in open(os.path.join(HERE, "MANIFEST.sha256")):
    h, p = line.strip().split(None, 1)
    p = p.lstrip("*")
    if hashlib.sha256(open(os.path.join(HERE, p), "rb").read()).hexdigest() != h:
        bad.append(p)
check("manifest", not bad, f"{len(bad)} mismatches {bad}")

# 2. measured inputs equal the kit originals (by recorded hash) and give the primary parameters
INPUT_HASH = {"data/inputs/appeal_economics_stats.json": "578a7077d1963291dc04b9a9c41d56538e236eff33da6c8719601586b80867fd",
              "data/inputs/validators_block811932.csv": "73496ca843a179718d64b5547309fbe0c60e2606855af10cb0d20deed1013ef5"}
check("input hashes", all(hashlib.sha256(open(os.path.join(HERE, p), "rb").read()).hexdigest() == h
                          for p, h in INPUT_HASH.items()))
st = json.load(open(os.path.join(HERE, "data/inputs/appeal_economics_stats.json")))
s7 = st["d3"]["single_7_validator_appeals"]
mu = s7["succeeded"]["n"] / (s7["succeeded"]["n"] + s7["failed"]["n"])
P = load("primary.json")
check("mu = 356/563 from measured data", s7["succeeded"]["n"] == 356 and s7["failed"]["n"] == 207 and
      abs(P["params"]["mu"] - mu) < 1e-15, f"mu={mu}")
check("zeta = 1.5 measured (profit 1.50x bond in 365/365)",
      st["d3"]["profit_over_bond"] == {"1.50": 365} and P["params"]["zeta"] == 1.5)

# 3. Theorem D.2 at Figure 1 parameters, from scratch
def d2(N, v, s, g):
    def D(p):
        r = 1.0 if p == 0 else (1 - (1 - p) ** N) / (N * p)
        return v * (1 - p) ** (N - 1) - g + s * r
    if g >= v + s:
        p = 0.0
    elif g <= s / N:
        p = 1.0
    else:
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if D(mid) > 0 else (lo, mid)
        p = (lo + hi) / 2
    none = (1 - p) ** N
    return p, none, N * p - (1 - none)


ok = all(d2(10, 1, 0.3, g / 100)[0] == 0 for g in range(130, 141)) and \
    all(d2(10, 1, 0.3, g / 100)[0] == 1 and abs(d2(10, 1, 0.3, g / 100)[2] - 9) < 1e-12 for g in range(0, 4))
mid = [d2(10, 1, 0.3, g / 100) for g in range(4, 130)]
ok = ok and all(n > 0 and r > 0 for _, n, r in mid)  # interior: both missed and redundant
check("Theorem D.2 regimes at N=10, v=1, s=0.3 (no entry g>=1.3; 9 redundant g<=0.03; coexistence between)", ok)
C = load("calibration.json")
check("calibration gate passed (G1-G4)", C["passed"] and all(C[g]["passed"] for g in ("G1", "G2", "G3", "G4")))
g3 = C["G3"]["checks"]
check("G3 recount", sum(x["in95"] for x in g3) / len(g3) >= 0.9 and all(x["in999"] for x in g3) and
      all((abs(x["estimate"] - x["target"]) <= 1.959963984540054 * x["se"] + 1e-12) == x["in95"] for x in g3))

# 4. closed forms in every primary cell
RUNGS = [7, 13, 25, 49, 97, 193, 385, 769, 1537]
worst = 0.0
for c in P["cells"]:
    p, k, g = c["race"]["p"], c["k"], P["params"]["g"]
    none = (1 - p) ** k
    red = k * p - (1 - none)
    worst = max(worst, abs(none - c["race"]["missed"]), abs(red - c["race"]["redundant"]),
                abs(g * k * p - c["race"]["race_cost"]), abs((1 - none) * mu - c["race"]["corrections"]),
                abs((1 - c["slots"]["a"]) ** k - c["slots"]["missed"]),
                abs(c["slots"]["missed"] - c["slots_F"][str(k - 1)]), abs(p - min(c["roots"])))
check("race and slot closed forms re-derived in all 90 primary cells", worst < 1e-12 and len(P["cells"]) == 90,
      f"max diff {worst:.1e}")
check("sample-based direct play inside 99.9% in all cells", all(c["play"]["sample_in999"] for c in P["cells"]))
pre = sum(c["play"]["in999"] for c in P["cells"]) / 90
check("pre-registered direct-play share recomputed (reported as failed: < 0.99)",
      abs(pre - P["direct_play_in999_share"]) < 1e-12 and pre < 0.99, f"{pre:.3f}")

# 5. pricing out
def ncdf(x):
    return 0.5 * (1 + erf(x / sqrt(2)))


rows = list(csv.DictReader(open(os.path.join(HERE, "data/inputs/validators_block811932.csv"))))
stake = {n: sorted(float(r["self_stake_gen"]) + float(r["delegated_stake_gen"]) for r in rows if r["network"] == n)
         for n in ("clarke", "bradbury")}
H = load("hypotheses.json")
ln385 = ncdf(log(385 / 100))
check("H2: LN priced-out at 385W", abs(H["H2"]["values"]["LN"] - ln385) < 1e-12 and H["H2"]["held"] == (ln385 >= 0.25),
      f"{ln385:.4f}")
pools = {"CG": [42000.0] * 42, "CS": stake["clarke"], "BS": stake["bradbury"]}
ok = True
for cap, gen in pools.items():
    for w in (1, 10, 100, 1000):
        ok &= abs(H["H2"]["values"][cap][str(w)] - sum(x / w < 385 for x in gen) / len(gen)) < 1e-12
    for B in RUNGS:
        for sh in (0.25, 0.5):
            ok &= abs(H["H2"]["frontier_W_in_GEN"][cap][str(B)][str(sh)] - gen[ceil(sh * len(gen)) - 1] / B) < 1e-9
check("H2 capital scenarios and W(GEN) frontier from the stake snapshot", ok)
ok = all(abs(c["priced_out_exact"] - ncdf(log(c["B"] / 100))) < 1e-12 for c in P["cells"])
check("LN priced-out share at every rung", ok)

# 6. hypothesis verdicts
by = {(c["B"], c["k"]): c for c in P["cells"]}
h1 = all(by[(7, k)]["boot"]["missed_R"][0] >= 0.10 for k in range(3, 11))
check("H1 verdict recomputed (failed)", H["H1"]["held"] == h1 and not h1)
h3c = [c for c in P["cells"] if c["k"] >= 2]
h3 = all(c["race"]["redundant"] > 0 and c["boot"]["diff_S_minus_R"][3] <= 0.005 for c in h3c)
check("H3 verdict recomputed (held: slots have 0 duplicates, race > 0 in all 81 cells)", H["H3"]["held"] == h3 and h3)

# 7. negative controls and sensitivity invariants
NC = load("negative_controls.json")
check("negative controls NC1-NC5", NC["all_passed"] and all(v for k, v in NC.items() if isinstance(v, bool)))
S = load("sensitivity.json")
check("sensitivity: 2250 cells, slots never raise missed by > 1e-8, k=1 never redundant",
      len(S) == 2250 and all(x["missed_S"] <= x["missed_R"] + 1e-8 for x in S) and
      all(abs(x["redundant_R"]) < 1e-12 for x in S if x["k"] == 1))

# 8. README numbers come from the results
HD = load("headline.json")
readme = open(os.path.join(HERE, "README.md")).read()
want = {
    "63.2%": HD["missed_385W_k5"], "94.6%": HD["missed_769W_k3"], "25.0%": HD["missed_193W_k5"],
    "78%": HD["redundant_share_7W_k5"], "64%": HD["redundant_share_7W_k3"], "91.1%": HD["priced_out_385W_LN"],
    "48.8%": HD["priced_out_97W_LN"], "37.0%": HD["single_385W_k5"], "89.2%": HD["pooled_385W_k5"],
    "3.7%": HD["missed_97W_k5"], "86.9%": HD["phi_missed_97W_k5"], "1.6%": HD["zeta05_missed_7W_k5_race"],
    "9.0%": HD["mu03_missed_7W_k5_race"], "1.0%": HD["mu03_missed_7W_k5_slots"], "20.4%": HD["zeta05_missed_97W_k5_race"],
    "16.1%": HD["zeta05_missed_97W_k5_slots"], "73.3%": HD["direct_play_preregistered_share"],
    "63.2% of": mu,
}
miss = []
for txt, val in want.items():
    num = float(re.match(r"[\d.]+", txt).group())
    dec = len(txt.split("%")[0].split(".")[1]) if "." in txt.split("%")[0] else 0
    if txt not in readme or round(100 * val, dec) != num:
        miss.append((txt, round(100 * val, 3)))
for B, w in (("1537", 27.3), ("769", 54.6), ("385", 109.1)):
    if f"{w} GEN" not in readme or round(HD["frontier_CG_W_GEN"][B], 1) != w:
        miss.append((B, w))
check("README numbers match results", not miss, str(miss))
check("headline cells all passed the pre-registered direct-play check", HD["headline_cells_pass_play"])

# 9. privacy wording
txt = " ".join(open(os.path.join(HERE, f)).read() for f in ("README.md", "LIMITATIONS.md", "PREREG.md"))
check("no tool/workflow names in prose", not re.search(r"\b(ChatGPT|GPT-\d|Claude|Copilot|LLM|AI agent)\b", txt))

w = max(len(n) for n, _, _ in results)
for n, ok, d in results:
    print(f"{'PASS' if ok else 'FAIL'}  {n.ljust(w)}  {d}")
npass = sum(ok for _, ok, _ in results)
print(f"\n{npass}/{len(results)} checks passed")
sys.exit(0 if npass == len(results) else 1)
