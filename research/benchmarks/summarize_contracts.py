"""Summarise results/raw/*.json (from bench_plugin.py) into results/contracts.json + a table."""
import json, pathlib, statistics as st
HERE = pathlib.Path(__file__).resolve().parent
rows = {}
for f in sorted((HERE / "results" / "raw").glob("*.json")):
    d = json.loads(f.read_text())["tests"]
    tests = {k: v for k, v in d.items() if k != "_setup"}
    prompts = [p for v in tests.values() for p in v["prompts"]]
    llm_tests = [v for v in tests.values() if v["prompts"]]
    secs = [v["seconds"] for v in tests.values()]
    p95 = sorted(prompts)[int(.95 * (len(prompts) - 1))] if prompts else 0
    rows[f.stem] = {
        "tests": len(tests), "passed": sum(1 for v in tests.values() if v.get("passed")),
        "prompts": len(prompts),
        "prompt_chars_median": int(st.median(prompts)) if prompts else 0,
        "prompt_chars_p95": p95, "prompt_chars_max": max(prompts) if prompts else 0,
        "approx_tokens_median": int(st.median(prompts) / 4) if prompts else 0,
        "approx_tokens_max": int(max(prompts) / 4) if prompts else 0,
        "web_calls": sum(v["web"] + v["render"] for v in tests.values()),
        "web_per_llm_test": round(sum(v["web"] + v["render"] for v in llm_tests) / len(llm_tests), 2) if llm_tests else 0,
        "prompts_per_llm_test": round(len(prompts) / len(llm_tests), 2) if llm_tests else 0,
        "test_ms_median": round(1000 * st.median(secs), 1), "test_ms_p95": round(1000 * sorted(secs)[int(.95 * (len(secs) - 1))], 1),
    }
(HERE / "results" / "contracts.json").write_text(json.dumps(rows, indent=2))
print("| Contract | Tests (pass) | LLM prompts | Prompt size median / p95 / max (chars) | ≈ tokens median / max | Prompts per LLM test | Web fetches per LLM test | Test time median / p95 |")
print("|---|---|---|---|---|---|---|---|")
for k, r in rows.items():
    print(f"| {k} | {r['tests']} ({r['passed']}) | {r['prompts']} | {r['prompt_chars_median']:,} / {r['prompt_chars_p95']:,} / {r['prompt_chars_max']:,} | "
          f"{r['approx_tokens_median']:,} / {r['approx_tokens_max']:,} | {r['prompts_per_llm_test']} | {r['web_per_llm_test']} | {r['test_ms_median']} / {r['test_ms_p95']} ms |")
