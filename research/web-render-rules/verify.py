"""Re-derive every number in RESULTS.md from data/, offline, with the standard library only.

python3 -I verify.py            # check: re-derive and compare with results/verdicts.json, run the controls
python3 -I verify.py --write    # (re)write results/verdicts.json from data/

The scoring rules are the ones frozen in prereg/rules.json (committed with PREREG.md before any transaction).
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
P = lambda *a: os.path.join(ROOT, *a)  # noqa: E731
CAUSES = ("WEBPAGE_LOAD_FAILED", "SCHEMA_FORBIDDEN", "MALFORMED_URL", "PORT_FORBIDDEN", "TLD_FORBIDDEN",
          "READING_BODY", "STATUS_NOT_OK", "WEBDRIVER_UNAVAILABLE")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def load_runs_studionet():
    raw = json.load(open(P("data", "studionet", "runs.json")))
    out = {}
    for s in raw:
        r = json.loads(s)
        out.setdefault(r["rule"], []).append(r["obs"])
    return out


def load_runs_local():
    d = json.load(open(P("data", "local", "arm_L_abb71bf.json")))
    return {r["rule"]: [r["obs"]] for r in d["runs"]}


def outcome(o):
    """(ok, causes, status) for one record, from either arm."""
    if o.get("ok"):
        return True, [], None
    causes = list(o.get("causes") or [])
    status = o.get("status")
    err = o.get("err") or ""
    if not causes and err:
        m = re.search(r"'causes': \[([^\]]*)\]", err)
        causes = re.findall(r"'([A-Z_]+)'", m.group(1)) if m else [c for c in CAUSES if c in err]
    if status is None and err:
        m = re.search(r"'status': (\d{3})", err)
        status = int(m.group(1)) if m else None
    return False, causes, status


def text_of(o):
    return o.get("text") if o.get("text") is not None else None


def run_check(c, obs, local_obs=None):
    """Returns (passed, note)."""
    o = obs[c["obs"]] if c["obs"] < len(obs) else None
    if o is None:
        return False, "record missing"
    ok, causes, status = outcome(o)
    if "ok" in c:
        return ok == c["ok"], "ok=%s" % ok
    if "error_cause" in c:
        good = (not ok) and c["error_cause"] in causes and ("status" not in c or status == c["status"])
        return good, "causes=%s status=%s" % (causes, status)
    if "png" in c:
        return (o.get("png_w"), o.get("png_h")) == tuple(c["png"]), "png=%sx%s" % (o.get("png_w"), o.get("png_h"))
    if "equals_arm_L" in c:
        k = c["equals_arm_L"]
        lo = local_obs[c["obs"]] if local_obs else None
        return bool(lo) and o.get(k) == lo.get(k), "%s %s vs L %s" % (k, str(o.get(k))[:12], str((lo or {}).get(k))[:12])
    t = text_of(o)
    if t is None:
        return False, "no text"
    if "regex" in c:
        m = re.search(c["regex"], t)
        if not m:
            return False, "no match"
        v = int(m.group(1))
        if "range" in c:
            return c["range"][0] <= v <= c["range"][1], "value=%d" % v
        return True, "value=%d" % v
    good, notes = True, []
    for s in c.get("contains", []):
        if s not in t:
            good = False
            notes.append("missing %r" % s[:30])
    for s in c.get("absent", []):
        if s in t:
            good = False
            notes.append("present %r" % s[:30])
    if c.get("lines_trimmed"):
        bad = [ln for ln in t.split("\n") if ln != ln.strip()]
        good &= not bad
        notes.append("untrimmed lines=%d" % len(bad))
    if c.get("no_inner_runs"):
        bad = [ln for ln in t.split("\n") if re.search(r"\s\s", ln)]
        good &= not bad
        notes.append("lines with whitespace runs=%d" % len(bad))
    if "max_newline_run" in c:
        runs = [len(x) for x in re.findall(r"\n+", t)] or [0]
        good &= max(runs) <= c["max_newline_run"]
        notes.append("longest newline run=%d" % max(runs))
    return good, "; ".join(notes)


def score(rules, runs, local=None):
    out = {}
    for rid, spec in sorted(rules["rules"].items()):
        rs = runs.get(rid)
        if not rs:
            out[rid] = {"verdict": "DIFFERS", "checks": [{"passed": False, "note": "no record"}]}
            continue
        obs = rs[-1]
        lob = (local or {}).get(rid, [None])[-1]
        if spec["score"] == "not_provoked":
            rec = [dict(zip(("passed", "note"), run_check(c, obs, lob))) for c in spec.get("record", [])]
            out[rid] = {"verdict": "NOT_PROVOKED", "record": rec}
            continue
        res = [dict(zip(("passed", "note"), run_check(c, obs, lob))) for c in spec["checks"]]
        out[rid] = {"verdict": "HELD" if all(r["passed"] for r in res) else "DIFFERS", "checks": res}
    return out


def controls(runs, local):
    t = sorted({r[-1][0].get("sha256") for r in runs.values()})
    h = sorted({r[-1][1].get("sha256") for r in runs.values()})
    ok_all = all(r[-1][0].get("ok") and r[-1][1].get("ok") for r in runs.values())
    l_text = local["R01"][0][0].get("sha256")
    r10 = runs.get("R10", [[{}] * 5])[-1]
    return {"transactions_with_control": len(runs), "control_text_distinct_sha256": len(t),
            "control_html_distinct_sha256": len(h), "all_control_renders_ok": ok_all,
            "control_text_equals_arm_L": t == [l_text],
            "r10_http_equals_control_text": len(r10) > 4 and r10[4].get("sha256") == (t[0] if t else None)}


def compare_arms(runs, local):
    """Secondary (not part of any verdict): does each studionet record equal arm L's, by sha256 or outcome?"""
    rows = []
    for rid in sorted(runs):
        s, lo = runs[rid][-1], local.get(rid, [[]])[-1]
        for i, (a, b) in enumerate(zip(s, lo)):
            oa, ob = outcome(a), outcome(b)
            if oa[0] and ob[0]:
                same = a.get("sha256") == b.get("sha256")
            else:
                same = (oa[0] == ob[0]) and sorted(oa[1]) == sorted(ob[1]) and oa[2] == ob[2]
            rows.append({"rule": rid, "obs": i, "same": same,
                         "studionet": a.get("sha256", "")[:16] or "%s/%s" % (oa[1], oa[2]),
                         "arm_L": b.get("sha256", "")[:16] or "%s/%s" % (ob[1], ob[2])})
    return rows


def derive():
    rules = json.load(open(P("prereg", "rules.json")))
    local = load_runs_local()
    runs = load_runs_studionet()
    run = json.load(open(P("data", "studionet", "run.json")))
    s = score(rules, runs, local)
    L = score(rules, local, local)
    held = sum(1 for v in s.values() if v["verdict"] == "HELD")
    txs = [st for st in run["steps"] if st.get("kind") in ("transaction", "faucet")]
    return {
        "studionet": s,
        "arm_L": {k: v["verdict"] for k, v in L.items()},
        "held": held,
        "differs": sorted(k for k, v in s.items() if v["verdict"] == "DIFFERS"),
        "not_provoked": sorted(k for k, v in s.items() if v["verdict"] == "NOT_PROVOKED"),
        "H1_supported": held >= rules["hypothesis"]["pass_if_held_at_least"],
        "controls": controls(runs, local),
        "arm_comparison": compare_arms(runs, local),
        "transactions": [{"name": st["name"], "tx": st.get("tx"), "status": st.get("status"),
                          "result": st.get("result"), "error": bool(st.get("error"))} for st in txs],
        "transaction_count": len(txs),
        "final_status": {r["name"]: r["status"] for r in json.load(open(P("data", "studionet", "tx_status.json")))["rows"]},
    }


def main():
    d = derive()
    if "--write" in sys.argv:
        os.makedirs(P("results"), exist_ok=True)
        json.dump(d, open(P("results", "verdicts.json"), "w"), indent=1, sort_keys=True)
        print("wrote results/verdicts.json")
    saved = json.load(open(P("results", "verdicts.json")))
    check("verdicts.json re-derives from data/", saved == json.loads(json.dumps(d, sort_keys=True)))
    rules = json.load(open(P("prereg", "rules.json")))
    for rid in sorted(rules["rules"]):
        check("arm L (abb71bf source build) %s: %s" % (rid, d["arm_L"][rid]),
              d["arm_L"][rid] in ("HELD", "NOT_PROVOKED"))
    c = d["controls"]
    check("NC1 control text identical in all %d transactions" % c["transactions_with_control"],
          c["control_text_distinct_sha256"] == 1 and c["all_control_renders_ok"])
    check("NC1 control html identical in all %d transactions" % c["transactions_with_control"],
          c["control_html_distinct_sha256"] == 1)
    check("NC2 control text equals arm L", c["control_text_equals_arm_L"])
    check("NC3 control over http equals control text", c["r10_http_equals_control_text"])
    check("transactions within hard cap 16 (%d)" % d["transaction_count"], d["transaction_count"] <= 16)
    # pre-registration: PREREG.md hash and the frozen files it lists
    pre = open(P("PREREG.md"), encoding="utf-8").read()
    rec = open(P("PREREG.sha256")).read().split()[0]
    check("PREREG.md sha256 matches PREREG.sha256", sha(P("PREREG.md")) == rec)
    frozen = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|", pre, re.M)
    bad = [f for f, h in frozen if not os.path.exists(P(f)) or sha(P(f)) != h]
    check("%d frozen files unchanged since PREREG.md" % len(frozen), frozen and not bad, ",".join(bad))
    run = json.load(open(P("data", "studionet", "run.json")))
    dep = next(st for st in run["steps"] if st["name"] == "deploy")
    check("deployed contract is contracts/render_rules_probe.py",
          dep.get("contract_sha256") == sha(P("contracts", "render_rules_probe.py")))
    # manifest
    man = [ln.split("  ", 1) for ln in open(P("MANIFEST.sha256")).read().splitlines() if ln.strip()]
    badm = [f for h, f in man if not os.path.exists(P(f)) or sha(P(f)) != h]
    check("MANIFEST.sha256: %d files" % len(man), not badm, ",".join(badm[:5]))
    n_ok = sum(1 for _, ok, _ in RESULTS if ok)
    for name, ok, det in RESULTS:
        print(("PASS " if ok else "FAIL ") + name + (("  [" + det + "]") if det and not ok else ""))
    print("verify: %d/%d" % (n_ok, len(RESULTS)))
    print("H1 (>= 9 of 11 held): %s, held %d, differs %s, not provoked %s" % (
        "supported" if d["H1_supported"] else "not supported", d["held"], d["differs"], d["not_provoked"]))
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
