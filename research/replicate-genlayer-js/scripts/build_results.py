"""Build the results tables and summary.json from the raw run outputs in data/.

usage: python3 -I scripts/build_results.py [folder]   (default: this script's parent folder)

Inputs (all produced by run_all.sh): data/results/*.vitest.json, data/results/*readme-typecheck*.json,
data/results/08-readme-runtime-probe.json, data/studionet/04-studionet-steps.jsonl,
data/studionet/04-studionet-requests.jsonl, data/studionet-patched/04-studionet-steps.jsonl (optional).
Outputs: data/results/tests.csv, studionet_steps.csv, readme_diagnostics.csv, summary.json.
Every number in summary.json names the file (and field or filter) it was counted from.
"""
import csv
import json
import pathlib
import re
import sys
from collections import Counter

VITEST_RUNS = [  # run id, file, what it is
    ("01-unit", "01-unit.vitest.json", "unit suite as CI runs it (npm test = vitest --typecheck)"),
    ("03-smoke", "03-smoke.vitest.json", "smoke suite as documented (npm run test:smoke), 3 testnets"),
    ("05-smoke-patched", "05-smoke-patched.vitest.json", "smoke suite with patch 01, same blocked network"),
    ("06-unit-patched", "06-unit-patched.vitest.json", "unit suite with patch 03"),
    ("10-smoke-studionet", "10-smoke-studionet.vitest.json", "smoke suite with patches 01+02, SMOKE_CHAINS=Studionet"),
]
TRANSPORT = re.compile(r"fetch failed|HTTP request failed|ECONNREFUSED|ENOTFOUND", re.I)


def classify(status: str, failure: str, name: str) -> str:
    if status == "passed":
        return "pass"
    if status in ("skipped", "pending", "todo"):
        return "skipped"
    if TRANSPORT.search(failure):
        return "environment: host unreachable from sandbox"
    if re.search(r"staking|stakingContract|not supported on this chain", failure, re.I):
        return "not applicable on studionet: no staking contract"
    if re.search(r"does not exist|not available|method not found", failure, re.I):
        return "studionet behaviour: RPC method not served"
    return "other (see log)"


def vitest_rows(res_dir: pathlib.Path):
    rows = []
    for run, fname, _desc in VITEST_RUNS:
        f = res_dir / fname
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        for tr in d["testResults"]:
            file = tr["name"].split("/tests/")[-1]
            for a in tr["assertionResults"]:
                fail = " ".join(a.get("failureMessages") or [])
                rows.append({"run": run, "file": file, "test": a["fullName"], "status": a["status"],
                             "duration_ms": round(a.get("duration") or 0, 1),
                             "class": classify(a["status"], fail, a["fullName"]),
                             "first_error": re.sub(r"\s+", " ", fail)[:160]})
    return rows


def vacuous_passes(rows):
    """Smoke tests that passed in run 03 but fail or skip once patch 01 removes the early returns / transport pass."""
    before = {r["test"]: r["status"] for r in rows if r["run"] == "03-smoke"}
    after = {r["test"]: r["status"] for r in rows if r["run"] == "05-smoke-patched"}
    return sorted(t for t, s in before.items() if s == "passed" and after.get(t) in ("failed", "skipped"))


def last_steps(path: pathlib.Path):
    """Last record per step id (the steps file is append-only; earlier attempts stay in it)."""
    out, attempts = {}, Counter()
    if not path.exists():
        return out, attempts
    for line in path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["id"]] = r
            attempts[r["id"]] += 1
    return out, attempts


def request_stats(path: pathlib.Path):
    recs = [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []
    per_min = Counter(r["t"][:16] for r in recs)
    methods = Counter(m for r in recs for m in r["method"].split(","))
    tx = sum(methods[m] for m in ("eth_sendRawTransaction", "sim_fundAccount"))
    return {"requests": len(recs), "max_requests_in_one_clock_minute": max(per_min.values()) if per_min else 0,
            "tx_sent": tx, "http_non_200": sum(1 for r in recs if r.get("status") != 200),
            "rpc_errors": Counter(str(r.get("err_code")) for r in recs if "err_code" in r),
            "methods": dict(methods)}


def readme_rows(res_dir: pathlib.Path):
    rows = []
    for run in ("07-readme-typecheck", "07b-readme-typecheck-comma-fixed", "09-readme-typecheck-patched"):
        f = res_dir / f"{run}.json"
        if not f.exists():
            continue
        for d in json.loads(f.read_text())["diagnostics"]:
            m = d["message"]
            if d["code"] == "TS2322" and '"0x..."' in m:
                kind = "not a defect: placeholder hash"
            elif "ethereum" in m and "Window" in m:
                kind = "not a defect: browser wallet global"
            else:
                kind = "docs defect: example does not compile"
            rows.append({"run": run, "readme_line": d["readme_line"], "block": d["block"], "code": d["code"],
                         "kind": kind, "message": m[:200]})
    return rows


def defect_count(rows, run):
    return sum(1 for r in rows if r["run"] == run and r["kind"].startswith("docs defect"))


def write_csv(path, rows, fields):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(root: str = "") -> dict:
    base = pathlib.Path(root) if root else pathlib.Path(__file__).resolve().parent.parent
    res = base / "data/results"
    rows = vitest_rows(res)
    write_csv(res / "tests.csv", rows, ["run", "file", "test", "status", "duration_ms", "class", "first_error"])

    def count(run, field="status"):
        return dict(Counter(r[field] for r in rows if r["run"] == run))

    steps, attempts = last_steps(base / "data/studionet/04-studionet-steps.jsonl")
    psteps, _ = last_steps(base / "data/studionet-patched/04-studionet-steps.jsonl")
    step_rows = [{"id": k, "title": v["title"], "expect": v["expect"], "outcome": v["outcome"],
                  "attempts": attempts[k], "elapsed_s": v.get("elapsed_s"), "observed": v.get("observed", "")[:300]}
                 for k, v in sorted(steps.items())]
    write_csv(res / "studionet_steps.csv", step_rows, ["id", "title", "expect", "outcome", "attempts", "elapsed_s", "observed"])

    rrows = readme_rows(res)
    write_csv(res / "readme_diagnostics.csv", rrows, ["run", "readme_line", "block", "code", "kind", "message"])
    rs = request_stats(base / "data/studionet/04-studionet-requests.jsonl")
    rs_p = request_stats(base / "data/studionet-patched/04-studionet-requests.jsonl")
    rs_s = request_stats(base / "data/logs/10-smoke-studionet-requests.jsonl")
    probe_f = res / "08-readme-runtime-probe.json"
    probe = json.loads(probe_f.read_text()) if probe_f.exists() else {}

    def d(sid, *keys):
        v = steps.get(sid, {}).get("data") or {}
        for k in keys:
            v = (v or {}).get(k) if isinstance(v, dict) else None
        return v

    summary = {
        "_sources": "each value: [number, source]",
        "unit_tests_total": [sum(count("01-unit").values()), "data/results/tests.csv run=01-unit"],
        "unit_tests_passed": [count("01-unit").get("passed", 0), "data/results/tests.csv run=01-unit status=passed"],
        "unit_test_files": [len({r["file"] for r in rows if r["run"] == "01-unit"}), "data/results/tests.csv run=01-unit distinct file"],
        "unit_tests_patched_passed": [count("06-unit-patched").get("passed", 0), "data/results/tests.csv run=06-unit-patched status=passed"],
        "unit_tests_patched_total": [sum(count("06-unit-patched").values()), "data/results/tests.csv run=06-unit-patched"],
        "smoke_as_documented": [count("03-smoke"), "data/results/tests.csv run=03-smoke"],
        "smoke_as_documented_failures_by_class": [count("03-smoke", "class"), "data/results/tests.csv run=03-smoke class"],
        "smoke_vacuous_passes": [len(vacuous_passes(rows)), "tests.csv: passed in 03-smoke, failed/skipped in 05-smoke-patched"],
        "smoke_vacuous_pass_tests": [vacuous_passes(rows), "same"],
        "smoke_patched_blocked_network": [count("05-smoke-patched"), "data/results/tests.csv run=05-smoke-patched"],
        "smoke_on_studionet": [count("10-smoke-studionet"), "data/results/tests.csv run=10-smoke-studionet"],
        "smoke_on_studionet_by_class": [count("10-smoke-studionet", "class"), "data/results/tests.csv run=10-smoke-studionet class"],
        "studionet_steps_total": [len(steps), "data/studionet/04-studionet-steps.jsonl (last record per id)"],
        "studionet_steps_by_outcome": [dict(Counter(v["outcome"] for v in steps.values())), "same, field outcome"],
        "studionet_requests_harness": [rs["requests"], "data/studionet/04-studionet-requests.jsonl lines"],
        "studionet_max_req_per_clock_minute_harness": [rs["max_requests_in_one_clock_minute"], "same, grouped by t[:16]"],
        "studionet_tx_sent_harness": [rs["tx_sent"], "same, methods eth_sendRawTransaction + sim_fundAccount"],
        "studionet_tx_sent_patched_run": [rs_p["tx_sent"], "data/studionet-patched/04-studionet-requests.jsonl"],
        "studionet_requests_smoke": [rs_s["requests"], "data/logs/10-smoke-studionet-requests.jsonl lines"],
        "studionet_max_req_per_clock_minute_smoke": [rs_s["max_requests_in_one_clock_minute"], "same, grouped by t[:16]"],
        "studionet_http_non_200": [rs["http_non_200"] + rs_p["http_non_200"] + rs_s["http_non_200"], "all three request logs, status != 200"],
        "sdk_rejects_no_fee_deploy_before_send": [d("S03", "threw") is True and d("S03", "sent") == 0, "steps S03 data.threw/data.sent"],
        "sdk_rejects_no_fee_write_before_send": [d("S09", "threw") is True and d("S09", "sent") == 0, "steps S09 data.threw/data.sent"],
        "fixture_py_test_runner_leader_payload": [d("S04", "result_payload"), "steps S04 data.result_payload"],
        "latest_runner_leader_payload": [d("S05", "result_payload"), "steps S05 data.result_payload"],
        "pinned_runner_exec_result": [d("S06", "txExecutionResultName"), "steps S06 data.txExecutionResultName"],
        "write_sent_to_observed_final_s": [d("S07", "sent_to_observed_final_s"), "steps S07 data.sent_to_observed_final_s"],
        "readme_default_wait": [d("S07", "readme_default_wait"), "steps S07 data.readme_default_wait"],
        "fee_generic_estimate_wei": [d("S10", "generic_feeValue"), "steps S10 data.generic_feeValue"],
        "fee_generic_over_per_write_ratio": [round(int(d("S10", "generic_feeValue")) / int(d("S10", "forWrite_feeValue")), 1)
                                             if d("S10", "forWrite_feeValue") else None,
                                             "steps S10 data.generic_feeValue / data.forWrite_feeValue"],
        "fee_per_write_quote_wei": [d("S10", "forWrite_feeValue"), "steps S10 data.forWrite_feeValue"],
        "sdk_fundAccount_on_studionet": [d("S02", "sdk_fundAccount_msg"), "steps S02 data.sdk_fundAccount_msg"],
        "raw_sim_fundAccount_on_studionet": [d("S02", "raw_sim_fundAccount"), "steps S02 data.raw_sim_fundAccount"],
        "patched_sdk_fundAccount_on_studionet_threw": [((psteps.get("S02") or {}).get("data") or {}).get("sdk_fundAccount_threw"),
                                                       "data/studionet-patched/04-studionet-steps.jsonl S02 data.sdk_fundAccount_threw"],
        "debugTrace_on_studionet": [d("S11", "trace_err"), "steps S11 data.trace_err"],
        "readme_ts_blocks": [len(json.loads((res / "07-readme-typecheck.json").read_text())["blocks"]) if (res / "07-readme-typecheck.json").exists() else None,
                             "data/results/07-readme-typecheck.json blocks"],
        "readme_defects_visible": [defect_count(rrows, "07-readme-typecheck"), "readme_diagnostics.csv run=07 kind=docs defect"],
        "readme_defects_after_comma_fix": [defect_count(rrows, "07b-readme-typecheck-comma-fixed"), "readme_diagnostics.csv run=07b kind=docs defect"],
        "readme_defects_distinct_original": [len({(r["readme_line"], r["code"]) for r in rrows
                                                  if r["run"] in ("07-readme-typecheck", "07b-readme-typecheck-comma-fixed")
                                                  and r["kind"].startswith("docs defect")}),
                                             "readme_diagnostics.csv runs 07+07b, docs defects, distinct (line, code)"],
        "readme_defects_after_patch04": [defect_count(rrows, "09-readme-typecheck-patched"), "readme_diagnostics.csv run=09 kind=docs defect"],
        "readme_network_key_chain_id": [probe.get("network_key_chain_id"), "data/results/08-readme-runtime-probe.json network_key_chain_id"],
    }
    (res / "summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    return summary


if __name__ == "__main__":
    s = main(*sys.argv[1:2])
    for k, v in s.items():
        if not k.startswith("_"):
            print(f"{k}: {v[0]}")
