"""Re-derive every headline number from the kept logs. Stdlib only; shares no
code with run.py or grade.py.  Usage: python3 -I verify.py   (exit 0 = all checks pass)
"""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE / "results"
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_log(path):
    t = path.read_text()
    code = int(re.search(r"^# exit (-?\d+)", t, re.M).group(1))
    body = "\n".join(l for l in t.splitlines() if not l.startswith("# "))
    d = re.findall(r"([\d,]+) distinct states found", body)
    distinct = int(d[-1].replace(",", "")) if d else None
    st = re.findall(r"^State (\d+):", body, re.M)
    if code == 0 and "No error has been found" in body:
        v, prop = "holds", None
    elif code == 12 and re.search(r"Invariant (\w+) is violated", body):
        v, prop = "violated", re.search(r"Invariant (\w+) is violated", body).group(1)
    elif code == 13:
        m = re.search(r"Temporal property (\w+) was violated", body)
        v, prop = "violated", (m.group(1) if m else "(unnamed temporal)")
    elif re.search(r"The invariant of (\w+) is equal to FALSE", body):
        v, prop = "violated", re.search(r"The invariant of (\w+) is equal to FALSE", body).group(1)
    else:
        v, prop = ("timeout" if code == 124 else "error"), None
    return {"exit": code, "verdict": v, "prop": prop, "distinct": distinct,
            "trace": int(st[-1]) if st else None, "body": body}


def as_published(L, expected, prop):
    """Same acceptance rule as Labs' scripts/11 (re-implemented)."""
    if not L["distinct"]:
        return False
    b = L["body"]
    if expected == "pass":
        return L["exit"] == 0 and "Model checking completed. No error has been found." in b
    if expected == "invariant":
        m = re.search(r"Invariant (\w+) is violated", b)
        return L["exit"] == 12 and m is not None and m.group(1) == prop
    m = re.search(r"Temporal property (\w+) was violated", b)
    named = (m.group(1) == prop) if m else ("Temporal properties were violated" in b)
    return (L["exit"] == 13 and named and ("Stuttering" in b or "Back to state" in b)
            and re.search(r"Invariant \w+ is violated", b) is None)


CAMPAIGNS = [("green", "pass", None), ("no_effective_diagnostics", "invariant", "GoodBasin"),
             ("no_vindication", "invariant", "GoodBasin"),
             ("weak_response", "temporal", "EventuallyStableFullCompetence"),
             ("bad_bootstrap", "temporal", "EventuallyStableFullCompetence")]


def main():
    # 1. pre-registration integrity
    for line in (HERE / "prereg.sha256").read_text().split("\n"):
        if line.strip():
            h, f = line.split(None, 1)
            check(f"prereg hash {f}", sha(HERE / f) == h)
    res = json.loads((RES / "results.json").read_text())
    plan = json.loads((HERE / "plan.json").read_text())["runs"]
    logs = {r["run"]: read_log(RES / "tlc" / f"{r['run']}.log") for r in plan}

    # 2. H1
    chain = json.loads((RES / "chain" / "exit_codes.json").read_text())
    check("H1 chain: pytest, 09, 10 --check, 11 all exit 0", all(v == 0 for v in chain.values()) and len(chain) == 4)
    l11 = (RES / "chain" / "11_check_paper_attraction_tla.log").read_text()
    check("H1 script 11 prints 5 PASS lines", l11.count("PASS [") == 5)
    rep = [as_published(logs["repro_" + n], e, p) for n, e, p in CAMPAIGNS]
    check("H1 own logged runs 5/5 as published", sum(rep) == 5 and res["H1"]["reproduced"] == 5)
    check("H1 green distinct = 51", logs["repro_green"]["distinct"] == 51)

    # 3. margin map
    for kind, key in (("B", "H3a"), ("F", "H3b")):
        rs = [r for r in plan if r["group"].startswith("G") and r["kind"] == kind]
        mism = [r["run"] for r in rs if (logs[r["run"]]["verdict"], logs[r["run"]]["prop"]) != (r["expected"], r["expected_property"])]
        check(f"{key}: {len(rs)} runs, mismatches re-derived = reported ({len(mism)})",
              sorted(mism) == sorted(res[key]["mismatches"]) and len(rs) == res[key]["runs"])
        # closed-form recomputation (independent of plan's expected fields)
        bad = 0
        for r in rs:
            M = 400 * r["m"] + 200 * r["c"] - 4 * r["s"] - r["k"]
            R = 200 * r["c"] - 4 * r["s"] - r["k"]
            green = (M > 0) if kind == "B" else (M > 0 and R > 0)
            bad += (logs[r["run"]]["verdict"] == "holds") != green
        check(f"{key}: TLC green set equals closed form on every point (exceptions: {bad})",
              (bad == 0) == res[key]["holds"])

    # 4. rotation
    rr = [r for r in plan if r["group"].startswith("ROT")]
    rm = [r["run"] for r in rr if (logs[r["run"]]["verdict"], logs[r["run"]]["prop"], logs[r["run"]]["exit"])
          != (r["expected"], r["expected_property"], r["expected_exit"])]
    check(f"H4: {len(rr)} rotation runs, mismatches re-derived = reported ({len(rm)})", sorted(rm) == sorted(res["H4"]["mismatches"]))
    check("H4 control: R=0 holds with the published green state count",
          logs["rot_control_R0"]["verdict"] == "holds" and logs["rot_control_R0"]["distinct"] == logs["repro_green"]["distinct"])

    # 5. mutants
    for setname, sub, listfile, key in (("H2", "mut", "sample.json", "graded_id"), ("census", "census", "census.json", "id")):
        d = json.loads((HERE / "mutants" / listfile).read_text())
        ms = d["mutants"] + ([d["identity"]] if "identity" in d else [])
        killed, survivors = 0, []
        for m in ms:
            mid = m.get(key, m["id"])
            k = any(not as_published(read_log(RES / sub / f"{sub}_{mid}_{n}.log"), e, p) for n, e, p in CAMPAIGNS)
            if mid == "M00":
                check("identity mutant M00 survives all 5 campaigns", not k and res["H2"]["identity_survives"])
                continue
            killed += k
            if not k:
                survivors.append(mid)
        check(f"{setname}: killed re-derived = reported ({killed})", killed == res[setname]["killed"]
              and sorted(survivors) == sorted(res[setname]["survivors"]))

    # 5b. post-hoc augmented checks (results/augment/*.log)
    exp = {"X1_zero_margin": ("violated", "ConvergedByHorizon"), "X2_green_progress": ("holds", None),
           "X3_weak_progress": ("holds", None), "X4_bootstrap_floor": ("holds", None), "X5_weak_negative": ("holds", None)}
    surv = set()
    tids = sorted({p.name[4:].rsplit("_X", 1)[0] for p in (RES / "augment").glob("aug_*.log")})
    for tid in tids:
        k = any((read_log(RES / "augment" / f"aug_{tid}_{x}.log")["verdict"],
                 read_log(RES / "augment" / f"aug_{tid}_{x}.log")["prop"]) != e for x, e in exp.items())
        if not k:
            surv.add(tid)
    check(f"A1 augmented checks: {len(tids)} targets; survivors are exactly the original, the identity and the 4 equivalent mutants (C011, C012, C040, C041; graded M04, M05, M14)",
          surv == {"ORIGINAL", "M00", "M04", "M05", "M14", "C011", "C012", "C040", "C041"}, sorted(surv))

    # 6. cross-check
    xc = json.loads((RES / "xcheck.json").read_text())
    agree = 0
    for r in plan:
        L, P = logs[r["run"]], xc[r["run"]]
        ok = L["verdict"] == P["verdict"]
        if ok and L["verdict"] == "violated":
            if L["exit"] == 13:
                ok = L["prop"] == P["violated"]
            elif "The invariant of" in L["body"]:
                ok = P["shortest"].get(L["prop"]) == 1
            else:
                ok = L["trace"] == P["shortest"].get(L["prop"])
        if ok and (L["verdict"] == "holds" or L["exit"] == 13):
            ok = L["distinct"] == P["distinct"]
        agree += ok
    check(f"cross-check: TLC and the Python BFS agree on {agree}/{len(plan)} runs",
          agree == res["cross_check"]["agree"] and agree == len(plan))

    # 7. manifest
    mf = HERE / "MANIFEST.sha256"
    if mf.exists():
        bad = [l for l in mf.read_text().splitlines() if l.strip() and sha(HERE / l.split(None, 1)[1]) != l.split()[0]]
        check(f"MANIFEST.sha256 ({len(mf.read_text().splitlines())} files) matches", not bad, bad[:3])

    for name, ok, det in CHECKS:
        print(("PASS " if ok else "FAIL ") + name + (f"  {det}" if det and not ok else ""))
    n = sum(ok for _, ok, _ in CHECKS)
    print(f"{n}/{len(CHECKS)} checks pass")
    sys.exit(0 if n == len(CHECKS) else 1)


if __name__ == "__main__":
    main()
