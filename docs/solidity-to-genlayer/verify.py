#!/usr/bin/env python3
"""Independent re-check of everything this folder claims. Standard library only.

    python3 verify.py                    # prints one line per check and "N/N checks passed"
    S2G_SRC=/path python3 verify.py      # also re-reads every cited line from checkouts of
                                         # genvm, genlayer-docs and genlayer-studio in /path

It does not import tests/judge.py: the claim rules are implemented again here, from the
descriptions in tests/claims.py, and the verdicts are compared with results/claims.json.
"""
import hashlib
import sys as _sys
_sys.dont_write_bytecode = True
import json
import os
import re
import subprocess
import sys
import textwrap
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS = []


def ok(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def rel(*p):
    return os.path.join(ROOT, *p)


def load_steps():
    steps = {}
    for line in open(rel("data", "studionet.jsonl")):
        e = json.loads(line)
        steps.setdefault(e["step"], {})[e["event"]] = e
    return steps


# ------------------------------------------------------------------ files and pre-registration
def check_manifest():
    lines = [ln.split("  ", 1) for ln in open(rel("MANIFEST.sha256")).read().splitlines() if ln.strip()]
    listed = {p: h for h, p in lines}
    bad = [p for p, h in listed.items() if not os.path.exists(rel(p)) or sha(rel(p)) != h]
    ok("MANIFEST.sha256: every listed file has its recorded sha256", not bad, f"{len(listed)} files, mismatches {bad[:3]}")
    actual = set()
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in ("__pycache__", ".pytest_cache")]
        for fn in fns:
            p = os.path.relpath(os.path.join(dp, fn), ROOT)
            if p != "MANIFEST.sha256" and not fn.endswith(".pyc"):
                actual.add(p)
    ok("MANIFEST.sha256: lists every file in the folder and nothing else", actual == set(listed),
       f"unlisted {sorted(actual - set(listed))[:3]} missing {sorted(set(listed) - actual)[:3]}")


def check_prereg():
    rows = [ln.split("  ", 1) for ln in open(rel("prereg.sha256")).read().splitlines() if ln.strip()]
    good = all(sha(rel(p)) == h for h, p in rows)
    ok("prereg.sha256 matches PREREG.md and prereg.json", good and len(rows) == 2)
    sys.path.insert(0, rel("tests"))
    import claims  # noqa: E402  (pure data module)
    regen = json.dumps(claims.PREREG, indent=1, sort_keys=True) + "\n"
    ok("prereg.json is exactly what tests/claims.py produces", regen == open(rel("prereg.json")).read())
    # optional: the pre-registration commit predates the first studionet record
    try:
        def first_commit(path):
            out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%H %ct", "--", path],
                                 cwd=ROOT, capture_output=True, text=True).stdout.split()
            return (out[-2], int(out[-1])) if out else None
        pre, net = first_commit("prereg.json"), first_commit("data/studionet.jsonl")
        if pre and net:
            ok("git: prereg.json was committed before data/studionet.jsonl", pre[1] <= net[1], f"{pre[0][:8]} then {net[0][:8]}")
        first_rec = json.loads(open(rel("data", "studionet.jsonl")).readline())["at"]
        if pre:
            t = datetime.fromtimestamp(pre[1]).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
            ok("git: pre-registration commit time precedes the first studionet record",
               pre[1] < datetime.fromisoformat(first_rec.replace("Z", "+00:00")).timestamp(), f"{t} < {first_rec}")
    except Exception:  # noqa: BLE001 - no git: the optional checks are skipped
        pass


# ------------------------------------------------------------------ direct mode, solidity, std identity
def check_direct():
    d = json.load(open(rel("data", "direct_results.json")))
    tests = d["tests"]
    ctl = [k for k in tests if k.startswith("test_ctl_")]
    ok("Direct Mode: genlayer-test 0.29.2", d["gltest_version"] == "0.29.2", d["gltest_version"])
    ok("Direct Mode: every negative control failed as required (strict xfail)",
       len(ctl) == 4 and all(tests[k]["outcome"] == "skipped" and tests[k]["xfail"] for k in ctl), f"{len(ctl)} controls")
    others = [k for k in tests if k not in ctl]
    ok("Direct Mode: every other test passed", all(tests[k]["outcome"] == "passed" for k in others), f"{len(others)} tests")
    src = open(rel("tests", "test_direct.py")).read()
    defined = set(re.findall(r"^def (test_\w+)\(", src, re.M))
    ok("Direct Mode: results cover exactly the tests defined in tests/test_direct.py", defined == set(tests),
       f"{len(defined)} defined")
    return tests


def check_solidity():
    s = json.load(open(rel("data", "solidity_results.json")))
    ok("Solidity: compiler is solc 0.8.28", s["solc"]["version"].startswith("Version: 0.8.28"), s["solc"]["version"])
    files = sorted(f for f in os.listdir(rel("solidity")) if f.endswith(".sol"))
    comp = s["compile"]
    ok("Solidity: every solidity/*.sol compiled, and the recorded sha256 is today's file",
       sorted(comp) == files and all(comp[f]["ok"] and comp[f]["sha256"] == sha(rel("solidity", f)) for f in files),
       f"{len(files)} files")
    neg = s["negative"]["ViewWrites.sol"]
    ok("Solidity: the negative control did not compile, for the right reason",
       neg["compiled"] is False and neg["sha256"] == sha(rel("solidity", "negative", "ViewWrites.sol"))
       and any("view" in e.lower() for e in neg["errors"]), neg["errors"][:1])
    src = open(rel("solidity", "test", "Expectations.t.sol")).read()
    defined = set(re.findall(r"function (test_\w+)\(", src))
    ok("Solidity: every forge test in Expectations.t.sol ran and passed",
       set(s["forge"]) == defined and all(v["status"] == "Success" for v in s["forge"].values()), f"{len(defined)} tests")
    return s


def check_std_identity(tests):
    d = json.load(open(rel("data", "std_identity.json")))
    loaded = tests["test_sdk_files_are_the_pinned_std"]["observed"]["files"]["$dict"]
    same = all(d["files"][k]["loaded"] == v for k, v in loaded.items()) and set(loaded) == set(d["files"])
    ok("std identity: the files Direct Mode loaded are the files compared with genvm",
       same and tests["test_sdk_files_are_the_pinned_std"]["observed"]["std_dir"] ==
       "11rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v")
    ok("std identity: all of them are byte-identical to genvm 387e1a66 (tag v0.2.16)",
       d["genvm_commit"].startswith("387e1a66") and d["matched"] == d["total"] and
       all(r["loaded"] == r["genvm"] for r in d["files"].values()), f"{d['matched']}/{d['total']}")


# ------------------------------------------------------------------ studionet log
HEX64 = re.compile(r"^0x[0-9a-f]{64}$")


def check_studionet(steps):
    sent = {k: v["sent"] for k, v in steps.items() if "sent" in v}
    hashes = [v["tx"] for v in sent.values()]
    ok("studionet: every transaction hash is 0x + 64 hex digits and unique",
       all(HEX64.match(h) for h in hashes) and len(set(hashes)) == len(hashes), f"{len(hashes)} transactions")
    ok("studionet: at most 30 transactions (25 planned + 3 by amendment A4 + 2 retries)", len(hashes) <= 30, str(len(hashes)))
    retries = [k for k in sent if k.endswith(".retry")]
    ok("studionet: at most 2 retries, each after a canceled first attempt",
       len(retries) <= 2 and all(((steps[k[:-6]]["done"].get("receipt") or {}).get("lifecycle") or {}).get("state")
                                 == "canceled" for k in retries), str(retries))
    bad = []
    for k, s in sent.items():
        d = steps[k].get("done") or {}
        p = rel("data", "receipts", k + ".json")
        if d.get("tx") != s["tx"] or not os.path.exists(p):
            bad.append(k)
            continue
        r = json.load(open(p))
        if (r.get("hash") or r.get("tx_id")) != s["tx"]:
            bad.append(k)
    ok("studionet: every sent transaction has a decision and a saved record carrying the same hash", not bad, str(bad))
    senders = {s["sender"] for s in sent.values()}
    setup = steps["setup"]["setup"]
    ok("studionet: only the two declared accounts sent transactions",
       senders <= {setup["runner"], setup["outsider"]} and
       [k for k, s in sent.items() if s["sender"] == setup["outsider"]] == ["u.outsider_upgrade"])
    skipped = [k for k, v in steps.items() if (v.get("done") or {}).get("skipped")]
    ok("studionet: the only skipped step is the one amendment A6 names", skipped == ["cr.poke_fail"], str(skipped))
    reqs = open(rel("data", "requests.log")).read().splitlines()
    times = [datetime.fromisoformat(ln.split()[0].replace("Z", "+00:00")) for ln in reqs]
    per_hour = max(sum(1 for t in times if 0 <= (t - t0).total_seconds() < 3600) for t0 in times)
    ok("studionet: request log is well formed and stays under 500 requests in any hour",
       all(len(ln.split()) >= 3 for ln in reqs) and per_hour < 500, f"{len(reqs)} requests, busiest hour {per_hour}")
    leaky = [ln for ln in reqs if re.search(r"[0-9a-fA-F]{40,}", ln)]
    ok("studionet: request log holds no long hex strings (no keys, no payloads)", not leaky)


# ------------------------------------------------------------------ claims, judged again
ALIASES = {"C20": {"d.withdraw": "w.withdraw", "d.seen_after_send": "w.seen_after_send",
                   "d.balance_after_finalized": "w.balance_after_finalized"},
           "C02": {"sb.missing_key": "sb.missing_key.addr", "sb.missing_key_get": "sb.missing_key_get.addr"}}


def judge_claims(steps, tests, sol):
    prereg = json.load(open(rel("prereg.json")))
    docs = json.load(open(rel("data", "docs_check.json")))["claims"]
    recorded = {c["id"]: c for c in json.load(open(rel("results", "claims.json")))["claims"]}
    setup = steps["setup"]["setup"]
    deployed = {v["deployed"]["name"]: v["deployed"]["address"] for v in steps.values() if "deployed" in v}

    def step(sid, alias):
        sid = alias.get(sid, sid)
        first = (steps.get(sid, {}).get("done") or {})
        canceled = ((first.get("receipt") or {}).get("lifecycle") or {}).get("state") == "canceled"
        if canceled and (steps.get(sid + ".retry", {}).get("done")):
            sid += ".retry"
        return sid, steps.get(sid, {})

    def value_of(sid, alias):
        return step(sid, alias)[1].get("done", {})

    def same_addr(a, b):
        return isinstance(a, str) and isinstance(b, str) and a.lower() == b.lower()

    def holds(c, alias):
        k = c["check"]
        if k == "direct":
            t = tests.get(c["test"], {})
            got = "xfailed" if t.get("xfail") and t.get("outcome") == "skipped" else t.get("outcome")
            return got == c["outcome"]
        if k == "forge":
            return sol["forge"].get(c["test"], {}).get("status") == "Success"
        if k == "solc_refuses":
            return sol["negative"]["ViewWrites.sol"]["compiled"] is False
        r = value_of(c.get("step", ""), alias) if "step" in c else None
        if k == "read_eq":
            return r.get("ok") is True and r.get("value") == c["value"] and type(r.get("value")) is type(c["value"])
        if k == "read_eq_runner":
            return r.get("ok") is True and same_addr(r.get("value"), setup["runner"])
        if k == "read_err":
            st = step(c["step"], alias)[1]
            text = " ".join((st.get(e) or {}).get("error", "") + json.dumps((st.get(e) or {}).get("rpc_error"))
                            for e in ("done", "reread"))
            return r.get("ok") is False and all(x in text for x in c["contains"])
        if k == "read_type":
            return r.get("type") == c["type"]
        if k in ("tx", "tx_not"):
            lead = (r.get("receipt") or {}).get("leader_result") or {}
            if k == "tx_not":
                return bool(r) and lead.get("status") != c["status"]
            good = lead.get("status") == c["status"]
            if "payload" in c:
                good = good and lead.get("payload") == c["payload"]
            if "payload_lacks" in c:
                good = good and c["payload_lacks"] not in json.dumps(lead.get("payload"))
            if "stderr_contains" in c:
                good = good and c["stderr_contains"] in ((r.get("receipt") or {}).get("stderr_tail") or "")
            return good
        if k == "receipt_lacks":
            sid = step(c["step"], alias)[0]
            p = rel("data", "receipts", sid + ".json")
            return os.path.exists(p) and not any(x in open(p).read() for x in c["strings"])
        if k in ("schema_has", "schema_lacks"):
            methods = ((r.get("value") or {}).get("methods") or {})
            return (c["method"] in methods) == (k == "schema_has")
        if k == "poll_final":
            return r.get("ok") is True and r.get("value") == c["value"]
        if k == "field_eq":
            v = (r.get("value") or {}).get(c["field"]) if isinstance(r.get("value"), dict) else None
            if "value" in c:
                return r.get("ok") is True and v == c["value"]
            if "addr_of" in c:
                return same_addr(v, deployed.get(c["addr_of"]))
            if c.get("runner"):
                return same_addr(v, setup["runner"])
            return v == value_of(c["step_value"], alias).get("value")
        if k in ("same", "differ"):
            a, b = value_of(c["a"], alias), value_of(c["b"], alias)
            if not (a.get("ok") and b.get("ok")):
                return False
            return (a["value"] == b["value"]) == (k == "same")
        if k == "votes_agree":
            votes = list(((r.get("receipt") or {}).get("votes") or {}).values())
            return votes.count("agree") >= c["min"] and "disagree" not in votes
        if k == "triggered":
            t = r.get("triggered")
            return isinstance(t, list) and len(t) > 0
        if k == "stamps_agree":
            v = r.get("value") or {}
            iso = datetime.fromisoformat(v["iso"].replace("Z", "+00:00"))
            return int(iso.timestamp()) == v["unix"] == v["time"]
        raise ValueError(k)

    mismatch, confirmed, h1 = [], 0, 0
    for cl in prereg["claims"]:
        alias = ALIASES.get(cl["id"], {})
        crit = [holds(c, alias) for c in cl["criteria"]]
        sec = [holds(c, alias) for c in cl.get("secondary", [])]
        conf = all(crit)
        dc = docs[cl["id"]]
        counts = conf and not dc["stated"] and not dc["same_as_solidity"]
        confirmed += conf
        h1 += counts
        rc = recorded[cl["id"]]
        if (rc["confirmed"], rc["criteria_passed"], rc["secondary_passed"], rc["counts_for_H1"]) != \
                (conf, sum(crit), sum(sec), counts):
            mismatch.append(cl["id"])
    ok("claims: re-judged independently, every verdict equals results/claims.json", not mismatch, str(mismatch))
    summ = json.load(open(rel("results", "claims.json")))["summary"]
    ok("claims: 26 of 30 confirmed, as the guide says", confirmed == 26 == summ["confirmed"], f"{confirmed}/30")
    ok("claims: H1 holds (at least 5 confirmed surprises the docs do not state)", h1 >= 5 and h1 == summ["H1_count"], f"{h1}")
    ok("claims: every claim's docs check exists, with a reason", all(docs[c["id"]].get("note") for c in prereg["claims"]))


# ------------------------------------------------------------------ the page itself
def regions(path):
    lines = open(path, encoding="utf-8").read().splitlines()
    out, cur = {}, None
    for ln in lines:
        m = re.search(r"--8<-- \[(start|end):([\w-]+)\]", ln)
        if m and m.group(1) == "start":
            cur, buf = m.group(2), []
        elif m and m.group(1) == "end":
            out[m.group(2)] = textwrap.dedent("\n".join(buf)).rstrip("\n")
            cur = None
        elif cur is not None:
            buf.append(ln)
    return out


def check_readme(steps):
    readme = open(rel("README.md"), encoding="utf-8").read()
    tpl = open(rel("tests", "README.template.md"), encoding="utf-8").read()
    used = re.findall(r"\{\{(gl|sol):([^:}]+):([^}]+)\}\}", tpl)
    missing = []
    for kind, f, name in used:
        r = regions(rel("contracts" if kind == "gl" else "solidity", f))
        if name not in r or r[name] not in readme:
            missing.append(f"{f}:{name}")
    ok("README: every code block is a verbatim region of a file that was executed", not missing and len(used) >= 55,
       f"{len(used)} blocks, missing {missing[:3]}")
    hashes = set(re.findall(r"/tx/(0x[0-9a-f]{64})", readme))
    known = {v["sent"]["tx"] for v in steps.values() if "sent" in v}
    ok("README: every linked transaction hash is one this study sent", hashes and hashes <= known, f"{len(hashes)} linked")
    gl_files = sorted(f for f in os.listdir(rel("contracts")) if f.endswith(".py"))
    ok("README: every contract file is used by the page or the studionet plan",
       all(f in readme or f in open(rel("tests", "run_studionet.py")).read() for f in gl_files), f"{len(gl_files)} files")
    sent_n = len(known)
    ok("README: the transaction count it states is the count in the log", f"Studionet: {sent_n} transactions" in readme, str(sent_n))
    bad_words = re.findall(r"(?i)\b(?:ai|claude|anthropic|chatgpt|assistant)\b|generated by", readme)
    ok("README: plain authorship (no tool or assistant credits)", not bad_words, str(bad_words[:3]))


def check_citations():
    readme = open(rel("README.md"), encoding="utf-8").read()
    data = json.load(open(rel("data", "citations.json")))
    cites = data["citations"]
    found = set(m.group(0).strip("`") for m in re.finditer(r"`(std|docs|studio|gltest)/[A-Za-z0-9_./-]+:\d+(?:-\d+)?`", readme))
    ok("citations: every source reference in the README has its cited text stored", found == set(cites), f"{len(found)} references")
    ok("citations: stored text matches its stored sha256",
       all(hashlib.sha256(c["text"].encode()).hexdigest() == c["sha256"] for c in cites.values()))
    ok("citations: pinned commits are the ones the README names",
       data["commits"]["std"].startswith("387e1a66") and data["commits"]["docs"].startswith("a171ba9")
       and data["commits"]["studio"].startswith("41c7366"))
    src = os.environ.get("S2G_SRC")
    if src:
        repos = {"std": ("genvm", "runners/genlayer-py-std/src/"), "docs": ("genlayer-docs", "pages/developers/intelligent-contracts/"),
                 "studio": ("genlayer-studio", "")}
        bad, n = [], 0
        for key, c in cites.items():
            if c["source"] not in repos:
                continue
            repo, base = repos[c["source"]]
            head = subprocess.run(["git", "-C", os.path.join(src, repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            p = os.path.join(src, repo, base, key.split("/", 1)[1].rsplit(":", 1)[0])
            lines = open(p, encoding="utf-8").read().splitlines()
            n += 1
            if head != c["commit"] or "\n".join(lines[c["from"] - 1:c["to"]]) != c["text"]:
                bad.append(key)
        ok("citations (S2G_SRC): every cited line re-read from the pinned checkouts is unchanged", not bad, f"{n} re-read, bad {bad[:3]}")


def main():
    steps = load_steps()
    check_manifest()
    check_prereg()
    tests = check_direct()
    sol = check_solidity()
    check_std_identity(tests)
    check_studionet(steps)
    judge_claims(steps, tests, sol)
    check_readme(steps)
    check_citations()
    for name, good, detail in RESULTS:
        print(("PASS " if good else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    n = sum(g for _, g, _ in RESULTS)
    print(f"{n}/{len(RESULTS)} checks passed")
    if "--write-summary" in sys.argv:
        with open(rel("results", "verify_summary.json"), "w") as f:
            json.dump({"passed": n, "total": len(RESULTS)}, f)
            f.write("\n")
    raise SystemExit(0 if n == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
