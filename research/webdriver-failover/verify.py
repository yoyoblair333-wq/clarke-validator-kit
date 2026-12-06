#!/usr/bin/env python3
"""Re-derive every number in RESULTS.md from data/, offline, with the standard library only.

    python3 -I verify.py            # check everything; exit 1 on any FAIL
    python3 -I verify.py --write    # (re)write results/summary.json and results/table.md from data/

Checks: the pre-registration hash, the frozen plan with its dated amendments, every cell's counts,
intervals and times, H1-H3 and the other pre-registered rules, the negative controls NC1-NC3, the patch
tests (from their raw records), the operator tests (the compose part SKIPs without `docker compose`),
the recorded glv-chaos patch test result (re-run with --run-chaos when pytest and PyYAML are installed),
a word screen, and MANIFEST.sha256. Measurement itself needs the GenVM release, Chromium and node; this
script never needs them.
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
P = lambda *a: os.path.join(ROOT, *a)  # noqa: E731
RESULTS = []
Z = 1.959964


def check(name, ok, detail=""):
    RESULTS.append((name, "PASS" if ok else "FAIL", detail))


def skip(name, detail):
    RESULTS.append((name, "SKIP", detail))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ------------------------------------------------------------------ statistics
def wilson(k, n):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (round(max(0.0, c - h), 4), round(min(1.0, c + h), 4))


def median_ci(xs):
    """Median with a distribution-free 95% interval from order statistics (exact binomial)."""
    xs = sorted(xs)
    n = len(xs)
    if n == 0:
        return None
    med = xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
    cdf, j = 0.0, 0
    while True:
        nxt = cdf + math.comb(n, j) / 2 ** n
        if nxt > 0.025:
            break
        cdf, j = nxt, j + 1
    lo, hi = (xs[j - 1], xs[n - j]) if j >= 1 else (xs[0], xs[-1])
    return {"median": round(med, 3), "ci95": [round(lo, 3), round(hi, 3)]}


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(math.ceil(q * len(xs))) - 1)], 3) if xs else None


# ------------------------------------------------------------------ plan and data
def effective_plan():
    plan = json.load(open(P("prereg", "plan.json")))
    am = P("prereg", "amendments.json")
    if os.path.exists(am):
        for _, entry in sorted(json.load(open(am)).items()):
            for key, value in entry["set"].items():
                node, parts = plan, key.split(".")
                for k in parts[:-1]:
                    node = node[k]
                node[parts[-1]] = value
    return plan


def load_cell(path):
    lines = [json.loads(x) for x in open(path)]
    return lines[0]["meta"], lines[1:]


def summarise(meta, recs, plan):
    n = len(recs)
    c = {k: sum(1 for r in recs if r["outcome"] == k) for k in ("ok", "abstain", "user_error", "fatal_other",
                                                                  "harness_error")}
    c["ok_wrong_text"] = sum(1 for r in recs if r["outcome"] == "ok" and not r.get("text_ok"))
    c["ok"] -= c["ok_wrong_text"]
    c["other"] = n - c["ok"] - c["abstain"] - c["harness_error"]
    secs = [r["seconds"] for r in recs if r["seconds"] is not None]
    by = {}
    for k in ("ok", "abstain"):
        xs = [r["seconds"] for r in recs if r["outcome"] == k and r["seconds"] is not None]
        if xs:
            by[k] = {"n": len(xs), "median": median_ci(xs), "p95": pct(xs, 0.95), "max": round(max(xs), 3),
                     "min": round(min(xs), 3)}
    quarters = [sum(1 for r in recs if r["outcome"] == "abstain" and q * 50 <= r["i"] < (q + 1) * 50)
                for q in range(4)]
    return {
        "cell": meta["cell"], "arm": meta["arm"], "fault": meta["fault"], "n_sidecars": meta["n"], "renders": n,
        "counts": c, "ok_share": round(c["ok"] / n, 4) if n else None, "ok_ci95": wilson(c["ok"], n),
        "abstain_share": round(c["abstain"] / n, 4) if n else None, "abstain_ci95": wilson(c["abstain"], n),
        "time_all": {"median": median_ci(secs), "p95": pct(secs, 0.95), "max": round(max(secs), 3) if secs else None},
        "time_by_outcome": by,
        "abstain_by_quarter": quarters,
        "abstain_timed_out": sum(1 for r in recs if r["outcome"] == "abstain" and r.get("timed_out")),
        "retried": sum(1 for r in recs if "retry_from" in r),
        "retried_from_A": sum(1 for r in recs if r.get("retry_from") == 0),
        "cpu_busy_pct_mean": meta.get("cpu_busy_pct_mean"), "cpu_busy_pct_max": meta.get("cpu_busy_pct_max"),
        "load1_max": meta.get("load1_max"), "wall_s": meta.get("wall_s"),
        "issue_ids_ok": sorted(r["i"] for r in recs) == list(range(plan["renders_per_cell"])),
        "meta_renders_ok": meta.get("renders") == n,
    }


def table(S, plan):
    rows = ["| Cell | Fault | Sidecars | OK | Abstain (95% CI) | Other | Median s (95% CI) | p95 s | Max s | CPU busy % mean / max | Load max |",
            "|:--|:--|--:|--:|:--|--:|:--|--:|--:|:--|--:|"]
    for c in plan["cells"]:
        s = S.get(c["id"])
        if not s:
            rows.append("| %s | %s | %d | not run | | | | | | | |" % (c["id"], c["fault"], c["n"]))
            continue
        m = s["time_all"]["median"]
        rows.append("| %s | %s | %d | %d | %d (%.1f-%.1f%%) | %d | %.2f (%.2f-%.2f) | %.2f | %.2f | %s / %s | %s |" % (
            c["id"], c["fault"], c["n"], s["counts"]["ok"], s["counts"]["abstain"], 100 * s["abstain_ci95"][0],
            100 * s["abstain_ci95"][1], s["counts"]["other"] + s["counts"]["harness_error"], m["median"], m["ci95"][0],
            m["ci95"][1], s["time_all"]["p95"], s["time_all"]["max"], s["cpu_busy_pct_mean"], s["cpu_busy_pct_max"],
            s["load1_max"]))
    return "\n".join(rows) + "\n"


# ------------------------------------------------------------------ hypotheses
def judge(S, rules):
    out = {}

    def have(ids):
        return all(i in S for i in ids)

    def cnt(i, k):
        return S[i]["counts"][k]

    r = rules["H1"]
    out["H1"] = ("supported" if all(cnt(i, "abstain") == 0 and cnt(i, "ok") == 200 for i in r["cells"])
                 else "not supported") if have(r["cells"]) else "not run"
    r = rules["H2"]
    out["H2"] = ("supported" if all(S[i]["abstain_ci95"][0] <= 0.5 <= S[i]["abstain_ci95"][1] for i in r["cells"])
                 else "not supported") if have(r["cells"]) else "not run"
    r = rules["H3"]
    if have(r["cells"]):
        ok = all(S[i]["abstain_ci95"][0] <= 1 / S[i]["n_sidecars"] <= S[i]["abstain_ci95"][1]
                 and all(q > 0 for q in S[i]["abstain_by_quarter"]) for i in r["cells"])
        out["H3"] = "supported (watchdog restart not tested)" if ok else "not supported (watchdog restart not tested)"
    else:
        out["H3"] = "not run"
    r = rules["timeout"]
    if have(r["cells"]):
        ok = all(S[i]["counts"]["abstain"] == S[i]["abstain_timed_out"]
                 and 300 <= S[i]["time_by_outcome"]["abstain"]["min"]
                 and S[i]["time_by_outcome"]["abstain"]["max"] <= 310 for i in r["cells"]
                 if S[i]["counts"]["abstain"])
        out["timeout"] = "supported" if ok else "not supported"
    else:
        out["timeout"] = "not run"
    r = rules["lone"]
    out["lone"] = ("supported" if all(cnt(i, "abstain") == 200 for i in r["cells"]) else "not supported") \
        if have(r["cells"]) else "not run"
    r = rules["F6"]
    out["F6"] = ("supported" if all(cnt(i, "abstain") == 200 and S[i]["time_all"]["median"]["median"] < 5
                                    for i in r["cells"]) else "not supported") if have(r["cells"]) else "not run"
    r = rules["NC1"]
    out["NC1"] = ("pass" if all(cnt(i, "ok") == 200 for i in r["cells"]) else "fail") if have(r["cells"]) else "not run"
    r = rules["NC2"]
    out["NC2"] = ("pass" if all(cnt(i, "abstain") == 200 for i in r["cells"]) else "fail") if have(r["cells"]) else "not run"
    r = rules["NC3"]
    ids = [x for p in r["pairs"] for x in p]
    out["NC3"] = ("pass" if all(cnt(a, "ok") == cnt(b, "ok") and cnt(a, "abstain") == cnt(b, "abstain")
                                for a, b in r["pairs"]) else "fail") if have(ids) else "not run"
    return out


def patch_retry_times(cells_dir):
    """PATCH rule: in the patched F4/F5 cells, renders retried from sidecar A answer in 150-165 s."""
    res = {}
    for cid in ("P-F4-n2", "P-F4-n3", "P-F5-n2"):
        p = os.path.join(cells_dir, cid + ".jsonl")
        if not os.path.exists(p):
            continue
        _, recs = load_cell(p)
        xs = [r["seconds"] for r in recs if r.get("retry_from") == 0]
        res[cid] = {"retried_from_A": len(xs), "min": min(xs) if xs else None, "max": max(xs) if xs else None,
                    "all_ok": all(r["outcome"] == "ok" for r in recs if r.get("retry_from") == 0)}
    return res


# ------------------------------------------------------------------ patch tests from raw records
PATCH_CASES = {
    "T1": lambda r, n: all(x["outcome"] == "ok" for x in r) and n >= 1
    and all(x["seconds"] < 1.0 or 2.0 <= x["seconds"] <= 3.5 for x in r),
    "T2": lambda r, n: all(x["outcome"] == "abstain" and x["timed_out"] and 3.9 <= x["seconds"] <= 5.0 for x in r),
    "T3": lambda r, n: all(x["outcome"] == "ok" for x in r) and max(x["seconds"] for x in r) < 3.0,
    "T3r": lambda r, n: all(x["outcome"] == "ok" for x in r) and n == 0 and max(x["seconds"] for x in r) >= 2.9,
    "T4": lambda r, n: all(x["outcome"] == "ok" and x["seconds"] >= 2.9 for x in r) and n == 0,
    "T5a": lambda r, n: all(x["outcome"] == "ok" for x in r),
    "T5b": lambda r, n: all(x["outcome"] == "ok" for x in r),
    "T5c": lambda r, n: all(x["outcome"] == "ok" for x in r) and n == 0,
    "T6": lambda r, n: all(x["outcome"] in ("ok", "abstain") for x in r) and n == 0,
    "T6r": lambda r, n: all(x["outcome"] in ("ok", "abstain") for x in r) and n == 0,
    "T7": lambda r, n: all(x["outcome"] == "abstain" and x["seconds"] < 2 for x in r),
}


# ------------------------------------------------------------------ word screen
# sha256 of words and two-word phrases that must not appear in this folder (kept as hashes on purpose)
SCREEN = {
    "053ea4804ef1bb33d4a3d6fb024a614b6d257cebc2bc7cd915da9c9522f37ffc",
    "3ea125d0bff386e6754b3782b300016fc79a9cf8f8669c0a5c3db64467ddb681",
    "5eff592cc497fccb48ebfffaca38a83f9167bc1661b4477e1fc1b66b658cd5a0",
    "60965168ce762e949600281ba6d01fee136e5b6e8257b1f216f9025ed324474c",
    "7086a5e04b87f69a2af70092fc9f8205243f75d4bb1afe5f26b102f73b9eff09",
    "7d3194f79e645c42e4396dda38be04766810ec6a00d00aced3ffc2a0a1f1a9ef",
    "8316b399af66208937f9fe28d70a160fa0d26060ab53df53cb5ab55c10eb4cfe",
    "c5f9d8f01eaaecc599699fbc9ada0dd9c4da6a59258bc55d6e464373afc049d5",
    "c70eca6b0f88f44d81a41311647e50fda1ac454ec04ffd442b0eb4743a993131",
    "c857d09db23e6822e3600bc06ad8d58f92ed62bc8efd81c753f77048662cb97d",
    "c9ad8f2cc1294afa0ef22fc2c019ff7243cdd272b2147ddca3f34c5036b05768",
    "e12ce8285efc67c6d93d3a122e2589ed95089bcbb775ba5634d94e2b8385db07",
    "f867b5dcd751fcdfb9289eec3f5c0abd93e5353bb670542a4097215d2ac978c0",
}


def words(text):
    toks = re.findall(r"[a-z0-9]+", text.lower())
    return set(toks) | {a + " " + b for a, b in zip(toks, toks[1:])}


def main():
    write = "--write" in sys.argv
    plan = effective_plan()
    rules = json.load(open(P("prereg", "rules.json")))

    # pre-registration
    check("PREREG.md sha256 equals PREREG.sha256", sha(P("PREREG.md")) == open(P("PREREG.sha256")).read().split()[0])
    check("plan: 26 cells, 200 renders each, client timeout 300 s",
          len(plan["cells"]) == 26 and plan["renders_per_cell"] == 200 and plan["client_timeout_s"] == 300)
    check("amendment A2 applied: one render a second, F2 in 40 rounds of 5",
          plan["issue_interval_s"] == 1.0 and plan["faults"]["F2"]["renders_per_round"] == 5)

    # cells
    S = {}
    for c in plan["cells"]:
        p = P("data", "cells", c["id"] + ".jsonl")
        if os.path.exists(p):
            meta, recs = load_cell(p)
            S[c["id"]] = summarise(meta, recs, plan)
    check("every pre-registered cell has data", len(S) == len(plan["cells"]),
          "%d of %d" % (len(S), len(plan["cells"])))
    for cid, s in S.items():
        check("%s: 200 renders, issue ids 0-199, meta agrees" % cid,
              s["renders"] == 200 and s["issue_ids_ok"] and s["meta_renders_ok"])
        check("%s: no harness errors" % cid, s["counts"]["harness_error"] == 0)
    ab = P("data", "aborted", "R-C0-n1.attempt1.jsonl")
    if os.path.exists(ab):
        meta, recs = load_cell(ab)
        a = summarise(meta, recs, plan)
        check("aborted first attempt (A2) is what the amendment says: 185 ok, 15 WEBPAGE_LOAD_FAILED",
              a["counts"]["ok"] == 185 and a["counts"]["user_error"] == 15)

    verdicts = judge(S, rules)
    verdicts["PATCH_retry_times"] = patch_retry_times(P("data", "cells"))
    pr = verdicts["PATCH_retry_times"]
    pids = rules["PATCH"]["cells"]
    if all(i in S for i in pids):
        ok = all(S[i]["counts"]["abstain"] == 0 and S[i]["counts"]["ok"] == 200 for i in pids) and all(
            v["retried_from_A"] > 0 and v["all_ok"] and 150 <= v["min"] and v["max"] <= 165 for v in pr.values())
        verdicts["PATCH"] = "supported" if ok else "not supported"
    else:
        verdicts["PATCH"] = "not run"

    # A4: the one re-run (P-F3-n2), reported beside the pre-registered verdicts, never in place of them
    rerun = {}
    rp = P("data", "rerun", "P-F3-n2.jsonl")
    if os.path.exists(rp):
        meta, recs = load_cell(rp)
        rerun["P-F3-n2"] = summarise(meta, recs, plan)
        check("A4 re-run P-F3-n2: 200 renders, issue ids 0-199",
              rerun["P-F3-n2"]["renders"] == 200 and rerun["P-F3-n2"]["issue_ids_ok"])
        verdicts["NC3_with_A4_rerun"] = "pass" if (
            rerun["P-F3-n2"]["counts"]["ok"] == S["R-F3-n2"]["counts"]["ok"]
            and rerun["P-F3-n2"]["counts"]["abstain"] == S["R-F3-n2"]["counts"]["abstain"]
            and all(S[a]["counts"]["ok"] == S[b]["counts"]["ok"] for a, b in rules["NC3"]["pairs"] if b != "P-F3-n2")
        ) else "fail"
    if "P-F3-n2" in S:
        _, recs = load_cell(P("data", "cells", "P-F3-n2.jsonl"))
        verdicts["P-F3-n2_failures"] = {
            "abstain_after_healthy_sidecar_5xx_or_read_error": sum(
                1 for r in recs if r["outcome"] == "abstain" and r.get("retry_from") == 1),
            "abstain_after_stub_500_then_healthy_failed": sum(
                1 for r in recs if r["outcome"] == "abstain" and r.get("retry_from") == 0),
            "abstain_without_retry": sum(1 for r in recs if r["outcome"] == "abstain" and "retry_from" not in r),
            "page_load_failed": sum(1 for r in recs if r["outcome"] == "user_error"),
            "any_timed_out": sum(1 for r in recs if r.get("timed_out")),
            "ok_by_quarter": [sum(1 for r in recs if r["outcome"] == "ok" and q * 50 <= r["i"] < (q + 1) * 50)
                              for q in range(4)],
        }
    pf5 = P("data", "cells", "P-F5-n2.jsonl")
    if os.path.exists(pf5):
        _, recs = load_cell(pf5)
        xs = [r["seconds"] for r in recs if r.get("retry_from") == 0]
        verdicts["P-F5-n2_retried_over_165s"] = {"over": sum(1 for x in xs if x > 165), "of": len(xs)}

    summary = {"cells": S, "verdicts": verdicts, "rerun_A4": rerun}
    tbl = table(S, plan)
    if write:
        os.makedirs(P("results"), exist_ok=True)
        json.dump(summary, open(P("results", "summary.json"), "w"), indent=1, sort_keys=True)
        open(P("results", "table.md"), "w").write(tbl)
        print("wrote results/summary.json and results/table.md")
    if os.path.exists(P("results", "summary.json")):
        check("results/summary.json equals what data/ gives",
              json.load(open(P("results", "summary.json"))) == json.loads(json.dumps(summary, sort_keys=True)))
        check("results/table.md equals what data/ gives", open(P("results", "table.md")).read() == tbl)
        if os.path.exists(P("RESULTS.md")):
            check("RESULTS.md carries the table verbatim", tbl.strip() in open(P("RESULTS.md")).read())
    for k in ("H1", "H2", "H3", "timeout", "lone", "F6", "PATCH"):
        RESULTS.append(("verdict %s" % k, "INFO", verdicts[k]))
    for k in ("NC1", "NC2"):
        check("negative control %s" % k, verdicts[k] == "pass", verdicts[k])
    # NC3 failed as pre-registered (P-F3-n2); the check below asserts that the record says so, and the
    # re-run (A4) result is reported beside it.
    RESULTS.append(("negative control NC3 (pre-registered cells)", "INFO", verdicts["NC3"]))
    RESULTS.append(("negative control NC3 with the A4 re-run of P-F3-n2", "INFO",
                    verdicts.get("NC3_with_A4_rerun", "no re-run")))
    if os.path.exists(P("RESULTS.md")):
        txt = open(P("RESULTS.md")).read()
        check("RESULTS.md states every verdict as computed",
              all(("**%s: %s**" % (k, verdicts[k])) in txt for k in ("H1", "H2", "H3", "PATCH", "NC1", "NC2", "NC3")))

    # patch tests, from their raw records
    pt = P("data", "patch_tests.json")
    if os.path.exists(pt):
        d = json.load(open(pt))
        for case in d["cases"]:
            f = PATCH_CASES.get(case["id"])
            check("patch test %s (%s) re-judged from its records" % (case["id"], case["what"][:60]),
                  f is not None and f(case["renders"], case["retries_logged"]) and case["passed"])
        check("patch tests: all 11 cases present", sorted(c["id"] for c in d["cases"]) == sorted(PATCH_CASES))
    else:
        check("patch tests recorded", False, "data/patch_tests.json missing")
    pf = P("patch", "genvm-web-default.patched.lua")
    check("patch file and diff agree (every added line of the diff is in the patched file)",
          all(ln[1:] in open(pf).read() for ln in open(P("patch", "0001-web-retry-a-timed-out-render-on-the-next-webdriver.patch"))
              if ln.startswith("+") and not ln.startswith("+++")))
    check("unpatched copy is the rc19 release file (sha256 54c8d3c2...)",
          sha(P("patch", "genvm-web-default.rc19.lua")) == plan["pins"]["release_lua_sha256"])

    # operator tests
    r = subprocess.run([sys.executable, "-I", P("operator", "tests", "test_operator.py")], capture_output=True, text=True)
    for ln in r.stdout.splitlines():
        status, _, name = ln.partition(" ")
        if status == "SKIP":
            skip("operator: " + name.strip(), "")
        else:
            check("operator: " + name.strip(), status == "PASS")

    # glv-chaos patch
    rec = open(P("data", "chaos_tests.txt")).read().strip() if os.path.exists(P("data", "chaos_tests.txt")) else ""
    check("glv-chaos patch: recorded run passed (151 tests: 145 existing + 6 new)", re.match(r"151 passed", rec) is not None, rec)
    kit = os.path.dirname(os.path.dirname(ROOT))
    if "--run-chaos" in sys.argv:
        have = shutil.which("git") and os.path.isdir(os.path.join(kit, "tools", "chaos")) and subprocess.run(
            [sys.executable, "-c", "import pytest, yaml"], capture_output=True).returncode == 0
        if have:
            out = subprocess.run(["bash", P("chaos", "run_tests.sh"), kit], capture_output=True, text=True).stdout
            check("glv-chaos patch: re-run now", "151 passed" in out, out.strip()[-80:])
        else:
            skip("glv-chaos patch: re-run now", "needs git, pytest, PyYAML and the kit's tools/chaos")
    else:
        skip("glv-chaos patch: re-run now", "pass --run-chaos to re-run (needs pytest and PyYAML)")
    skip("measurement re-run", "needs the rc19 release, Chromium and node: scripts/run_cells.py, scripts/test_patch.py")

    # word screen
    bad = []
    for base, _, files in os.walk(ROOT):
        if "__pycache__" in base:
            continue
        for f in files:
            p = os.path.join(base, f)
            try:
                txt = open(p, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            hits = {hashlib.sha256(w.encode()).hexdigest() for w in words(txt)} & SCREEN
            if hits:
                bad.append(os.path.relpath(p, ROOT))
    check("word screen (%d hashed terms)" % len(SCREEN), not bad, ", ".join(bad))

    # manifest
    if os.path.exists(P("MANIFEST.sha256")):
        okm, missing = True, []
        for ln in open(P("MANIFEST.sha256")):
            h, f = ln.split(None, 1)
            f = f.strip()
            if not os.path.exists(P(f)) or sha(P(f)) != h:
                okm = False
                missing.append(f)
        check("MANIFEST.sha256 matches", okm, ", ".join(missing[:5]))
    else:
        check("MANIFEST.sha256 present", False)

    for name, status, detail in RESULTS:
        print("%-5s %s%s" % (status, name, (": " + detail) if detail else ""))
    n_pass = sum(1 for _, s, _ in RESULTS if s == "PASS")
    n_fail = sum(1 for _, s, _ in RESULTS if s == "FAIL")
    n_skip = sum(1 for _, s, _ in RESULTS if s == "SKIP")
    print("\n%d/%d checks passed, %d skipped" % (n_pass, n_pass + n_fail, n_skip))
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
