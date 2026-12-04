"""Parser and stats in scripts/build_results.py, on synthetic inputs."""
import json

import build_results as br


def test_classify_transport_failure_is_environment():
    assert br.classify("failed", "UnknownRpcError ... Details: fetch failed", "x") == "environment: host unreachable from sandbox"


def test_classify_pass_skip_and_method_missing():
    assert br.classify("passed", "", "x") == "pass"
    assert br.classify("skipped", "", "x") == "skipped"
    assert br.classify("failed", 'The method "gen_x" does not exist / is not available.', "x").startswith("studionet behaviour")


def test_vacuous_passes_are_passes_that_fail_or_skip_after_patch():
    rows = [
        {"run": "03-smoke", "test": "a", "status": "passed"},
        {"run": "03-smoke", "test": "b", "status": "passed"},
        {"run": "03-smoke", "test": "c", "status": "passed"},
        {"run": "05-smoke-patched", "test": "a", "status": "failed"},
        {"run": "05-smoke-patched", "test": "b", "status": "skipped"},
        {"run": "05-smoke-patched", "test": "c", "status": "passed"},
    ]
    assert br.vacuous_passes(rows) == ["a", "b"]


def test_last_steps_keeps_last_record_and_counts_attempts(tmp_path):
    f = tmp_path / "s.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in [
        {"id": "S02", "outcome": "error"}, {"id": "S02", "outcome": "pass"}, {"id": "S03", "outcome": "pass"}]) + "\n")
    last, attempts = br.last_steps(f)
    assert last["S02"]["outcome"] == "pass" and attempts["S02"] == 2 and attempts["S03"] == 1


def test_request_stats_counts_tx_and_peak_minute(tmp_path):
    f = tmp_path / "r.jsonl"
    recs = [{"t": "2026-12-04T20:11:01.000Z", "method": "eth_chainId", "status": 200},
            {"t": "2026-12-04T20:11:30.000Z", "method": "eth_sendRawTransaction", "status": 200},
            {"t": "2026-12-04T20:12:01.000Z", "method": "sim_fundAccount", "status": 200, "err_code": -32601},
            {"t": "2026-12-04T20:12:05.000Z", "method": "eth_getBalance", "status": 429}]
    f.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    s = br.request_stats(f)
    assert s["requests"] == 4 and s["tx_sent"] == 2 and s["max_requests_in_one_clock_minute"] == 2
    assert s["http_non_200"] == 1 and s["rpc_errors"]["-32601"] == 1


def test_readme_rows_separate_placeholders_from_defects(tmp_path):
    (tmp_path / "07-readme-typecheck.json").write_text(json.dumps({"diagnostics": [
        {"readme_line": 38, "block": 1, "code": "TS2322", "message": "Type '\"0x...\"' is not assignable to type 'Hash'."},
        {"readme_line": 90, "block": 4, "code": "TS2353", "message": "'network' does not exist in type 'ClientConfig'."},
        {"readme_line": 374, "block": 13, "code": "TS2339", "message": "Property 'ethereum' does not exist on type 'Window & typeof globalThis'."},
    ]}))
    rows = br.readme_rows(tmp_path)
    assert [r["kind"].split(":")[0] for r in rows] == ["not a defect", "docs defect", "not a defect"]
    assert br.defect_count(rows, "07-readme-typecheck") == 1


def test_summary_every_value_names_a_source():
    s = json.loads((br.pathlib.Path(__file__).resolve().parent.parent / "data/results/summary.json").read_text())
    for k, v in s.items():
        if k.startswith("_"):
            continue
        assert isinstance(v, list) and len(v) == 2 and isinstance(v[1], str) and v[1], k
