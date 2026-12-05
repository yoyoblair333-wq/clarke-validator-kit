"""Independent re-derivation of every number in this folder from the raw records. Standard library only, offline.

    python3 -I verify.py            # all checks; exit status 0 only if every check passes

It shares no counting or statistics code with scripts/analyze.py: it re-reads data/sample.jsonl (the reduced raw
receipts), re-runs the two frozen classifiers (after checking their SHA-256 against prereg.sha256, which was committed
before sampling), recounts, recomputes the Wilson intervals and Cohen's kappa with its own code, and compares with
data/results.json and data/labels.csv. It also re-checks the controls, the anchor set (whose input files it re-hashes
in the sibling studies' folders), the reproducer run, the request budget, and MANIFEST.sha256. Negative controls at the
end corrupt a copy of the data and require the checks to fail.
"""
import base64
import csv
import hashlib
import importlib.util
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    return bool(ok)


def sha_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def load_mod(rel):
    spec = importlib.util.spec_from_file_location(rel.replace("/", "_")[:-3], os.path.join(HERE, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def jl(rel):
    return [json.loads(l) for l in open(os.path.join(HERE, rel)) if l.strip()]


def wil(k, n):
    if not n:
        return [None, None]
    z = 1.959963984540054
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(mid - half, 4), round(mid + half, 4)]


def cohen(a, b):
    n = len(a)
    cats = set(a) | set(b)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return round((po - pe) / (1 - pe), 4)


def derive(sample, P, S, flags):
    """Return the headline numbers, computed afresh."""
    out = {"executed": 0, "errors": 0, "group": {}, "fine": {}, "pairs": [], "null_code": 0, "cerr": 0,
           "kit_err": 0, "by_sender": {}, "hashes": []}
    for r in sample:
        if r.get("empty_page"):
            continue
        f, g, _ = P.classify(r)
        if g == "NOT_EXECUTED":
            continue
        out["executed"] += 1
        if g == "NO_ERROR":
            continue
        out["errors"] += 1
        out["hashes"].append(r["hash"])
        out["group"][g] = out["group"].get(g, 0) + 1
        out["fine"][f] = out["fine"].get(f, 0) + 1
        out["pairs"].append((g, S.classify(r)[1]))
        code = (r.get("leader") or {}).get("error_code")
        out["null_code"] += 0 if code else 1
        out["cerr"] += 1 if code == "CONTRACT_ERROR" else 0
        out["kit_err"] += 1 if flags.get(r["hash"]) else 0
        out["by_sender"].setdefault(r["from"], []).append(g)
    return out


def main():
    # 1. frozen classifiers are the pre-registered ones
    pre = {}
    for line in open(os.path.join(HERE, "prereg.sha256")):
        h, p = line.split()
        pre[p] = h
    for p in ("classify/primary.py", "classify/secondary.py", "scripts/sample.py", "scripts/anchors.py"):
        check(f"frozen file unchanged since pre-registration: {p}", sha_file(os.path.join(HERE, p)) == pre[p])
    P = load_mod("classify/primary.py")
    S = load_mod("classify/secondary.py")

    res = json.load(open(os.path.join(HERE, "data", "results.json")))
    frame = json.load(open(os.path.join(HERE, "data", "frame.json")))
    sample = jl("data/sample.jsonl")
    flags = json.load(open(os.path.join(HERE, "data", "kit_sender_flags.json")))

    # 2. the sample is the pre-registered draw
    import random
    idx = random.Random(frame["seed"]).sample(range(1, frame["N"] + 1), frame["n"])
    check("seed is SHA-256('why-leaders-fail/item-37/2026-12-05') mod 2^63",
          frame["seed"] == int(hashlib.sha256(b"why-leaders-fail/item-37/2026-12-05").hexdigest(), 16) % (2 ** 63))
    check("sample holds exactly the drawn frame indices, each once",
          sorted(r["frame_index"] for r in sample) == sorted(idx), f"{len(sample)} records")
    check("frame did not drift during sampling (every read saw the same N)",
          all(r.get("frame_total_now") == frame["N"] for r in sample), str(frame["N"]))
    hs = [r["hash"] for r in sample if r.get("hash")]
    check("no transaction hash appears twice", len(hs) == len(set(hs)))
    check("every non-empty sampled record has a 66-character transaction hash",
          all(isinstance(h, str) and len(h) == 66 and h.startswith("0x") for h in hs))

    # 3. headline numbers
    d = derive(sample, P, S, flags)
    check("executed transactions", d["executed"] == res["executed"], str(d["executed"]))
    check("leader errors", d["errors"] == res["leader_errors"], str(d["errors"]))
    check("error-rate Wilson interval", wil(d["errors"], d["executed"]) == res["error_rate"]["ci95"],
          str(wil(d["errors"], d["executed"])))
    for g, v in res["groups"].items():
        k = d["group"].get(g, 0)
        check(f"group {g}: count and interval", k == v["k"] and wil(k, d["errors"]) == v["ci95"], f"{k}")
    for f, v in res["fine"].items():
        check(f"class {f}: count and interval", d["fine"].get(f, 0) == v["k"] and
              wil(v["k"], d["errors"]) == v["ci95"], str(v["k"]))
    check("no class missing from results", set(d["fine"]) == set(res["fine"]))
    builder = sum(d["group"].get(g, 0) for g in ("CALLER", "CONTRACT", "SENDER_FEES"))
    check("builder-preventable share", builder == res["builder_preventable"]["k"] and
          wil(builder, d["errors"]) == res["builder_preventable"]["ci95"], f"{builder}/{d['errors']}")
    lb, ub = wil(builder, d["errors"])
    h1 = "supported" if lb > 0.5 else ("rejected" if ub < 0.5 else "inconclusive")
    check("H1 verdict re-derived", h1 == res["hypotheses"]["H1"], h1)
    strong = builder + d["group"].get("INTENDED", 0)
    h1s = "supported" if strong / d["errors"] >= 0.8 and wil(strong, d["errors"])[0] >= 0.7 else "not supported"
    check("H1s verdict re-derived", h1s == res["hypotheses"]["H1s"], h1s)
    acc, n_cls = 0, 0
    for k in sorted(d["fine"].values(), reverse=True):
        acc += k
        n_cls += 1
        if acc / d["errors"] >= 0.8:
            break
    check("H2: classes needed to cover 80%", n_cls == len(res["coverage_80"]), str(n_cls))
    check("H3: Studio error_code null count", d["null_code"] == res["studio_code_null"]["k"], str(d["null_code"]))
    check("H3: CONTRACT_ERROR never seen", d["cerr"] == res["studio_code_CONTRACT_ERROR"] == 0)
    a = [x for x, _ in d["pairs"]]
    b = [y for _, y in d["pairs"]]
    check("Cohen's kappa (groups) re-derived", cohen(a, b) == res["kappa_groups"], str(cohen(a, b)))
    sw = {}
    for s, gs in d["by_sender"].items():
        for g in gs:
            sw[g] = sw.get(g, 0) + 1 / len(gs)
    swb = sum(sw.get(g, 0) for g in ("CALLER", "CONTRACT", "SENDER_FEES")) / len(d["by_sender"])
    check("sender-weighted builder share", abs(swb - res["sender_weighted_builder"]) < 1e-4, f"{swb:.4f}")
    check("kit-sender errors flagged", d["errors"] - d["kit_err"] == res["non_kit_errors"], str(d["kit_err"]))

    # 4. labels.csv matches a fresh classification, row by row
    rows = list(csv.DictReader(open(os.path.join(HERE, "data", "labels.csv"))))
    byhash = {r["hash"]: r for r in sample if r.get("hash")}
    mism = 0
    for row in rows:
        r = byhash.get(row["hash"])
        if r is None:
            continue
        f, g, _ = P.classify(r)
        mism += (row["fine"] != f) + (row["group"] != g)
    check("labels.csv agrees with a fresh classification of every record", mism == 0 and len(rows) == len(sample),
          f"{len(rows)} rows")

    # 5. NC1 known successes, NC2 anchors, NC4 synthetic
    ctl = jl("data/controls.jsonl")
    ok = sum(1 for r in ctl if P.classify(r)[0] == "NO_ERROR" and S.classify(r)[0] == "NO_ERROR")
    check("NC1: 20/20 known-successful kit transactions classify NO_ERROR (both classifiers)",
          ok == 20 and len(ctl) == 20, f"{ok}/{len(ctl)}")
    anc = json.load(open(os.path.join(HERE, "data", "anchors.json")))
    same = all(sha_file(os.path.join(KIT, p)) == h for p, h in anc["inputs"].items())
    check("NC2: anchor input files in the sibling studies are unchanged", same, f"{len(anc['inputs'])} files")
    A = load_mod("scripts/anchors.py")  # frozen; rebuilds the receipts from the cited files
    rebuilt = [a for a in A.dmf_records() + A.lint_records() if a["label"] is not None]
    check("NC2: rebuilt anchors match the stored label list",
          [(a["source"], a["case"], a["tx"], a["label"]) for a in rebuilt] ==
          [(a["source"], a["case"], a["tx"], a["label"]) for a in anc["anchors"]], f"{len(rebuilt)} anchors")
    anc["anchors"] = rebuilt
    fails = [a for a in anc["anchors"] if a["label"] != "NO_ERROR"]
    succ = [a for a in anc["anchors"] if a["label"] == "NO_ERROR"]
    fok = sum(1 for a in fails if P.classify(a["rec"])[0] == a["label"])
    sok = sum(1 for a in succ if P.classify(a["rec"])[0] == "NO_ERROR")
    check("NC2: designed failures classified as designed (>= 95%)", fok / len(fails) >= 0.95, f"{fok}/{len(fails)}")
    check("NC2: anchor successes classified NO_ERROR (100%)", sok == len(succ), f"{sok}/{len(succ)}")

    def e(k, m, s=""):
        return {"leader": {"execution_result": "ERROR", "result_b64": base64.b64encode(bytes([k]) + m.encode()).decode(),
                           "stderr": s}}
    tb = ("Traceback (most recent call last):\n  File \"/contract.py\", line 3, in f\n    x\n"
          "json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)\n")
    check("NC4: exit_code with empty stderr is UNCLASSIFIABLE", P.classify(e(2, "exit_code 1"))[0] == "UNCLASSIFIABLE")
    check("NC4: no leader receipt is NOT_EXECUTED", P.classify({})[0] == "NOT_EXECUTED")
    check("NC4: 'vm error: exit_code 1' + JSONDecodeError is MODEL_OUTPUT_PARSE",
          P.classify(e(1, "vm error: exit_code 1", tb))[0] == "MODEL_OUTPUT_PARSE")

    # 6. reproducers (NC3)
    rp = os.path.join(HERE, "data", "repro_run.json")
    if os.path.exists(rp):
        run = json.load(open(rp))
        cases = run["cases"]
        good = 0
        for c in cases:
            rr = c["repro"]["record"]
            fx = c["fixed"]["record"]
            ok_r = P.classify(rr)[0] == c["class"]
            ok_f = P.classify(fx)[0] == "NO_ERROR"
            good += ok_r and ok_f
            check(f"NC3 {c['class']}: reproducer shows the class, fixed twin is NO_ERROR", ok_r and ok_f,
                  f"{c['repro']['tx'][:12]}… / {c['fixed']['tx'][:12]}…")
        check("NC3: transactions sent within the 25 budget", run["transactions_sent"] <= 25,
              str(run["transactions_sent"]))
    else:
        check("NC3: reproducer run recorded", False, "data/repro_run.json missing")

    # 6b. post-hoc prefix split, recounted
    cnt = {}
    for r in sample:
        if P.classify(r)[0] != "DELIBERATE_REVERT":
            continue
        m = base64.b64decode(r["leader"]["result_b64"])[1:].decode("utf-8", "replace")
        k = "none"
        for p_ in ("[EXPECTED]", "[EXTERNAL]", "[TRANSIENT]", "[LLM_ERROR]"):
            if m.startswith(p_) or m.startswith(p_[1:-1] + ":"):
                k = p_
                break
        cnt[k] = cnt.get(k, 0) + 1
    ph = res["posthoc"]["revert_prefixes"]
    check("post hoc: revert prefix counts recounted", all(ph[k]["k"] == cnt.get(k, 0) for k in ph),
          ", ".join(f"{k} {cnt.get(k, 0)}" for k in ph))

    # 6c. the docs page's decoding snippet, applied to the reproducers' real receipts
    if os.path.exists(rp):
        okd = 0
        for c in run["cases"]:
            raw = base64.b64decode(c["repro"]["record"]["leader"]["result_b64"])
            want = 1 if c["class"] == "DELIBERATE_REVERT" else 2
            okd += raw[0] == want
        check("docs snippet: result byte 0 is 1 for the UserError reproducer and 2 for the VM-error reproducers",
              okd == len(run["cases"]), f"{okd}/{len(run['cases'])}")
    page = open(os.path.join(HERE, "docs_patch", "why-did-my-transaction-fail.mdx")).read()
    patch = open(os.path.join(HERE, "docs_patch", "genlayer-docs-264e880.patch")).read()
    added = "\n".join(l[1:] for l in patch.split("diff --git a/pages/developers/why-did-my-transaction-fail.mdx")[1]
                      .split("\n") if l.startswith("+") and not l.startswith("+++"))
    check("docs patch carries the page exactly as in docs_patch/", added.strip() == page.strip())
    codes = ["LLM_RATE_LIMITED", "LLM_NO_PROVIDER", "LLM_PROVIDER_ERROR", "LLM_INVALID_API_KEY", "LLM_INVALID_PROMPT",
             "LLM_TIMEOUT", "WEB_REQUEST_FAILED", "WEB_TLD_FORBIDDEN", "GENVM_TIMEOUT", "CONTRACT_ERROR", "INTERNAL_ERROR"]
    check("docs page maps all 11 Studio error codes", all(f"| `{c}` |" in page for c in codes))

    # 7. budget
    reqs = jl("data/requests.jsonl")
    nread = sum(1 for r in reqs if r.get("kind") == "read")
    check("read budget: at most 1,000 logged reads", nread <= 1000, str(nread))

    # 8. manifest
    man = os.path.join(HERE, "MANIFEST.sha256")
    bad = 0
    n = 0
    for line in open(man):
        h, p = line.split(None, 1)
        p = p.strip()
        n += 1
        if not os.path.exists(os.path.join(HERE, p)) or sha_file(os.path.join(HERE, p)) != h:
            bad += 1
    check("MANIFEST.sha256 matches every listed file", bad == 0, f"{n} files")

    # 9. negative controls on the verifier itself
    tampered = [dict(r) for r in sample]
    for r in tampered:
        if r.get("leader") and r["leader"].get("execution_result") == "ERROR":
            r["leader"] = dict(r["leader"], execution_result="SUCCESS")
            break
    d2 = derive(tampered, P, S, flags)
    check("negative control: flipping one error to SUCCESS changes the error count", d2["errors"] != res["leader_errors"])
    check("negative control: a wrong interval is detected", wil(d["errors"] + 1, d["executed"]) != res["error_rate"]["ci95"])
    check("negative control: kappa of a shuffled second labelling differs",
          cohen(a, b[1:] + b[:1]) != res["kappa_groups"] if len(set(b)) > 1 else True)

    n_fail = sum(1 for _, ok, _ in RESULTS if not ok)
    print(f"\n{len(RESULTS) - n_fail}/{len(RESULTS)} checks pass")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
