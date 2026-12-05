#!/usr/bin/env python3
"""Independent check of every number in the README, from the raw logs. Stdlib only.

    python3 verify.py

It does NOT import the harness. It re-implements, separately:
  * parsing of GenVM's readable result text (b#.., addr#.., JSON),
  * the outcome mapping and the four divergence fields of PREREG.md,
  * the control, repeat, prediction and arm-agreement counts,
and checks them against results/matrix.json, then checks the reproduction logs,
prereg.sha256 and MANIFEST.sha256. Exit code 0 only if every check passes.
"""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def jl(p):
    p = os.path.join(ROOT, p)
    return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


# ---------------------------------------------------------------- readable parser (independent)
def parse_readable(s):
    pos = [0]

    def skip():
        while pos[0] < len(s) and s[pos[0]].isspace():
            pos[0] += 1

    def blob(t, b, text=None):
        if len(b) > 4096:
            return {"t": t, "len": len(text) if text is not None else len(b), "sha256": hashlib.sha256(b).hexdigest()}
        return {"t": t, "v": text if text is not None else b.hex()}

    def value():
        skip()
        i = pos[0]
        for word, out in (("null", {"t": "null"}), ("true", {"t": "bool", "v": True}), ("false", {"t": "bool", "v": False})):
            if s.startswith(word, i):
                pos[0] += len(word)
                return out
        for pre, t in (("addr#", "addr"), ("b#", "bytes")):
            if s.startswith(pre, i):
                j = i + len(pre)
                k = j
                while k < len(s) and s[k].lower() in "0123456789abcdef":
                    k += 1
                pos[0] = k
                h = s[j:k].lower()
                return {"t": "addr", "v": h} if t == "addr" else blob("bytes", bytes.fromhex(h))
        c = s[i]
        if c == '"':
            v, end = json.JSONDecoder().raw_decode(s, i)
            pos[0] = end
            return blob("str", v.encode("utf-8"), v)
        if c in "[{":
            close = "]" if c == "[" else "}"
            pos[0] += 1
            items = [] if c == "[" else {}
            skip()
            if s[pos[0]] == close:
                pos[0] += 1
                return {"t": "list" if c == "[" else "dict", "v": items}
            while True:
                if c == "[":
                    items.append(value())
                else:
                    skip()
                    k, end = json.JSONDecoder().raw_decode(s, pos[0])
                    pos[0] = end
                    skip()
                    assert s[pos[0]] == ":"
                    pos[0] += 1
                    items[k] = value()
                skip()
                ch = s[pos[0]]
                pos[0] += 1
                if ch == close:
                    return {"t": "list" if c == "[" else "dict", "v": items}
                assert ch == ","
        j = i + (1 if c == "-" else 0)
        while j < len(s) and s[j].isdigit():
            j += 1
        pos[0] = j
        return {"t": "int", "v": str(int(s[i:j]))}

    v = value()
    skip()
    assert pos[0] == len(s)
    return v


def decode_calldata(b):
    i = [0]

    def u():
        r = sh = 0
        while True:
            x = b[i[0]]
            i[0] += 1
            r += (x & 127) << sh
            sh += 7
            if x < 128:
                return r

    def one():
        h = u()
        kind, n = h % 8, h // 8
        if kind == 0:
            if n == 3:
                i[0] += 20
                return {"t": "addr", "v": b[i[0] - 20:i[0]].hex()}
            return [{"t": "null"}, {"t": "bool", "v": False}, {"t": "bool", "v": True}][n]
        if kind in (1, 2):
            return {"t": "int", "v": str(n if kind == 1 else -n - 1)}
        if kind in (3, 4):
            raw = b[i[0]:i[0] + n]
            i[0] += n
            if kind == 3:
                return {"t": "bytes", "v": raw.hex()} if n <= 4096 else {"t": "bytes", "len": n, "sha256": hashlib.sha256(raw).hexdigest()}
            t = raw.decode("utf-8")
            return {"t": "str", "v": t} if n <= 4096 else {"t": "str", "len": len(t), "sha256": hashlib.sha256(raw).hexdigest()}
        if kind == 5:
            return {"t": "list", "v": [one() for _ in range(n)]}
        d = {}
        for _ in range(n):
            k = u()
            key = b[i[0]:i[0] + k].decode("utf-8")
            i[0] += k
            d[key] = one()
        return {"t": "dict", "v": d}

    v = one()
    assert i[0] == len(b)
    return v


def leader(lr):
    """(status, value, message) from either receipt form."""
    if isinstance(lr, dict):
        if lr.get("status") == "return":
            return "return", parse_readable(lr["payload"]["readable"]), None
        return lr.get("status"), None, lr.get("payload")
    import base64
    raw = base64.b64decode(lr)
    if raw[0] == 0:
        return "return", decode_calldata(raw[1:]), None
    return ("rollback" if raw[0] == 1 else "error"), None, raw[1:].decode("utf-8", "replace")


def canon(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


def py_basic(v):
    if v is None:
        return {"t": "null"}
    if isinstance(v, bool):
        return {"t": "bool", "v": v}
    if isinstance(v, int):
        return {"t": "int", "v": str(v)}
    return {"t": "str", "v": v}


# ---------------------------------------------------------------- outcome mapping (independent)
def studio_outcome(case, ev):
    dep = leader(ev["deployed"]["receipt"]["leader_result"] or {})
    d = ev["dump"].get("dump") or {}
    dump = d.get("value") if d.get("ok") else None
    if dep[0] != "return":
        return {"o": "deploy_error", "dump": None}
    if case["call"] is None:
        return {"o": "deploy_ok", "dump": dump}
    cl = ev["called"]
    if cl["mode"] == "read":
        return {"o": "ok", "val": py_basic(cl["value_py"]), "dump": dump} if cl["ok"] else {"o": "vm_error", "dump": dump}
    rc = cl["receipt"]
    status, val, msg = leader(rc["leader_result"] or {})
    st, rn = str(rc.get("status_name")).upper(), str(rc.get("result_name")).upper()
    if "UNDETERMINED" in st or "DISAGREE" in rn or "NO_MAJORITY" in rn:
        return {"o": "no_consensus", "dump": dump}
    if status == "return":
        return {"o": "ok", "val": val, "dump": dump}
    if status == "rollback":
        return {"o": "user_error", "msg": msg, "dump": dump}
    return {"o": "vm_error", "dump": dump}


def direct_outcome(r):
    return {"o": r["outcome"], "val": r.get("value"), "msg": r.get("message"), "dump": r.get("dump")}


def fields(d, s):
    f = []
    if d["o"] != s["o"]:
        f.append("outcome")
    elif d["o"] == "ok" and canon(d["val"]) != canon(s["val"]):
        f.append("value")
    elif d["o"] == "user_error" and d.get("msg") != s.get("msg"):
        f.append("message")
    ran = {"deploy_ok", "ok", "user_error", "vm_error", "no_consensus"}
    if d["o"] in ran and s["o"] in ran and d.get("dump") != s.get("dump"):
        f.append("storage")
    return f


def sig(x):
    return canon([x["o"], x.get("val") if x["o"] == "ok" else None, x.get("msg") if x["o"] == "user_error" else None, x.get("dump")])


def events(path, tag):
    ev = {}
    for e in jl(path):
        ev.setdefault(e["job"], {}).setdefault(e["event"], e)
    return {j: v for j, v in ev.items() if "#" + tag in j}


def derive(prereg, direct_paths, studio_path, tag):
    ev = events(studio_path, tag)
    direct = {}
    for arm, p in direct_paths.items():
        for r in jl(p):
            direct[(arm, r["case"], r["run"])] = r
    out = {}
    for c in prereg["cases"]:
        jobs = sorted(j for j in ev if j.split("#")[0] == c["id"])
        if not jobs or "dump" not in ev[jobs[0]]:
            continue
        s = studio_outcome(c, ev[jobs[0]])
        row = {"s": s, "jobs": jobs, "arms": {}}
        if len(jobs) > 1:
            row["repeat_same"] = len({sig(studio_outcome(c, ev[j])) for j in jobs}) == 1
        for arm in direct_paths:
            r1 = direct.get((arm, c["id"], 1))
            if r1 is None:
                continue
            if r1["outcome"] == "not_applicable":
                row["arms"][arm] = ("not_applicable", [], False)
                continue
            d = direct_outcome(r1)
            r2 = direct.get((arm, c["id"], 2))
            unstable = r2 is not None and sig(direct_outcome(r2)) != sig(d)
            if s["o"] == "deploy_error" and c["call"] is not None and d["o"] != "deploy_error":
                row["arms"][arm] = ("invalid", [], unstable)
            else:
                f = fields(d, s)
                row["arms"][arm] = ("diverge" if f else "match", f, unstable)
        out[c["id"]] = row
    return out


def main():
    # 1. pre-registration and manifest hashes
    import re
    amended = {}   # file -> (before, after) as recorded in PREREG_AMENDMENTS.md
    for m in re.finditer(r"`([\w/.]+)` before: `([0-9a-f]{64})`\n\* `\1` after: `([0-9a-f]{64})`",
                         open(os.path.join(ROOT, "PREREG_AMENDMENTS.md")).read()):
        amended[m.group(1)] = (m.group(2), m.group(3))
    for line in open(os.path.join(ROOT, "prereg.sha256")):
        h, p = line.split()
        data = open(os.path.join(ROOT, p), "rb").read()
        if p == "PREREG_AMENDMENTS.md":   # hashed after amendment 1; later amendments are appended below it
            data = data[:data.index(b"\n## Amendment 2")] if b"\n## Amendment 2" in data else data
        cur = hashlib.sha256(data).hexdigest()
        if p in amended:
            check(f"prereg hash {p} (changed only as recorded in an amendment)", amended[p] == (h, cur))
        else:
            check(f"prereg hash {p}", cur == h)
    man = os.path.join(ROOT, "MANIFEST.sha256")
    if os.path.exists(man):
        bad = [p for h, p in (ln.split(None, 1) for ln in open(man)) if
               hashlib.sha256(open(os.path.join(ROOT, p.strip()), "rb").read()).hexdigest() != h]
        check("MANIFEST.sha256 matches every listed file", not bad, ", ".join(bad[:5]))

    prereg = json.load(open(os.path.join(ROOT, "prereg.json")))
    matrix = json.load(open(os.path.join(ROOT, "results", "matrix.json")))
    mrows = {r["id"]: r for r in matrix["rows"]}
    paths = {a: f"data/direct_{a}.jsonl" for a in "ABC"}
    D = derive(prereg, paths, "data/studionet.jsonl", "main")

    # 2. completeness and transaction hashes
    check("every case has a studionet result", len(D) == len(prereg["cases"]), f"{len(D)}/{len(prereg['cases'])}")
    ev = events("data/studionet.jsonl", "main")
    missing = []
    for c in prereg["cases"]:
        for j in (x for x in ev if x.split("#")[0] == c["id"]):
            e = ev[j]
            if "deploy_sent" not in e or not e["deploy_sent"]["tx"].startswith("0x"):
                missing.append(j)
            if c["call"] and c["call"]["mode"] == "write" and leader(e["deployed"]["receipt"]["leader_result"] or {})[0] == "return" \
                    and not e.get("called", {}).get("tx", "").startswith("0x"):
                missing.append(j + ":call")
    check("every studionet deployment and write call has a tx hash", not missing, ", ".join(missing[:5]))
    nd = sum(1 for a in "ABC" for r in jl(paths[a]))
    check("Direct runs: 71 cases x 2 runs x 3 arms", nd == 71 * 2 * 3, str(nd))

    # 3. per-case verdicts equal the harness's matrix
    diffs = []
    for cid, row in D.items():
        for arm, (v, f, u) in row["arms"].items():
            m = mrows[cid]["arms"].get(arm, {})
            if m.get("verdict") != v or (v in ("match", "diverge") and sorted(m.get("fields", [])) != sorted(f)) \
                    or bool(m.get("direct_unstable")) != u:
                diffs.append(f"{cid}/{arm}")
    check("independent re-derivation agrees with results/matrix.json on every verdict, field and stability flag",
          not diffs, ", ".join(diffs[:8]))

    # 4. headline numbers
    S = matrix["summary"]
    ctl = [c["id"] for c in prereg["cases"] if c["cat"] == "control"]
    ctl_ok = sum(1 for c in ctl if D[c]["arms"]["A"][0] == "match")
    check("negative controls match in arm A (10/10 required)", ctl_ok == 10 and S["controls_match_A"] == ctl_ok, f"{ctl_ok}/10")
    reps = [r for r in D.values() if "repeat_same" in r]
    check("studionet repeat control identical", reps and all(r["repeat_same"] for r in reps), f"{sum(r['repeat_same'] for r in reps)}/{len(reps)}")
    tests = {c["id"]: c for c in prereg["cases"] if c["cat"] != "control" and D[c["id"]]["arms"]["A"][0] in ("match", "diverge")}
    ndiv = sum(1 for k in tests if D[k]["arms"]["A"][0] == "diverge")
    npred = sum(1 for k, c in tests.items() if D[k]["arms"]["A"][0] == c["predict"])
    check("decided test cases", S["tests_decided_A"] == len(tests), str(len(tests)))
    check("divergent test cases (arm A)", S["divergent_A"] == ndiv, str(ndiv))
    check("correct predictions (arm A)", S["prediction_correct_A"] == npred, f"{npred}/{len(tests)}")
    for arm in "BC":
        same = sum(1 for k in tests if D[k]["arms"].get(arm, ("",))[0] == D[k]["arms"]["A"][0])
        check(f"arm {arm} gives the same verdict as arm A", S[f"A_vs_{arm}_same_verdict"] == same, f"{same}/{len(tests)}")
    und = sum(1 for k in tests if D[k]["arms"]["A"][0] == "diverge" and mrows[k].get("doc_class") == "undocumented")
    check("undocumented divergences counted", S["doc_classes_A"].get("undocumented", 0) == und, str(und))

    # 5. reproductions: every minimal reproducer diverges in Direct (2 runs) and on studionet (main run + repro run)
    rp = os.path.join(ROOT, "reproducers", "repro.json")
    if os.path.exists(rp):
        rj = json.load(open(rp))
        ev = events("data/repro_studionet.jsonl", "repro")
        runs = {}
        for arm in ("A", "B"):
            for r in jl(f"data/repro_direct_{arm}.jsonl"):
                runs[(arm, r["case"], r["run"])] = r
        res = {"A": [], "B": []}
        for c in rj["cases"]:
            jobs = [j for j in ev if j.split("#")[0] == c["id"] and "dump" in ev[j]]
            if not jobs:
                continue
            s_ = studio_outcome(c, ev[jobs[0]])
            for arm in ("A", "B"):
                both = [runs.get((arm, c["id"], k)) for k in (1, 2)]
                if all(both) and all(fields(direct_outcome(r), s_) for r in both):
                    res[arm].append(c["id"])
        n = len(rj["cases"])
        miss = sorted(set(c["id"] for c in rj["cases"]) - set(res["A"]))
        check("every minimal reproducer diverges from its studionet run in BOTH Direct runs (arm A)", not miss,
              f"{len(res['A'])}/{n}" + (f"; not reproduced: {', '.join(miss)}" if miss else ""))
        print(f"INFO reproducers diverging in both runs in arm B (aa8f27f): {len(res['B'])}/{n}")

    print()
    print("ALL CHECKS PASS" if not FAILS else f"{len(FAILS)} CHECK(S) FAILED")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
