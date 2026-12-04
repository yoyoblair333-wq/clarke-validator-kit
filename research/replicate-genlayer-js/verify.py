"""Independent re-derivation of every headline number, from the raw logs only.

usage: python3 -I verify.py            (exit 0 = all PASS)

Shares no code with scripts/build_results.py. It reads the plain-text vitest logs (data/logs/*.log, the
"✓ / × / ↓" lines and the "Tests ..." footer), the typecheck logs, and the JSONL step and request logs,
recomputes each number, and compares it with data/results/summary.json. It also recomputes every
SHA-256 in MANIFEST.json.
"""
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
LOGS = ROOT / "data/logs"
results = []


def check(name, derived, reported):
    ok = derived == reported
    results.append((name, derived, reported, ok))


def marks(log):
    """Per-test marks from a vitest verbose log: ✓ passed, × failed, ↓ skipped."""
    out = {}
    for ln in (LOGS / log).read_text().splitlines():
        m = re.match(r"\s*([✓×↓])\s+tests/\S+\s+>\s+(.*?)(?:\s+\d+ms)?$", ln)
        if m:
            out[m.group(2).strip()] = {"✓": "passed", "×": "failed", "↓": "skipped"}[m.group(1)]
    return out


def footer(log):
    """The 'Tests  N failed | M passed | K skipped (T)' footer."""
    txt = (LOGS / log).read_text()
    m = re.findall(r"^\s*Tests\s+(.*)\((\d+)\)\s*$", txt, re.M)
    if not m:
        return {}
    parts, total = m[-1]
    d = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|skipped)", parts)}
    d["total"] = int(total)
    return d


def counts(mk, log=None):
    """Per-status counts from the per-test lines; vitest's verbose log does not list skipped tests,
    so their number comes from the footer."""
    c = {}
    for v in mk.values():
        c[v] = c.get(v, 0) + 1
    if log and footer(log).get("skipped"):
        c["skipped"] = footer(log)["skipped"]
    return c


def jsonl(p):
    p = ROOT / p
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def main():
    s = {k: v[0] for k, v in json.loads((ROOT / "data/results/summary.json").read_text()).items() if not k.startswith("_")}

    u = footer("01-unit.log")
    check("unit_tests_total", u.get("total"), s["unit_tests_total"])
    check("unit_tests_passed", u.get("passed"), s["unit_tests_passed"])
    files = re.search(r"Test Files\s+(\d+) passed", (LOGS / "01-unit.log").read_text())
    check("unit_test_files", int(files.group(1)) if files else None, s["unit_test_files"])
    up = footer("06-unit-patched.log")
    check("unit_tests_patched_passed", up.get("passed"), s["unit_tests_patched_passed"])
    check("unit_tests_patched_total", up.get("total"), s["unit_tests_patched_total"])

    sm = marks("03-smoke.log")
    check("smoke_as_documented", counts(sm), s["smoke_as_documented"])
    f3 = footer("03-smoke.log")
    check("smoke_as_documented (footer)", {k: f3[k] for k in ("failed", "passed") if k in f3}, s["smoke_as_documented"])
    fetch_failed = len(re.findall(r"^GenLayer RPC error \(eth_chainId\): fetch failed", (LOGS / "03-smoke.log").read_text(), re.M))
    results.append(("smoke 03: eth_chainId 'fetch failed' lines (>0 means host unreachable)", fetch_failed, ">0", fetch_failed > 0))
    sp = marks("05-smoke-patched.log")
    check("smoke_patched_blocked_network", counts(sp, "05-smoke-patched.log"), s["smoke_patched_blocked_network"])
    # vacuous = passed as documented, not passed once patch 01 is in (failed, or skipped = absent from the lines)
    vac = sorted(t for t, v in sm.items() if v == "passed" and sp.get(t) != "passed")
    check("smoke_vacuous_passes", len(vac), s["smoke_vacuous_passes"])
    absent = sum(1 for t in sm if t not in sp)
    check("05: tests absent from per-test lines == footer skipped", absent, footer("05-smoke-patched.log").get("skipped"))
    if (LOGS / "10-smoke-studionet.log").exists():
        check("smoke_on_studionet", counts(marks("10-smoke-studionet.log"), "10-smoke-studionet.log"), s["smoke_on_studionet"])

    steps = {}
    for r in jsonl("data/studionet/04-studionet-steps.jsonl"):
        steps[r["id"]] = r
    check("studionet_steps_total", len(steps), s["studionet_steps_total"])
    oc = {}
    for r in steps.values():
        oc[r["outcome"]] = oc.get(r["outcome"], 0) + 1
    check("studionet_steps_by_outcome", oc, s["studionet_steps_by_outcome"])

    req = jsonl("data/studionet/04-studionet-requests.jsonl")
    check("studionet_requests_harness", len(req), s["studionet_requests_harness"])
    tx = sum(1 for r in req for m in r["method"].split(",") if m in ("eth_sendRawTransaction", "sim_fundAccount"))
    check("studionet_tx_sent_harness", tx, s["studionet_tx_sent_harness"])
    per = {}
    for r in req:
        per[r["t"][:16]] = per.get(r["t"][:16], 0) + 1
    check("studionet_max_req_per_clock_minute_harness", max(per.values()) if per else 0,
          s["studionet_max_req_per_clock_minute_harness"])
    smoke_req = jsonl("data/logs/10-smoke-studionet-requests.jsonl")
    check("studionet_requests_smoke", len(smoke_req), s["studionet_requests_smoke"])
    preq = jsonl("data/studionet-patched/04-studionet-requests.jsonl")
    ptx = sum(1 for r in preq for m in r["method"].split(",") if m in ("eth_sendRawTransaction", "sim_fundAccount"))
    check("studionet_tx_sent_patched_run", ptx, s["studionet_tx_sent_patched_run"])
    # governor: budget and rate, over every request this folder sent
    all_req = req + smoke_req + preq
    total_tx = tx + ptx
    results.append(("governor: transactions sent <= 80", total_tx, "<=80", total_tx <= 80))
    allper = {}
    for r in all_req:
        allper[r["t"][:16]] = allper.get(r["t"][:16], 0) + 1
    mx = max(allper.values()) if allper else 0
    results.append(("governor: requests in any clock minute (all logs) <= 30", mx, "<=30", mx <= 30))

    def obs(sid):
        return steps.get(sid, {}).get("observed", "")

    check("sdk_rejects_no_fee_deploy_before_send", "threw=true sent=0 msg=fees are required" in obs("S03"),
          s["sdk_rejects_no_fee_deploy_before_send"])
    check("sdk_rejects_no_fee_write_before_send", "threw=true sent=0 msg=fees are required" in obs("S09"),
          s["sdk_rejects_no_fee_write_before_send"])
    for sid, key in (("S04", "fixture_py_test_runner_leader_payload"), ("S05", "latest_runner_leader_payload")):
        m = re.search(r"leader=contract_error:(.*)$", obs(sid))
        check(key, m.group(1).strip() if m else None, s[key])
    m = re.search(r"exec=(\w+)", obs("S06"))
    check("pinned_runner_exec_result", m.group(1) if m else None, s["pinned_runner_exec_result"])
    m = re.search(r"sent->observed final ([\d.]+)s", obs("S07"))
    check("write_sent_to_observed_final_s", float(m.group(1)) if m else None, s["write_sent_to_observed_final_s"])
    m = re.search(r"forWrite\.feeValue=(\d+) generic\.feeValue=(\d+)", obs("S10"))
    check("fee_per_write_quote_wei", m.group(1) if m else None, str(s["fee_per_write_quote_wei"]))
    check("fee_generic_estimate_wei", m.group(2) if m else None, str(s["fee_generic_estimate_wei"]))
    check("fee_generic_over_per_write_ratio", round(int(m.group(2)) / int(m.group(1)), 1) if m else None,
          s["fee_generic_over_per_write_ratio"])
    m = re.search(r'"trace_err":"(.*?)"\}', obs("S11").replace('\\"', "'"))
    check("debugTrace_on_studionet mentions gen_dbg_traceTransaction",
          "gen_dbg_traceTransaction" in obs("S11"), "gen_dbg_traceTransaction" in str(s["debugTrace_on_studionet"]))
    check("sdk_fundAccount_on_studionet", "Client is not connected to the localnet" in obs("S02"),
          s["sdk_fundAccount_on_studionet"] == "Client is not connected to the localnet")

    def tc(log):
        txt = (LOGS / log).read_text()
        defects = set()
        for ln in txt.splitlines():
            m = re.match(r"\s+README\.md:(\d+) block \d+ (TS\d+) (.*)", ln)
            if m and not ('"0x..."' in m.group(3) or "ethereum" in m.group(3)):
                defects.add((int(m.group(1)), m.group(2)))
        return defects
    d07, d07b, d09 = tc("07-readme-typecheck.log"), tc("07b-readme-typecheck-comma-fixed.log"), tc("09-readme-typecheck-patched.log")
    check("readme_defects_visible", len(d07), s["readme_defects_visible"])
    check("readme_defects_distinct_original", len(d07 | d07b), s["readme_defects_distinct_original"])
    check("readme_defects_after_patch04", len(d09), s["readme_defects_after_patch04"])
    probe = json.loads((ROOT / "data/results/08-readme-runtime-probe.json").read_text())
    check("readme_network_key_chain_id", probe["network_key_chain_id"], s["readme_network_key_chain_id"])

    man = json.loads((ROOT / "MANIFEST.json").read_text())
    bad = [f["path"] for f in man["files"]
           if hashlib.sha256((ROOT / f["path"]).read_bytes()).hexdigest() != f["sha256"]]
    results.append(("MANIFEST.json sha256 of every listed file", f"{len(man['files']) - len(bad)}/{len(man['files'])} match",
                    "all match", not bad))

    w = max(len(r[0]) for r in results)
    for name, derived, reported, ok in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{w}}  derived={derived}  reported={reported}")
    n_ok = sum(r[3] for r in results)
    print(f"\n{n_ok}/{len(results)} PASS")
    return 0 if n_ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
