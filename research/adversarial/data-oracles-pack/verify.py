#!/usr/bin/env python3
"""Independent verifier for the data-oracles adversarial pack. Standard library only; imports nothing
from attacks/ or patches/. Re-derives every headline number from the raw files and compares it with
results/attacks.json, results/attacks.csv, README.md and live/run.json. Writes results/verify.txt and
exits 1 on any FAIL.

  V1  summary counts (attacks, holds, findings, severity split, fixed / partly fixed / not patched,
      per integration) from results/raw/observations.jsonl alone
  V2  results/attacks.json summary and every CSV row agree with V1
  V3  README headline and numbers table agree with V1
  V4  G1 re-derived from the ECB's own history in integrations/glgov/tests/captured.json: months whose
      earliest held version is a bulk re-issue or out of order, under the 120-day rule and the 45-day fix
  V5  the integrations' own suites: baseline all green; on patched code only the documented changes fail
  V6  studionet: every step has a hash, counts of transactions / decided / MAJORITY_AGREE, the key
      live facts quoted in README (first_published 2026-01-23 for 2025-10 unemployment, etc.)
  V7  MANIFEST.json hashes
"""
import calendar
import csv
import hashlib
import json
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.normpath(os.path.join(ROOT, "..", "..", ".."))
OUT = []
FAILS = []


def check(tag, ok, msg):
    OUT.append(("PASS" if ok else "FAIL") + f"  {tag}  {msg}")
    if not ok:
        FAILS.append(tag)


def p(*a):
    return os.path.join(ROOT, *a)


# ---------------------------------------------------------------- V1
raw = [json.loads(x) for x in open(p("results", "raw", "observations.jsonl")) if x.strip()]
by = {}
for d in raw:
    by.setdefault(d["attack"], {})[d["target"]] = d
attacks = sorted(by)
finding_attacks = [a for a in attacks if by[a]["original"]["attacker_wins"]]
fids = {}
for a in finding_attacks:
    fids.setdefault(by[a]["original"]["finding_id"], []).append(a)
sev = {s: sum(1 for f, al in fids.items() if by[al[0]]["original"]["severity"] == s) for s in ("high", "medium", "low")}
fixed = sum(1 for al in fids.values() if all(not by[a]["patched"]["attacker_wins"] for a in al))
patched_any = {f for f, al in fids.items() if any(by[a]["original"]["fix"] for a in al)}
partly = sum(1 for f, al in fids.items() if f in patched_any and any(by[a]["patched"]["attacker_wins"] for a in al))
unpatched = len(fids) - fixed - partly
V = {"attacks": len(attacks), "holds": len(attacks) - len(finding_attacks), "findings": len(fids),
     "high": sev["high"], "medium": sev["medium"], "low": sev["low"], "fixed": fixed, "partly_fixed": partly,
     "not_patched": unpatched}
per = {}
for a in attacks:
    i = by[a]["original"]["integration"]
    per.setdefault(i, {"attacks": 0, "findings": set()})
    per[i]["attacks"] += 1
    if a in finding_attacks:
        per[i]["findings"].add(by[a]["original"]["finding_id"])
check("V1", all(set(by[a]) == {"original", "patched"} for a in attacks) and len(raw) == 2 * len(attacks),
      f"{len(raw)} observations, both targets for every attack; recomputed {V}")
check("V1", all(not (by[a]["original"]["finding_id"] is None) == (a in finding_attacks) for a in attacks),
      "every attack that succeeds on the original carries a finding id and every defence that holds carries none")

# ---------------------------------------------------------------- V2
res = json.load(open(p("results", "attacks.json")))
s = res["summary"]
check("V2", (s["attacks"], s["holds"], s["findings"], s["fixed"], s["partly_fixed"], s["not_patched"]) ==
      (V["attacks"], V["holds"], V["findings"], V["fixed"], V["partly_fixed"], V["not_patched"])
      and s["findings_by_severity"] == {"high": V["high"], "medium": V["medium"], "low": V["low"]},
      "results/attacks.json summary matches the raw observations")
check("V2", all(s["by_integration"][i] == {"attacks": per[i]["attacks"], "findings": len(per[i]["findings"])} for i in per),
      "per-integration counts match")
rows = list(csv.DictReader(open(p("results", "attacks.csv"))))
ok = len(rows) == len(attacks)
for r in rows:
    o, q = by[r["id"]]["original"], by[r["id"]]["patched"]
    ok &= r["result"] == ("finding" if o["attacker_wins"] else "holds")
    if o["attacker_wins"]:
        ok &= (r["after_fix"] == "fixed") == (not q["attacker_wins"])
check("V2", ok, f"{len(rows)} CSV rows agree with the observations (result and after-fix)")

# ---------------------------------------------------------------- V3
readme = open(p("README.md")).read()
m = re.search(r"\*\*(\d+) attacks[^*]*?(\d+) findings[^*]*?(\d+) fixed[^*]*\*\*", readme)
check("V3", bool(m) and tuple(map(int, m.groups())) == (V["attacks"], V["findings"], V["fixed"]),
      "README headline %s" % (m.group(0)[:90] if m else "missing"))
for label, key in (("Defences that hold", "holds"), ("Partly fixed", "partly_fixed"), ("Not patched", "not_patched")):
    mm = re.search(r"\| %s \| (\d+)" % re.escape(label), readme)
    check("V3", bool(mm) and int(mm.group(1)) == V[key], f"README table '{label}' = {V[key]}")
mm = re.search(r"\| Findings \| \d+: (\d+) high, (\d+) medium, (\d+) low", readme)
check("V3", bool(mm) and tuple(map(int, mm.groups())) == (V["high"], V["medium"], V["low"]), "README severity split")

# ---------------------------------------------------------------- V4
cap = json.load(open(os.path.join(KIT, "integrations", "glgov", "tests", "captured.json")))
hist = json.loads(cap["ecb_hicp_anr_hist"]["body"])
obs = [v["id"] for v in hist["structure"]["dimensions"]["observation"][0]["values"]]
first = {}
for ds in hist["dataSets"]:
    if ds.get("action") != "Replace":
        continue
    carried = [obs[int(k)] for k in list(ds["series"].values())[0]["observations"]]
    for per_ in carried:
        if per_ not in first or ds["validFrom"] < first[per_][0]:
            first[per_] = (ds["validFrom"], carried)
deleted = {obs[int(k)] for ds in hist["dataSets"] if ds.get("action") == "Delete"
           for k in list(ds["series"].values())[0]["observations"]}
ps = sorted(first)
bad = []
for i, q in enumerate(ps):
    vf, carried = first[q]
    y, mo = map(int, q.split("-"))
    lag = (date.fromisoformat(vf[:10]) - date(y, mo, calendar.monthrange(y, mo)[1])).days
    bulk = any(x > q for x in carried)
    ooo = i + 1 < len(ps) and first[ps[i + 1]][0] < vf
    if (bulk or ooo) and q not in deleted:
        bad.append((q, lag))
n120 = sorted(q for q, lag in bad if lag <= 120)
n45 = sorted(q for q, lag in bad if lag <= 45)
g1o, g1p = by["G1"]["original"]["observed"], by["G1"]["patched"]["observed"]
check("V4", n120 == sorted(g1o["first_e6_given_but_not_first"]) and n45 == sorted(g1p["first_e6_given_but_not_first"]),
      f"G1: {len(n120)} months wrongly 'first' under the 120-day rule {n120}; {len(n45)} under the 45-day fix {n45}")
lags = []
for q in ps:
    y, mo = map(int, q.split("-"))
    lags.append((date.fromisoformat(first[q][0][:10]) - date(y, mo, calendar.monthrange(y, mo)[1])).days)
regular = sum(16 <= x <= 24 for x in lags)
check("V4", f"{regular} of {len(ps)} months" in readme, f"ECB earliest-held lag 16-24 days in {regular} of {len(ps)} months")
check("V4", f"{len(n120)} of {len(obs)}" in readme and "%d" % len(n45) in readme, "README quotes the G1 counts")

# ---------------------------------------------------------------- V5
su = json.load(open(p("results", "raw", "original_suites.json")))
ok = True
txt = []
for name, r in su.items():
    ok &= r["original_code"]["failed"] == 0 and r["unexpected_failures"] == [] and \
        set(r["patched_code"]["failed_tests"]) == set(r["expected_changes"])
    txt.append(f"{name} {r['original_code']['passed']}->{r['patched_code']['passed']}")
    ok &= f"{r['patched_code']['passed']}" in readme
total_base = sum(r["original_code"]["passed"] for r in su.values())
total_pat = sum(r["patched_code"]["passed"] for r in su.values())
changed = sum(len(r["expected_changes"]) for r in su.values())
check("V5", ok and f"{total_pat} of {total_base}" in readme,
      f"own suites {', '.join(txt)}; {total_pat} of {total_base} pass on patched code, {changed} intended changes")

# ---------------------------------------------------------------- V6
run = json.load(open(p("live", "run.json")))
steps = run["steps"]
ok = all(re.fullmatch(r"0x[0-9a-f]{64}", s_["tx"]) for s_ in steps)
decided = [s_ for s_ in steps if s_.get("result")]
agree = [s_ for s_ in steps if s_.get("result") == "MAJORITY_AGREE"]
check("V6", ok and len(decided) == len(steps), f"{len(steps)} studionet transactions, all with a hash and a decided result")
mm = re.search(r"(\d+) studionet transactions", readme)
check("V6", bool(mm) and int(mm.group(1)) == len(steps), "README transaction count")
mm = re.search(r"(\d+) decided `MAJORITY_AGREE`", readme)
check("V6", bool(mm) and int(mm.group(1)) == len(agree), f"README MAJORITY_AGREE count = {len(agree)}")


def ret(name):
    s_ = next((x for x in steps if x["name"] == name), {})
    return s_.get("returned", "") + s_.get("error", "")


live_facts = {
    "G original: 2024-06 HICP 'first' 2.5% dated 2024-09-18 (bulk re-issue, G1 live)":
        '"first_e6":2500000' in ret("G_original_record_ecb:ICP_2024-06") and "2024-09-18" in ret("G_original_record_ecb:ICP_2024-06"),
    "G patched: same reading, first_e6 None": '"first_e6":null' in ret("G_patched_record_ecb:ICP_2024-06"),
    "G both: Oct 2025 unemployment held only from 2026-03-04, first_e6 None (G2 premise not seen live)":
        all("2026-03-04" in ret(f"G_{t}_record_ecb:LFSI_2025-10") and '"first_e6":null' in ret(f"G_{t}_record_ecb:LFSI_2025-10")
            for t in ("original", "patched")),
    "G original stores the preliminary payroll reading; patched does not":
        bool(next((r for r in run["reads"] if r["name"] == "G_original_reading_payrolls_2026-10"), {}).get("value"))
        and not next((r for r in run["reads"] if r["name"] == "G_patched_reading_payrolls_2026-10"), {"value": 1}).get("value"),
    "E original judges '{}' (status OK)": '"status":"OK"' in ret("E_original_judge_keep_missing"),
    "E patched records UNAVAILABLE": "UNAVAILABLE" in ret("E_patched_judge_keep_missing"),
    "E patched refuses digits": "judge needs level exact" in ret("E_patched_judge_digits"),
}
for k, v in live_facts.items():
    check("V6", v, k)

# ---------------------------------------------------------------- V7
man = json.load(open(p("MANIFEST.json")))
bad = [r for r, e in man["files"].items() if hashlib.sha256(open(p(r), "rb").read()).hexdigest() != e["sha256"]]
bad += [r for r, h in man["external_inputs"].items()
        if hashlib.sha256(open(os.path.normpath(p(r)), "rb").read()).hexdigest() != h]
check("V7", not bad, f"{len(man['files'])} files and {len(man['external_inputs'])} external inputs hash as recorded {bad[:3]}")

open(p("results", "verify.txt"), "w").write("\n".join(OUT) + "\n")
print("\n".join(OUT))
print("FAIL" if FAILS else "ALL PASS")
sys.exit(1 if FAILS else 0)
