#!/usr/bin/env python3
"""Independent check of this folder. Standard library only; no network unless --fetch-docs.

    python3 -I verify.py --docs <genlayer-docs checkout at 264e880>   # full check
    python3 -I verify.py --fetch-docs     # shallow-fetches the pinned docs commit with git first
    python3 -I verify.py                  # everything except the re-extraction
    python3 -I verify.py --selftest       # negative controls NC3 and NC4 (must be detected)

Re-implements, without importing scripts/: the extraction rule, the step judge and the outcome
rule, and re-derives every number in results/results.json from the raw logs in data/.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PIN = "264e880c4b432e29166db62d8d6d6266b65ebfd5"
DOCS_URL = "https://github.com/genlayerlabs/genlayer-docs.git"
AMENDED = {"scripts/common.py", "scripts/direct_block.py", "scripts/run_lint.py",  # amendment 1
           "scripts/run_studionet.py"}  # amendment 2
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# ---------------------------------------------------------------- extraction (own implementation)
FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*(\S*)(.*)$")


def extract(root):
    files = []
    for dp, dn, fn in os.walk(os.path.join(root, "pages")):
        files += [os.path.join(dp, f) for f in fn if f.endswith(".md") or f.endswith(".mdx")]
    files.sort(key=lambda p: os.path.relpath(p, root))
    blocks = []
    for p in files:
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        lines = open(p, encoding="utf-8").read().split("\n")
        i = 0
        while i < len(lines):
            m = FENCE.match(lines[i])
            if not m:
                i += 1
                continue
            ind, fence, lang = m.group(1), m.group(2), m.group(3)
            j = i + 1
            while j < len(lines):
                s = lines[j].strip()
                if len(s) >= len(fence) and set(s) == {fence[0]}:
                    break
                j += 1
            body = lines[i + 1:j]
            if lang.lower() in ("py", "python") and any("gl.Contract" in x for x in body):
                k = len(ind)
                body = [x[k:] if x[:k].strip() == "" else x for x in body]
                text = "\n".join(body).rstrip("\n") + "\n"
                blocks.append({"id": "B%02d" % (len(blocks) + 1), "file": rel, "first_line": i + 2, "last_line": j,
                               "kind": "complete" if any("Depends" in x for x in body[:3]) else "fragment",
                               "sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text})
            i = j + 1
    return blocks


# ---------------------------------------------------------------- judge and outcome (own implementation)
def is_addr(s):
    return isinstance(s, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", s) is not None


def judge(e, obs, sender=None):
    ok, v = obs.get("ok"), obs.get("value")
    if "error" in e:
        return not ok
    if not ok:
        return False
    k = next(iter(e))
    x = e[k]
    if k == "success":
        return True
    if k == "eq":
        return v == x
    if k == "contains":
        return isinstance(v, str) and x in v
    if k == "nonempty_str":
        return isinstance(v, str) and bool(v.strip())
    if k == "in":
        return v in x
    if k == "is_none":
        return v is None
    if k == "len":
        if isinstance(v, dict) and list(v) == ["$hex"]:
            return len(v["$hex"]) == 2 * x
        return isinstance(v, (list, dict, str)) and len(v) == x
    if k == "dict_eq_sender":
        return v == {sender: x}
    if k == "field_eq":
        return isinstance(v, dict) and v.get(x[0]) == x[1]
    if k == "addr_list_len":
        return isinstance(v, list) and len(v) == x and all(is_addr(a) for a in v)
    raise ValueError(k)


def txc(r):
    if r is None:
        return None
    if r.get("send_error"):
        return "REJECTED"
    if r.get("status") in ("ACCEPTED", "FINALIZED"):
        return "OK" if r.get("exec") == "FINISHED_WITH_RETURN" else "ERROR"
    return "NOCONS"


def outcome(case_steps, job, after=None):
    d = txc(job.get("deploy"))
    if d is None:
        return "NOT_RUN"
    if d != "OK":
        return "DEPLOY_NO_CONSENSUS" if d == "NOCONS" else "DEPLOY_FAIL"
    for i, s in enumerate(case_steps):
        r = job["steps"].get("s%d" % i)
        if r is None or r.get("skipped"):
            return "NOT_RUN"
        if s["op"] == "write":
            c = txc(r)
            if c == "NOCONS":
                return "NO_CONSENSUS"
            want_err = "error" in s["expect"]
            if want_err and c == "OK":
                return "MISMATCH"
            if not want_err and c != "OK":
                return "CALL_FAIL"
        elif not judge(s["expect"], r, r.get("sender")):
            return "READ_FAIL" if (not r.get("ok") and "error" not in s["expect"]) else "MISMATCH"
    if after is not None:
        r = job["steps"].get("after_helper")
        if r is None:
            return "NOT_RUN"
        if not judge(after["expect"], r):
            return "MISMATCH" if r.get("ok") else "READ_FAIL"
    return "WORKS"


def load_jobs(path):
    jobs = {}
    if not os.path.exists(path):
        return jobs, []
    ev = [json.loads(x) for x in open(path)]
    for e in ev:
        j = jobs.setdefault(e["job"], {"deploy": None, "steps": {}, "tx": {}})
        if e["event"] == "sent":
            j["tx"][e["step"]] = e["tx"]
        elif e["event"] in ("receipt", "send_error"):
            r = dict(e, send_error=e["event"] == "send_error")
            if e["step"] == "deploy":
                j["deploy"] = r
            else:
                j["steps"][e["step"]] = r
        elif e["event"] == "read":
            j["steps"][e["step"]] = e
        elif e["event"] == "skipped":
            j["steps"][e["step"]] = {"skipped": True}
    return jobs, ev


def derive(data_dir, cases):
    jobs, ev = load_jobs(os.path.join(data_dir, "studionet.jsonl"))
    rjobs, rev = load_jobs(os.path.join(data_dir, "studionet_rerun.jsonl"))
    for b in ("B12", "B13"):  # amendment 2: first attempt void (helper defect); outcome from the re-run
        if b + "r" in rjobs:
            jobs[b] = rjobs[b + "r"]
    cjobs, cev = load_jobs(os.path.join(data_dir, "studionet_corrections.jsonl"))
    pjobs, pev = load_jobs(os.path.join(data_dir, "studionet_probes.jsonl"))
    table = {}
    for c in cases:
        if c["kind"] == "complete":
            table[c["id"]] = outcome(c["steps"], jobs.get(c["id"], {"deploy": None, "steps": {}}), c.get("after_helper"))
    b14 = next(c for c in cases if c["id"] == "B14")
    ctl = {"NC1": outcome(b14["steps"], jobs.get("NC1", {"deploy": None, "steps": {}})),
           "NC2": outcome([], jobs.get("NC2", {"deploy": None, "steps": {}}))}
    corr = {}
    for c in cases:
        if c["id"] + "c" in cjobs:
            corr[c["id"]] = outcome(c["steps"], cjobs[c["id"] + "c"], c.get("after_helper"))
    sent = [e for e in ev + rev + cev + pev if e["event"] == "sent"]
    return table, ctl, corr, sent


def main():
    a = sys.argv[1:]
    cases = json.load(open(os.path.join(ROOT, "prereg/cases.json")))["cases"]
    res = json.load(open(os.path.join(ROOT, "results/results.json")))

    if "--selftest" in a:
        selftest(cases, res)
        return

    # 1. pre-registration integrity
    bad, amended = [], []
    for line in open(os.path.join(ROOT, "prereg/prereg.sha256")):
        h, p = line.split()
        if sha(os.path.join(ROOT, p)) != h:
            (amended if p in AMENDED else bad).append(p)
    check("frozen pre-registration files unchanged (PREREG.md, cases.json, blocks, helpers, controls, extract.py, cases.py)",
          not bad, ", ".join(bad) or f"amended as declared: {', '.join(sorted(amended)) or 'none'}")
    check("only the files named in amendments 1 and 2 changed", set(amended) <= AMENDED)

    # 2. extraction from the pinned docs
    docs = a[a.index("--docs") + 1] if "--docs" in a else None
    tmp = None
    if "--fetch-docs" in a:
        tmp = tempfile.mkdtemp()
        for cmd in (["git", "init", "-q", tmp], ["git", "-C", tmp, "fetch", "-q", "--depth", "1", DOCS_URL, PIN],
                    ["git", "-C", tmp, "checkout", "-q", "FETCH_HEAD"]):
            subprocess.run(cmd, check=True)
        docs = tmp
    meta = json.load(open(os.path.join(ROOT, "data/blocks.json")))
    if docs:
        head = subprocess.run(["git", "-C", docs, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        check("docs checkout is the pinned commit", head == PIN, head[:12])
        bl = extract(docs)
        check("re-extraction: 51 blocks, 28 files, 22 complete",
              (len(bl), len({b["file"] for b in bl}), sum(b["kind"] == "complete" for b in bl)) == (51, 28, 22))
        same = [{k: b[k] for k in ("id", "file", "first_line", "last_line", "kind", "sha256")} for b in bl] == \
               [{k: m[k] for k in ("id", "file", "first_line", "last_line", "kind", "sha256")} for m in meta]
        check("re-extraction equals data/blocks.json (file, lines, kind, SHA-256)", same)
        check("re-extracted texts equal blocks/Bxx.py",
              all(open(os.path.join(ROOT, "blocks", b["id"] + ".py"), encoding="utf-8").read() == b["text"] for b in bl))
    else:
        print("SKIP re-extraction (pass --docs <checkout> or --fetch-docs)")
    check("blocks/Bxx.py match data/blocks.json hashes",
          all(sha(os.path.join(ROOT, "blocks", m["id"] + ".py")) == m["sha256"] for m in meta))

    # 3. studionet table re-derived from the logs
    table, ctl, corr, sent = derive(os.path.join(ROOT, "data"), cases)
    rt = {r["id"]: r["studionet"] for r in res["complete"]}
    check("per-block studionet outcome re-derived from data/studionet.jsonl equals results.json", table == rt,
          ", ".join(f"{k}: {table.get(k)} vs {rt.get(k)}" for k in sorted(set(table) | set(rt)) if table.get(k) != rt.get(k)))
    check("negative control NC1 (known-good storage) WORKS on studionet", ctl["NC1"] == "WORKS", ctl["NC1"])
    check("negative control NC2 (planted syntax error) is DEPLOY_FAIL on studionet", ctl["NC2"] == "DEPLOY_FAIL", ctl["NC2"])
    check("controls equal results.json", ctl == {k: v["studionet"] for k, v in res["controls"].items()})
    rc = {c["id"]: c.get("studionet") for c in res["corrections"] if "studionet" in c}
    check("corrected-block studionet outcomes re-derived equal results.json", corr == rc, f"{corr} vs {rc}")
    hashes = [e["tx"] for e in sent]
    check("transactions sent within budget (<= 55)", len(sent) <= 55, f"{len(sent)} sent")
    check("every transaction hash is 0x + 64 hex and unique",
          all(re.fullmatch(r"0x[0-9a-f]{64}", h) for h in hashes) and len(set(hashes)) == len(hashes))
    check("results.json tx_hashes equal the logs", sorted(set(hashes)) == res["tx_hashes"] and len(sent) == res["transactions_sent"])
    web = {c["id"]: c["web"] for c in cases}
    prim = sorted(k for k, v in table.items() if v != "WORKS" and not (web[k] and v in ("NO_CONSENSUS", "CALL_FAIL")))
    sec = sorted(k for k, v in table.items() if v != "WORKS")
    check("hypothesis counts re-derived", prim == sorted(res["hypothesis"]["primary_failures"]) and
          sec == sorted(res["hypothesis"]["secondary_failures"]) and (len(prim) >= 3) == res["hypothesis"]["holds_primary"],
          f"primary {len(prim)}, secondary {len(sec)}")
    # recorded reads re-judged from their stored values
    jobs, _ = load_jobs(os.path.join(ROOT, "data/studionet.jsonl"))
    mism = 0
    for c in cases:
        j = jobs.get(c["id"])
        if not j:
            continue
        for i, s in enumerate(c["steps"]):
            r = j["steps"].get("s%d" % i)
            if r and s["op"] == "read" and r.get("pass") != judge(s["expect"], r, r.get("sender")):
                mism += 1
    check("every recorded studionet read re-judged gives the logged verdict", mism == 0, f"{mism} differ")

    # 4. Direct Mode and lint summaries
    dr = {r["id"]: r for r in (json.loads(x) for x in open(os.path.join(ROOT, "data/direct.jsonl")))}
    rej = sum(1 for c in cases for s, r in zip(c["steps"], dr.get(c["id"], {}).get("steps", []))
              if r["pass"] != judge(s["expect"], r, dr[c["id"]].get("sender")))
    check("every Direct Mode step re-judged gives the logged verdict", rej == 0, f"{rej} differ")
    lint = [json.loads(x) for x in open(os.path.join(ROOT, "data/lint.jsonl"))]
    lok = {(r["id"], r["variant"], r["linter"]): bool((r.get("json") or {}).get("ok")) for r in lint}
    fr = {f["id"]: f for f in res["fragments"]}
    check("fragment lint W2 verdicts equal the lint log",
          all(lok.get((k, "w2", "patched")) == bool(v["lint_w2"].get("ok")) for k, v in fr.items()))
    check("NC2 fails Direct Mode deploy and patched lint", not dr["NC2"]["deploy"]["ok"] and not lok.get(("NC2", "control", "patched")))
    check("NC1 passes Direct Mode and patched lint",
          dr["NC1"]["deploy"]["ok"] and all(s["pass"] for s in dr["NC1"]["steps"]) and lok.get(("NC1", "control", "patched")))

    # 4b. message-fee probe and the post-hoc B17 check
    fp = json.load(open(os.path.join(ROOT, "data/fee_probe.json")))
    fw = fp["for_write"]
    check("fee probe: plain estimate has no message budget; both cancelled writes need 1 message allocation; "
          "the non-emitting control needs none",
          fp["plain"]["totalMessageFees"] == "0" and len(fw["B10"]["message_allocations"]) == 1
          and len(fw["B13r"]["message_allocations"]) == 1 and fw["B14"]["message_allocations"] == []
          and res["fee_probe"]["B10"]["message_allocations"] == 1)
    cancelled = [r for j in ("B10",) for r in [load_jobs(os.path.join(ROOT, "data/studionet.jsonl"))[0][j]["steps"]["s0"]]]
    cancelled += [load_jobs(os.path.join(ROOT, "data/studionet_rerun.jsonl"))[0]["B13r"]["steps"]["s0"]]
    check("both message-emitting writes ended CANCELED with a successful leader execution",
          all(r["status"] == "CANCELED" and r["leader_execution_result"] == "SUCCESS" for r in cancelled))
    pb = json.load(open(os.path.join(ROOT, "data/posthoc_b17.json")))
    check("post-hoc B17: original loses the coin when the wizard refuses; the correction keeps it",
          pb["original"] == {"before": True, "after": False} and pb["corrected"] == {"before": True, "after": True})

    # 5. corrections and docs patch
    cdir = os.path.join(ROOT, "corrections")
    corr_ids = sorted(f[:-3] for f in os.listdir(cdir) if f.endswith(".py")) if os.path.isdir(cdir) else []
    patch = os.path.join(ROOT, "docs_patch/genlayer-docs-contract-blocks.patch")
    if corr_ids and os.path.exists(patch):
        ptxt = open(patch, encoding="utf-8").read()
        files = {m["id"]: m["file"] for m in meta}
        check("docs patch touches the page of every corrected block", all(("+++ b/" + files[b]) in ptxt for b in corr_ids))
        if docs or "--docs" in a:
            pass
    if docs and os.path.exists(patch):
        p = subprocess.run(["git", "-C", docs, "apply", "--check", patch], capture_output=True, text=True)
        check("docs patch applies to the pinned docs (git apply --check)", p.returncode == 0, p.stderr.strip()[:200])

    # 5b. CI runs: original docs fail exactly the blocks with code defects; patched docs pass
    co = open(os.path.join(ROOT, "results/ci_original.txt")).read()
    cp = open(os.path.join(ROOT, "results/ci_patched.txt")).read()
    lines = {m["id"]: m["first_line"] for m in meta}
    files = {m["id"]: m["file"] for m in meta}
    failing = sorted(b for b in lines if re.search(r"^FAIL " + re.escape(files[b]) + r"#\d+ \(line " + str(lines[b]) + r"\)", co, re.M))
    check("CI on the pinned docs fails exactly B16, B17, B23, B29, B32, B38, B41",
          failing == ["B16", "B17", "B23", "B29", "B32", "B38", "B41"], str(failing))
    check("CI on the patched docs passes all 51 blocks", "51 checked" in cp and ", 0 failing" in cp and "exit=0" in cp)

    # 6. manifest
    man = os.path.join(ROOT, "MANIFEST.sha256")
    if os.path.exists(man):
        badm = [p for h, p in (line.split(None, 1) for line in open(man)) if sha(os.path.join(ROOT, p.strip())) != h]
        check("MANIFEST.sha256 matches every listed file", not badm, ", ".join(badm[:5]))
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    n_ok = sum(ok for _, ok in RESULTS)
    print(f"\n{n_ok}/{len(RESULTS)} checks pass")
    sys.exit(0 if n_ok == len(RESULTS) else 1)


def selftest(cases, res):
    """NC3: a one-character docs change must change the extraction. NC4: a tampered log must change the table."""
    meta = json.load(open(os.path.join(ROOT, "data/blocks.json")))
    with tempfile.TemporaryDirectory() as td:
        # minimal docs tree rebuilt from the extracted blocks is not enough to test NC3 against the real
        # pages, so NC3 mutates a copy of one real page when --docs is given, else a synthetic page.
        a = sys.argv[1:]
        docs = a[a.index("--docs") + 1] if "--docs" in a else None
        if docs:
            shutil.copytree(os.path.join(docs, "pages"), os.path.join(td, "pages"))
            f = os.path.join(td, meta[13]["file"])  # B14 page
            t = open(f, encoding="utf-8").read().replace("self.storage = new_storage", "self.storage = new_storagE", 1)
            open(f, "w", encoding="utf-8").write(t)
            bl = extract(td)
            changed = [b["id"] for b, m in zip(bl, meta) if b["sha256"] != m["sha256"]]
            check("NC3: one changed character in a docs page is detected by re-extraction", changed == ["B14"], str(changed))
        else:
            print("SKIP NC3 (needs --docs)")
        dd = os.path.join(td, "data")
        os.makedirs(dd)
        ev = [json.loads(x) for x in open(os.path.join(ROOT, "data/studionet.jsonl"))]
        for e in ev:
            if e["job"] == "B14" and e["event"] == "receipt" and e["step"] == "deploy":
                e["status"] = "UNDETERMINED"
                break
        with open(os.path.join(dd, "studionet.jsonl"), "w") as f:
            f.write("".join(json.dumps(e) + "\n" for e in ev))
        table, *_ = derive(dd, cases)
        rt = {r["id"]: r["studionet"] for r in res["complete"]}
        check("NC4: a tampered receipt changes the re-derived table", table != rt and table["B14"] != rt["B14"],
              f"B14 {rt['B14']} -> {table['B14']}")
    n_ok = sum(ok for _, ok in RESULTS)
    print(f"\n{n_ok}/{len(RESULTS)} self-test checks pass")
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
