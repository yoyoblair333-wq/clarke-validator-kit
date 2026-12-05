#!/usr/bin/env python3
"""Build results/results.json and results/RESULTS.md from the raw logs (standard library only).

    python3 -I scripts/analyze.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

R = common.ROOT


def jl(name):
    p = os.path.join(R, "data", name)
    return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


def studionet_view(events):
    """job -> {"deploy": rec, "steps": {key: rec}} with receipts / reads merged."""
    jobs = {}
    for e in events:
        j = jobs.setdefault(e["job"], {"deploy": None, "steps": {}, "tx": {}})
        if e["event"] == "sent":
            j["tx"][e["step"]] = e["tx"]
        if e["event"] in ("receipt", "send_error"):
            rec = dict(e)
            if e["event"] == "send_error":
                rec["send_error"] = True
            if e["step"] == "deploy":
                j["deploy"] = rec
            else:
                j["steps"][e["step"]] = rec
        if e["event"] == "read":
            j["steps"][e["step"]] = e
        if e["event"] == "deployed":
            j["contract"] = e["contract"]
        if e["event"] == "skipped":
            j["steps"][e["step"]] = {"skipped": True}
    return jobs


def stud_outcome(case_steps, j, after=None):
    steps = []
    for i, s in enumerate(case_steps):
        r = j["steps"].get(f"s{i}")
        if r is not None and r.get("skipped"):
            r = None
        steps.append((s, r))
    o = common.outcome(j["deploy"], steps)
    if o == "WORKS" and after is not None:
        r = j["steps"].get("after_helper")
        if r is None or not common.judge(after["expect"], r):
            o = "MISMATCH" if r is not None and r.get("ok") else ("NOT_RUN" if r is None else "READ_FAIL")
    return o


def first_fail(case_steps, j):
    if j["deploy"] is None or common.tx_class(j["deploy"]) != "OK":
        return "deploy"
    for i, s in enumerate(case_steps):
        r = j["steps"].get(f"s{i}")
        if r is None or r.get("skipped"):
            return f"s{i} {s['method']} (not run)"
        if s["op"] == "write":
            if common.tx_ok(r) == ("error" in s["expect"]):
                return f"s{i} {s['method']}"
        elif not common.judge(s["expect"], r, r.get("sender")):
            return f"s{i} {s['method']}"
    return None


def direct_outcome(rec, case_steps):
    if rec is None:
        return "NOT_RUN"
    if rec.get("timeout") or rec.get("crash"):
        return "CRASH"
    if not rec["deploy"]["ok"]:
        return "DEPLOY_FAIL"
    for s, r in zip(case_steps, rec["steps"]):
        if r["pass"]:
            continue
        if s["op"] == "write":
            return "CALL_FAIL" if (not r["ok"] and "error" not in s["expect"]) else "MISMATCH"
        return "READ_FAIL" if (not r["ok"] and "error" not in s["expect"]) else "MISMATCH"
    return "WORKS"


def lint_map(rows):
    m = {}
    for r in rows:
        j = r.get("json") or {}
        codes = sorted({w.get("code") for w in (j.get("lint") or {}).get("warnings", []) if str(w.get("code", "")).startswith("E")}
                       | {e.get("code") for e in (j.get("validate") or {}).get("errors", [])})
        m[(r["id"], r["variant"], r["linter"])] = {"ok": bool(j.get("ok")), "codes": codes}
    return m


def main():
    C = common.load_cases()
    cases = {c["id"]: c for c in C["cases"]}
    sv = studionet_view(jl("studionet.jsonl"))
    rr = studionet_view(jl("studionet_rerun.jsonl"))  # amendment 2: B12/B13 outcomes come from the re-run
    void = {b: sv.pop(b) for b in ("B12", "B13") if b in sv}
    for b in ("B12", "B13"):
        if b + "r" in rr:
            sv[b] = rr[b + "r"]
    sv["HELPER2"] = rr.get("HELPER2")
    svc = studionet_view(jl("studionet_corrections.jsonl"))
    dr = {r["id"]: r for r in jl("direct.jsonl")}
    drc = {r["id"]: r for r in jl("direct_corrections.jsonl")}
    lm = lint_map(jl("lint.jsonl"))
    lmc = lint_map(jl("lint_corrections.jsonl"))
    sent = [e for e in jl("studionet.jsonl") + jl("studionet_rerun.jsonl") + jl("studionet_corrections.jsonl")
            + jl("studionet_probes.jsonl") if e["event"] == "sent"]
    out = {"docs_commit": C["docs_commit"], "complete": [], "fragments": [], "controls": {}, "corrections": [],
           "transactions_sent": len(sent), "tx_hashes": sorted({e["tx"] for e in sent})}
    for bid, c in cases.items():
        corr = os.path.exists(os.path.join(R, "corrections", bid + ".py"))
        if c["kind"] == "complete":
            j = sv.get(bid, {"deploy": None, "steps": {}, "tx": {}})
            o = stud_outcome(c["steps"], j, c.get("after_helper"))
            row = {"id": bid, "file": c["file"], "lines": [c["first_line"], c["last_line"]], "web": c["web"],
                   "llm": c["llm"], "studionet": o, "first_failure": first_fail(c["steps"], j) if o != "WORKS" else None,
                   "deploy_tx": j["tx"].get("deploy"), "write_txs": {k: v for k, v in j["tx"].items() if k != "deploy"},
                   "contract": j.get("contract"), "predicted": c["predict"],
                   "direct": direct_outcome(dr.get(bid), c["steps"]),
                   "lint_patched": lm.get((bid, "as_written", "patched"), {}),
                   "lint_stock": lm.get((bid, "as_written", "stock"), {}),
                   "deploy_status": (j["deploy"] or {}).get("status"), "deploy_exec": (j["deploy"] or {}).get("exec")}
            row["excluded_from_primary"] = bool(c["web"] and o in ("NO_CONSENSUS", "CALL_FAIL"))
            out["complete"].append(row)
        else:
            d = direct_outcome(dr.get(bid), c["steps"])
            l1 = lm.get((bid, "w1", "patched"), {})
            l2 = lm.get((bid, "w2", "patched"), {})
            works = bool(l2.get("ok")) and d == "WORKS"
            out["fragments"].append({"id": bid, "file": c["file"], "lines": [c["first_line"], c["last_line"]],
                                     "lint_w1": l1, "lint_w2": l2, "lint_w2_stock": lm.get((bid, "w2", "stock"), {}),
                                     "direct_w2": d, "works": works})
        if corr:
            cc = {"id": bid, "kind": c["kind"],
                  "lint": lmc.get((bid, "corrected" if c["kind"] == "complete" else "corrected_w2", "patched"), {}),
                  "direct": direct_outcome(drc.get(bid), c["steps"])}
            if c["kind"] == "complete" and (bid + "c") in svc:
                j = svc[bid + "c"]
                cc["studionet"] = stud_outcome(c["steps"], j, c.get("after_helper"))
                cc["deploy_tx"] = j["tx"].get("deploy")
                cc["write_txs"] = {k: v for k, v in j["tx"].items() if k != "deploy"}
            out["corrections"].append(cc)
    b14 = cases["B14"]
    for nc in ("NC1", "NC2"):
        j = sv.get(nc, {"deploy": None, "steps": {}, "tx": {}})
        steps = b14["steps"] if nc == "NC1" else []
        out["controls"][nc] = {"studionet": stud_outcome(steps, j), "deploy_tx": j["tx"].get("deploy"),
                               "write_txs": {k: v for k, v in j["tx"].items() if k != "deploy"},
                               "direct": direct_outcome(dr.get(nc), b14["steps"]),
                               "lint_patched_ok": lm.get((nc, "control", "patched"), {}).get("ok"),
                               "lint_stock_ok": lm.get((nc, "control", "stock"), {}).get("ok")}
    h, h2 = sv.get("HELPER") or {}, sv.get("HELPER2") or {}
    out["helper"] = {"v1_deploy_tx": h.get("tx", {}).get("deploy"), "v1_exec": (h.get("deploy") or {}).get("exec"),
                     "v1_leader_result": (h.get("deploy") or {}).get("leader_result"),
                     "v2_deploy_tx": h2.get("tx", {}).get("deploy"), "v2_contract": h2.get("contract"),
                     "v2_exec": (h2.get("deploy") or {}).get("exec")}
    out["void_first_attempt"] = {b: {"deploy_tx": j["tx"].get("deploy"),
                                     "write_txs": {k: v for k, v in j["tx"].items() if k != "deploy"},
                                     "outcome_if_counted": stud_outcome(cases[b]["steps"], j, cases[b].get("after_helper"))}
                                 for b, j in void.items()}
    fp = os.path.join(R, "data/fee_probe.json")
    if os.path.exists(fp):
        f = json.load(open(fp))
        out["fee_probe"] = {"plain_totalMessageFees": f["plain"]["totalMessageFees"],
                            **{k: {"totalMessageFees": v.get("totalMessageFees"),
                                   "message_allocations": len(v.get("message_allocations") or [])}
                               for k, v in f["for_write"].items()}}
    comp = out["complete"]
    sec = [r["id"] for r in comp if r["studionet"] != "WORKS"]
    prim = [r["id"] for r in comp if r["studionet"] != "WORKS" and not r["excluded_from_primary"]]
    out["hypothesis"] = {"n_complete": len(comp), "primary_failures": prim, "secondary_failures": sec,
                         "threshold": 3, "holds_primary": len(prim) >= 3}
    out["fragment_summary"] = {"n": len(out["fragments"]), "works": sum(f["works"] for f in out["fragments"]),
                               "lint_w2_ok": sum(bool(f["lint_w2"].get("ok")) for f in out["fragments"]),
                               "direct_works": sum(f["direct_w2"] == "WORKS" for f in out["fragments"])}
    os.makedirs(os.path.join(R, "results"), exist_ok=True)
    json.dump(out, open(os.path.join(R, "results/results.json"), "w"), indent=1, sort_keys=True)
    open(os.path.join(R, "results/results.json"), "a").write("\n")
    render(out)
    print(json.dumps(out["hypothesis"]), json.dumps(out["fragment_summary"]), "sent", out["transactions_sent"])


def short(h):
    return f"`{h[:10]}…{h[-6:]}`" if h else "—"


def render(o):
    L = ["# Results (generated by `scripts/analyze.py` from `data/`; `verify.py` re-derives it)", "",
         f"Docs commit `{o['docs_commit'][:7]}`. Studionet transactions sent: **{o['transactions_sent']}** (budget 55).", "",
         "## Complete blocks on studionet (as written)", "",
         "| Block | Page | Lines | Studionet | First failing step | Predicted | Direct Mode | Lint (patched) | Deploy tx | Write tx(s) |",
         "|:--|:--|:--|:--|:--|:--|:--|:--|:--|:--|"]
    for r in o["complete"]:
        page = r["file"].split("/")[-2] + "/" + r["file"].split("/")[-1]
        tags = (" (web)" if r["web"] else "") + (" (LLM)" if r["llm"] else "")
        lint = "ok" if r["lint_patched"].get("ok") else "not ok " + ",".join(r["lint_patched"].get("codes", []))
        L.append(f"| {r['id']}{tags} | `{page}` | {r['lines'][0]}–{r['lines'][1]} | **{r['studionet']}** | "
                 f"{r['first_failure'] or ''} | {r['predicted']} | {r['direct']} | {lint} | {short(r['deploy_tx'])} | "
                 + ", ".join(short(v) for v in r["write_txs"].values()) + " |")
    hy = o["hypothesis"]
    L += ["", f"Hypothesis (≥ 3 of {hy['n_complete']} fail): primary failures {len(hy['primary_failures'])} "
          f"({', '.join(hy['primary_failures'])}); secondary {len(hy['secondary_failures'])} "
          f"({', '.join(hy['secondary_failures'])}). **H {'holds' if hy['holds_primary'] else 'does not hold'}.**", "",
          "## Fragments (wrapped; lint and Direct Mode only)", "",
          "| Block | Page | Lines | Lint W1 | Lint W2 | Direct W2 | Works |", "|:--|:--|:--|:--|:--|:--|:--|"]
    for f in o["fragments"]:
        page = f["file"].split("/")[-2] + "/" + f["file"].split("/")[-1]

        def lt(x):
            return "ok" if x.get("ok") else "not ok " + ",".join(x.get("codes", []))
        L.append(f"| {f['id']} | `{page}` | {f['lines'][0]}–{f['lines'][1]} | {lt(f['lint_w1'])} | {lt(f['lint_w2'])} | "
                 f"{f['direct_w2']} | {'yes' if f['works'] else 'no'} |")
    fs = o["fragment_summary"]
    L += ["", f"Fragments: {fs['works']}/{fs['n']} work; lint W2 ok {fs['lint_w2_ok']}/{fs['n']}; Direct Mode W2 works "
          f"{fs['direct_works']}/{fs['n']}.", "", "## Controls", "", "| Control | Studionet | Direct | Lint patched | Lint stock | Deploy tx |",
          "|:--|:--|:--|:--|:--|:--|"]
    for k, v in o["controls"].items():
        L.append(f"| {k} | {v['studionet']} | {v['direct']} | {v['lint_patched_ok']} | {v['lint_stock_ok']} | {short(v['deploy_tx'])} |")
    L += ["", "## Corrected blocks", "", "| Block | Kind | Lint (patched) | Direct | Studionet | Deploy tx |", "|:--|:--|:--|:--|:--|:--|"]
    for c in o["corrections"]:
        L.append(f"| {c['id']} | {c['kind']} | {'ok' if c['lint'].get('ok') else 'not ok ' + ','.join(c['lint'].get('codes', []))} | "
                 f"{c['direct']} | {c.get('studionet', '—')} | {short(c.get('deploy_tx'))} |")
    L += ["", "Full transaction hashes: `results/results.json` (`tx_hashes`, and per block)."]
    open(os.path.join(R, "results/RESULTS.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
