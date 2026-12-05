#!/usr/bin/env python3
"""Write checks_map.json: which committed kit result checks which ledger claim.

Every mapping below was written by reading the cited results file at the cited
commit. A check is attached only where that file shows a result for that claim
(PREREGISTRATION.md section 5). Standard library only; reads the parts-2-4
companion results matrix from git at its commit so the mapping cannot drift.
"""
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "yoyoblair333-wq/clarke-validator-kit"
SRC = {
    "ads": {"repo": REPO, "commit": "6d725e083d502144f6c0c83838f357d877523601",
            "path": "research/ads-certificate-replication/data/summary.json"},
    "od": {"repo": REPO, "commit": "2d5200237fdf5783e68638a68c381a61fdf4bf33",
           "path": "research/od-by-the-numbers/results.json"},
    "p24": {"repo": REPO, "commit": "864214a24398ab082f125723a4e5bd4a9758475c",
            "path": "research/parts-2-4-companion/results.json"},
    "p3": {"repo": REPO, "commit": "be084430e4a9a40c42a3e1d492ae773754adb65a",
           "path": "research/part3-replication/prereg.json"},
}
checks = []


def num(paper, page, token, context=None):
    s = {"paper": paper, "page": page, "token": token}
    if context:
        s["context"] = context
    return {"number": s}


def claim(cid):
    return {"claim": cid}


def fig(paper, caption, target, reading, what):
    return {"figure": {"paper": paper, "caption": caption, "reading": reading, "what": what}}


def add(source, target, verdict, selects, note):
    for sel in selects:
        checks.append({"source": source, "target": target, "verdict": verdict, "select": sel, "note": note})


# ---------------------------------------------------------------- ADS (P1)
add("ads", "T1", "reproduced_exact", [num("P1", 5, "0.70", "true coverage of 0.70")],
    "Exact coverage 0.30 for K<=61 and 0.70 for K>=81 in the S4 design, confirmed in exact rational arithmetic.")
add("ads", "T2", "reproduced_exact", [num("P1", 5, "8,000")],
    "0 violations in 8,000 runs (4 designs x 2,000), as printed.")
add("ads", "T2", "consistent", [claim("P1:Theorem:2.1")],
    "Monte Carlo: 0/8,000 coverage violations; 4/80,000 in an extended run, far inside the theorem's 5% failure budget.")
for tok in ["0.00%", "2.85%", "83.75%", "85.65%"]:
    add("ads", "T3", "reproduced_within_tolerance", [num("P1", 5, tok)],
        "Table 2 'Target certified' at K=301: printed value inside the 95% Clopper-Pearson interval of the replication.")
for tok in ["0.497", "0.496", "0.610"]:
    add("ads", "T4", "reproduced_within_tolerance", [num("P1", 5, tok)],
        "Table 2 'Mean bound' at K=301: printed value inside the 95% t-interval of the replication.")
add("ads", "T5", "reproduced_exact", [claim("P1:Corollary:E.8")],
    "Sizing rule A>=513 and A>=1803 printed in this block reproduced to the digit (with Table S1 bounds and the Corollary E.8 example 0.406 from Supplement S3).")
add("ads", "T6", "not_run", [num("P1", 8, "47")],
    "Real-data pilot (Table S1 from the 50 x 40 ledger) not re-run: the ledger is not public.")
add("ads", "S1", "consistent", [claim("P1:Theorem:E.7")],
    "Secondary: the familywise certificate had 3 violations in 8,000 runs, inside its 5% budget.")

# ------------------------------------------------------- od-by-the-numbers
add("od", "A1", "reproduced_exact",
    [num("WP", 9, "0.0671"), num("WP", 10, "0.0671"), num("WP", 15, "0.0671"), num("P2", 34, "0.0671"),
     claim("P2:Proposition:J.1"), claim("P2:Example:J.2")],
    "Hoeffding-sufficient margin sqrt(ln(1e6)/3070) = 0.06708..., rounding certified in exact arithmetic.")
add("od", "A2", "reproduced_exact",
    [num("WP", 9, "0.06043"), num("WP", 10, "0.06043"), num("WP", 15, "0.06043"), num("P2", 34, "0.06043")],
    "Exact binomial top-round margin 0.0604304..., bracketed with ~20,000-digit integer arithmetic.")
add("od", "A3", "reproduced_exact",
    [num("WP", 7, t) for t in ["11", "13", "767", "769", "1535", "1537"]] +
    [num("WP", 15, t, "Nominal size entries") for t in ["11", "13", "1535", "1537"]] +
    [num("P2", 5, t, "23, 25") for t in ["767", "769", "1535"]] + [claim("P2:Definition:D.1")],
    "Committee-size ladder (18 entries) derived from 'previous normal + 2' and the successor rule.")
add("od", "A4", "reproduced_exact",
    [num("WP", 8, "1543"), num("WP", 8, "769", "1543 scenario"), num("WP", 8, "1535", "member normal successor"),
     num("WP", 15, "1543"), num("WP", 15, "1535", "Capacity example")],
    "5 + 1538 = 1543 validators consumed by eight juries; 766 + 769 = 1535 successor; checked by identity simulation.")
add("od", "A5", "reproduced_exact", [num("WP", 8, "768"), num("WP", 15, "768")],
    "floor(1535/2) + 1 = 768.")
add("od", "B1", "reproduced_exact",
    [num("WP", 8, "16.3%"), num("P2", 6, "16.3%"), num("P2", 20, "16.3%", "0.70              16.3%")],
    "Pr[Bin(5, 0.7) <= 2] = 4077/25000 = 16.308%.")
add("od", "B2", "reproduced_exact", [claim("P2:Remark:D.11")],
    "A threshold frozen at 1543 would be 772, against 768 for the realized 1535.")
add("od", "B3", "reproduced_exact", [claim("P2:Corollary:A.14")],
    "Ladder work ratio 4595/769 = 5.9753 and worst integer case 4595/770 = 5.9675 ('less than six times').")
add("od", "B4", "reproduced_exact",
    [num("P2", 20, t) for t in ["31.7%", "5.8%", "0.86%", "0.12%", "139", "35", "16"]],
    "Part 2 Section E.3 table: all ten cells reproduced (single-digit cells 9 and 7 are outside the ledger's number rule).")
add("od", "B5", "reproduced_exact",
    [claim("P2:Proposition:E.6"), num("P2", 6, "8.4%"), num("P2", 6, "34.8%"),
     num("P2", 20, "8.4%"), num("P2", 20, "34.8%"), num("P2", 20, "18.1%")],
    "Fixed-Agree leader panel: 8.37%, 34.83%, 18.08% (5.792% with five exchangeable seats).")

# ------------------------------------------------- parts-2-4 companion
VERDICT = {"reproduced exactly": "reproduced_exact", "within tolerance": "reproduced_within_tolerance",
           "not reproduced": "not_reproduced"}
TABLE = {"stop5": ["5.0000", "0.17009", "22.0094"], "bellman": ["8.7067", "0.09496", "18.2029"],
         "buyall": ["36.0000", "0.10127", "46.1273"]}
FIELD = {"seats": 0, "error": 1, "objective": 2}
TESTS = {"test1": "P4:Lemma:A.2", "test2": "P4:Theorem:C.2", "test3": "P4:Corollary:C.3", "test4": "P4:Theorem:D.2",
         "test5": "P4:Proposition:D.3", "test6": "P4:Proposition:D.5", "test7": "P4:Proposition:B.3"}
raw = subprocess.run(["git", "show", f"{SRC['p24']['commit']}:{SRC['p24']['path']}"], cwd=HERE,
                     capture_output=True, text=True, check=True).stdout
matrix = json.loads(raw)["matrix"]
for row in matrix:
    tid, v = row["id"], VERDICT[row["verdict"]]
    note = f"{row['claim']}: printed/read {row['printed']}; {row['detail']}"[:300]
    reading = str(row["printed"])
    if tid.startswith("P2.T."):
        _, _, pol, fld = tid.split(".")
        add("p24", tid, v, [num("P2", 3, TABLE[pol][FIELD[fld]]), claim("P2:Proposition:A.8")], note)
    elif tid.startswith("P2.A8."):
        add("p24", tid, v, [claim("P2:Proposition:A.8")], note)
    elif tid.startswith("P2.F1R."):
        add("p24", tid, v, [fig("P2", "Figure 1.", tid, reading, row["claim"])], note)
    elif tid == "P2.H.pH":
        add("p24", tid, v, [num("P2", 4, "0.891919")], note)
    elif tid.startswith(("P2.F3L.", "P2.F3R.", "P2.F3.")):
        if tid == "P2.F3.MC":
            v = "consistent"
        add("p24", tid, v, [fig("P2", "Figure 3.", tid, reading, row["claim"])], note)
    elif tid.startswith("P2.S1."):
        if tid == "P2.S1.MC":
            v = "consistent"
        add("p24", tid, v, [fig("P2", "Figure S1.", tid, reading, row["claim"])], note)
    elif tid == "P2.S2.text":
        add("p24", tid, v, [num("P2", 35, "2.0%"), num("WP", 8, "2.0%"), claim("P2:Corollary:K.27")], note)
    elif tid.startswith("P2.S2."):
        add("p24", tid, v, [fig("P2", "Figure S2.", tid, reading, row["claim"])], note)
    elif tid.startswith("P2.S5."):
        add("p24", tid, v, [fig("P2", "Figure S5.", tid, reading, row["claim"])], note)
    elif tid.startswith("P2.S3."):
        add("p24", tid, v, [fig("P2", "Figure S3.", tid, reading, row["claim"])], note)
    elif tid == "P2.K17":
        add("p24", tid, v, [claim("P2:Example:K.17")], note)
    elif tid == "P4.F2A.ladder":
        add("p24", tid, v, [num("P4", 21, t) for t in ["13", "25", "49", "97", "193", "385", "769"]] +
            [num("P4", 4, "769")], note)
    elif tid == "P4.F2A.ratio":
        add("p24", tid, v, [num("P4", 4, "110")], note)
    elif tid.startswith("P4.C3."):
        add("p24", tid, v, [claim("P4:Corollary:C.3")], note)
    elif tid in ("P4.F1B.allsubmit", "P4.F1B.nonesubmit", "P4.F1B.fullredundant"):
        add("p24", tid, v, [claim("P4:Theorem:D.2"), fig("P4", "Figure 1.", tid, reading, row["claim"])], note)
    elif tid.startswith("P4.F1B."):
        add("p24", tid, v, [fig("P4", "Figure 1.", tid, reading, row["claim"])], note)
    elif tid.startswith("P4.F2B."):
        add("p24", tid, v, [fig("P4", "Figure 2.", tid, reading, row["claim"])], note)
    elif tid.startswith("P4.S2."):
        add("p24", tid, "consistent", [claim(TESTS[tid.split(".")[-1]])], note)
    else:
        raise SystemExit(f"unmapped target {tid}")

# ------------------------------------------- part3-replication (pending)
P3 = {"F5.1": ["P3:Finding:5.1"], "F5.2": ["P3:Finding:5.2", "P3:property:CR2"],
      "F5.3": ["P3:Finding:5.3", "P3:property:S3"], "F5.4": ["P3:Finding:5.4", "P3:property:S5"],
      "S6": ["P3:property:S6"]}
for t, cids in P3.items():
    add("p3", t, "pending", [claim(c) for c in cids],
        "Registered for an independent TLA+ re-check from the paper text; no model-checking result committed at ledger build time.")

out = {"sources": SRC, "checks": checks}
with open(os.path.join(HERE, "checks_map.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1, ensure_ascii=False)
    f.write("\n")
print(f"{len(checks)} check links written")
