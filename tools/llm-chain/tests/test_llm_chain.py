import io
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import time

import pytest

import glv_llm_chain as g

KEY_A = "sk-or-v1-AAAAtestkeyAAAA0123456789abcdef"
KEY_B = "sk-ant-BBBBtestkeyBBBB0123456789abcdef"
KEY_C = "gm-CCCCtestkeyCCCC0123456789abcdef"
ALL_KEYS = {"KEY_A": KEY_A, "KEY_B": KEY_B, "KEY_C": KEY_C}


def be(host, models, key_env="KEY_A", provider="openai-compatible", priority=None, enabled=True):
    d = {"enabled": enabled, "host": host, "provider": provider, "key": "${ENV[%s]}" % key_env, "models": {}}
    for name, caps in models.items():
        d["models"][name] = dict(caps)
    if priority is not None:
        d["meta"] = {"priority": priority}
    return d


JI = {"supports_json": True, "supports_image": True}
J = {"supports_json": True}


def cfg_default(backends):
    return {"lua_script_path": "${exeDir}/../config/genvm-llm-default.lua", "backends": backends}


def cfg_greybox(backends):
    return {"lua_script_path": "${exeDir}/../config/genvm-llm-greybox.lua", "backends": backends}


def gb(caps, **pos):
    d = dict(caps)
    d["meta"] = {"greybox": pos}
    return d


def secrets(**over):
    env = dict(ALL_KEYS)
    env.update(over)
    return g.Secrets(env={k: v for k, v in env.items() if v is not None})


def codes(findings, sev=None):
    return {f.code for f in findings if sev is None or f.sev == sev}


def two_host_cfg(pa, pb, a_model="ok-a", b_model="ok-b", strategy="greybox"):
    bk = {
        "alpha": be(pa.url, {a_model: gb(JI, text=1, image=1)}, "KEY_A"),
        "beta": be(pb.url, {b_model: gb(JI, text=2, image=2)}, "KEY_B"),
    }
    return cfg_greybox(bk) if strategy == "greybox" else cfg_default(bk)


# ----------------------------------------------------------------- order and lint

def test_strategy_detection():
    assert g.strategy_of(cfg_default({})) == "default"
    assert g.strategy_of(cfg_greybox({})) == "greybox"
    assert g.strategy_of({"lua_script_path": "/x/my.lua"}) == "custom"


def test_default_order_priority_then_reverse_name_then_model_alpha():
    c = cfg_default({
        "aaa": be("https://a.example", {"m2": J, "m1": J}, "KEY_A"),
        "zzz": be("https://z.example", {"z": J}, "KEY_B"),
        "top": be("https://t.example", {"t": {}}, "KEY_C", priority=100),
    })
    order = g.try_order(c, secrets())
    assert [m.id for m in order["text"]] == ["top:t", "zzz:z", "aaa:m1", "aaa:m2"]
    # JSON requests skip the model without supports_json
    assert [m.id for m in order["json"]] == ["zzz:z", "aaa:m1", "aaa:m2"]
    assert order["image-text"] == []


def test_greybox_order_uses_text_and_image_chains():
    c = cfg_greybox({
        "a": be("https://a.example", {"x": gb(JI, text=2, image=1), "y": gb(J, text=1)}, "KEY_A"),
        "b": be("https://b.example", {"z": gb(JI, image=2)}, "KEY_B"),
    })
    order = g.try_order(c, secrets())
    assert [m.id for m in order["text"]] == ["a:y", "a:x"]
    assert [m.id for m in order["image-json"]] == ["a:x", "b:z"]


def test_backend_without_key_is_dropped_like_genvm():
    c = cfg_default({"a": be("https://a.example", {"x": JI}, "KEY_A"),
                     "b": be("https://b.example", {"y": JI}, "KEY_B")})
    order = g.try_order(c, secrets(KEY_B=None))
    assert [m.id for m in order["text"]] == ["a:x"]


def test_lint_single_provider_fails():
    c = cfg_default({"a": be("https://a.example", {"x": JI}, "KEY_A")})
    f, _ = g.lint(c, secrets())
    assert "L03" in codes(f, "FAIL")


def test_lint_two_backends_same_host_warns():
    c = cfg_default({"a": be("https://or.example", {"x": JI}, "KEY_A"),
                     "b": be("https://or.example", {"y": JI}, "KEY_B")})
    f, _ = g.lint(c, secrets())
    assert "L03" in codes(f, "WARN")


def test_lint_missing_capability_fails():
    c = cfg_default({"a": be("https://a.example", {"x": J}, "KEY_A"),
                     "b": be("https://b.example", {"y": J}, "KEY_B")})
    f, _ = g.lint(c, secrets())
    msgs = " ".join(x.msg for x in f if x.code == "L04" and x.sev == "FAIL")
    assert "image-text" in msgs and "image-json" in msgs


def test_lint_literal_key_fails_and_is_not_printed():
    c = cfg_default({"a": be("https://a.example", {"x": JI}, "KEY_A"),
                     "b": be("https://b.example", {"y": JI}, "KEY_B")})
    c["backends"]["b"]["key"] = KEY_B
    f, _ = g.lint(c, secrets())
    assert "L01" in codes(f, "FAIL")
    assert KEY_B not in json.dumps([x.as_dict() for x in f])


def test_lint_greybox_without_meta_fails():
    c = cfg_greybox({"a": be("https://a.example", {"x": JI}, "KEY_A"),
                     "b": be("https://b.example", {"y": JI}, "KEY_B")})
    f, _ = g.lint(c, secrets())
    assert "L05" in codes(f, "FAIL")


def test_lint_duplicate_positions_and_skipped_entries():
    c = cfg_greybox({"a": be("https://a.example", {"x": gb(JI, text=1, image=1)}, "KEY_A"),
                     "b": be("https://b.example", {"y": gb(JI, text=1, image=2)}, "KEY_B"),
                     "c": be("https://c.example", {"z": gb(JI, text=3)}, "KEY_C")})
    f, _ = g.lint(c, secrets(KEY_C=None))
    assert "L06" in codes(f, "WARN")
    assert any(x.code == "L07" and "c:z" in x.msg for x in f)


def test_lint_greybox_meta_ignored_under_default():
    c = cfg_default({"a": be("https://a.example", {"x": gb(JI, text=1)}, "KEY_A"),
                     "b": be("https://b.example", {"y": JI}, "KEY_B")})
    f, _ = g.lint(c, secrets())
    assert "L08" in codes(f)


def test_lint_clean_config_is_ok():
    c = cfg_greybox({"a": be("https://a.example", {"x": gb(JI, text=1, image=1)}, "KEY_A"),
                     "b": be("https://b.example", {"y": gb(JI, text=2, image=2)}, "KEY_B")})
    f, _ = g.lint(c, secrets())
    assert g._exit_code(f) == 0


# ----------------------------------------------------------------- generator

BASE = cfg_default({
    "openrouter": be("https://openrouter.ai/api", {"deepseek/deepseek-v3.2": gb(J, text=9),
                                                   "openai/gpt-5.4-mini": JI}, "OPENROUTERKEY"),
    "heurist": be("https://llm-gateway.heurist.xyz", {"meta-llama/llama-3.3-70b-instruct": J}, "HEURISTKEY"),
    "google": be("https://generativelanguage.googleapis.com", {"gemini-2.5-flash": JI}, "GEMINIKEY",
                 provider="google"),
})


def test_build_chain_sets_positions_and_strategy():
    spec = {"strategy": "greybox",
            "text": ["heurist:meta-llama/llama-3.3-70b-instruct", "openrouter:deepseek/deepseek-v3.2",
                     "google:gemini-2.5-flash"],
            "image": ["google:gemini-2.5-flash", "openrouter:openai/gpt-5.4-mini"]}
    new = g.build_chain(BASE, spec)
    assert new["lua_script_path"] == "${exeDir}/../config/genvm-llm-greybox.lua"
    m = new["backends"]["openrouter"]["models"]
    assert m["deepseek/deepseek-v3.2"]["meta"]["greybox"] == {"text": 2}
    assert m["openai/gpt-5.4-mini"]["meta"]["greybox"] == {"image": 2}
    assert new["backends"]["google"]["models"]["gemini-2.5-flash"]["meta"]["greybox"] == {"text": 3, "image": 1}
    assert BASE["backends"]["openrouter"]["models"]["deepseek/deepseek-v3.2"]["meta"]["greybox"] == {"text": 9}
    env = {"OPENROUTERKEY": "x", "HEURISTKEY": "y", "GEMINIKEY": "z"}
    order = g.try_order(new, g.Secrets(env=env))
    assert [x.id for x in order["text"]][0] == "heurist:meta-llama/llama-3.3-70b-instruct"


def test_build_chain_adds_backend_with_env_reference_only():
    spec = {"text": ["chutes:deepseek-ai/DeepSeek-V3", "openrouter:deepseek/deepseek-v3.2"],
            "backends": {"chutes": {"host": "https://llm.chutes.ai/", "provider": "openai-compatible",
                                    "key_env": "CHUTES_API_KEY",
                                    "models": {"deepseek-ai/DeepSeek-V3": {"supports_json": True}}}}}
    new = g.build_chain(BASE, spec)
    assert new["backends"]["chutes"]["key"] == "${ENV[CHUTES_API_KEY]}"
    assert new["backends"]["chutes"]["host"] == "https://llm.chutes.ai"


@pytest.mark.parametrize("spec,needle", [
    ({"text": ["x:y"], "backends": {"x": {"host": "https://h", "provider": "openai-compatible",
                                          "key": "sk-literal", "models": {"y": {}}}}}, "never a key"),
    ({"text": ["openrouter:nope"]}, "not under backend"),
    ({"image": ["heurist:meta-llama/llama-3.3-70b-instruct"]}, "supports_image false"),
    ({"text": ["google:gemini-2.5-flash", "google:gemini-2.5-flash"]}, "twice"),
    ({"text": ["nobackend"]}, "backend:model"),
    ({"text": []}, "no text or image"),
    ({"text": ["x:y"], "backends": {"x": {"host": "http://remote.example", "provider": "openai-compatible",
                                          "key_env": "K", "models": {"y": {}}}}}, "https"),
])
def test_build_chain_rejects_bad_specs(spec, needle):
    with pytest.raises(ValueError) as e:
        g.build_chain(BASE, spec)
    assert needle in str(e.value)


def test_chain_cli_refuses_input_and_writes_output(tmp_path):
    import yaml
    src = tmp_path / "genvm-module-llm.yaml"
    src.write_text(yaml.safe_dump(BASE))
    spec = tmp_path / "chain.yaml"
    spec.write_text(yaml.safe_dump({"strategy": "greybox",
                                    "text": ["openrouter:deepseek/deepseek-v3.2", "heurist:meta-llama/llama-3.3-70b-instruct"],
                                    "image": ["google:gemini-2.5-flash", "openrouter:openai/gpt-5.4-mini"]}))
    with pytest.raises(SystemExit):
        g.main(["chain", str(src), "--spec", str(spec), "-o", str(src)], out=io.StringIO())
    out = tmp_path / "new.yaml"
    buf = io.StringIO()
    g.main(["chain", str(src), "--spec", str(spec), "-o", str(out)], out=buf)
    new = yaml.safe_load(out.read_text())
    assert g.strategy_of(new) == "greybox"
    assert "openrouter:deepseek/deepseek-v3.2" in buf.getvalue()
    with pytest.raises(SystemExit):
        g.main(["chain", str(src), "--spec", str(spec), "-o", str(out)], out=io.StringIO())


# ----------------------------------------------------------------- secrets handling

def test_keys_file_refuses_node_env():
    with pytest.raises(SystemExit) as e:
        g.Secrets(keys_file="/opt/genlayer/node.env")
    assert "refusing" in str(e.value)


def test_keys_file_must_be_private_and_parses(tmp_path):
    p = tmp_path / "keys"
    p.write_text("# comment\nexport KEY_A=\"%s\"\nKEY_B=%s\n" % (KEY_A, KEY_B))
    os.chmod(p, 0o644)
    with pytest.raises(SystemExit):
        g.Secrets(keys_file=str(p))
    os.chmod(p, 0o600)
    s = g.Secrets(keys_file=str(p))
    assert s.get("KEY_A") == KEY_A and s.get("KEY_B") == KEY_B and not s.has("KEY_C")


def test_redact_removes_key_and_prefixes():
    t = "bad key %s ... and prefix %s and tail %s and sk-unknownsecret123" % (KEY_A, KEY_A[:12], KEY_A[-8:])
    r = g.redact(t, [KEY_A])
    assert KEY_A not in r and KEY_A[:12] not in r and KEY_A[-8:] not in r and "sk-unknown" not in r


def test_health_refuses_without_keys(tmp_path):
    import yaml
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(BASE))
    with pytest.raises(SystemExit):
        g.main(["health", str(p), "--no-env"], out=io.StringIO())


# ----------------------------------------------------------------- health with mocked providers

def test_health_all_ok(providers):
    pa, pb = providers(), providers()
    rep = g.health(two_host_cfg(pa, pb), secrets(), timeout=2)
    assert all(r["first_healthy"] == 1 for r in rep["routes"].values())
    assert g._exit_code(rep["findings"]) == 0
    probe = rep["probes"][0]
    assert probe["ratelimit"]["x-ratelimit-remaining-requests"] == "499"
    sent = pa.requests[0]
    assert sent["path"] == "/v1/chat/completions"
    assert sent["headers"]["authorization"] == "Bearer " + KEY_A
    assert sent["body"]["messages"][0]["content"] == g.PROBE_PROMPT
    assert sent["body"]["max_tokens"] == g.PROBE_MAX_TOKENS


@pytest.mark.parametrize("model,kind", [("rl-a", "rate_limited"), ("err5-a", "server_error"),
                                        ("over-a", "overloaded"), ("badjson-a", "bad_json")])
def test_failing_primary_falls_through_with_warning(providers, model, kind):
    pa, pb = providers(), providers()
    rep = g.health(two_host_cfg(pa, pb, a_model=model), secrets(), timeout=2)
    r = rep["probes"][0]
    assert r["kind"] == kind
    assert rep["routes"]["text"]["first_healthy"] == 2
    assert "H02" in codes(rep["findings"], "WARN")
    assert g._exit_code(rep["findings"]) == 1
    if kind == "rate_limited":
        assert r["ratelimit"]["x-ratelimit-remaining-requests"] == "0"
        assert r["ratelimit"]["retry-after"] == "20"


def test_timeout_primary(providers):
    pa, pb = providers(slow_seconds=2.0), providers()
    t0 = time.monotonic()
    rep = g.health(two_host_cfg(pa, pb, a_model="slow-a"), secrets(), timeout=0.5)
    assert time.monotonic() - t0 < 5
    assert rep["probes"][0]["kind"] == "timeout"
    assert rep["routes"]["text"]["first_healthy"] == 2
    assert rep["routes"]["text"]["probe_seconds_ahead"] >= 0.4


def test_missing_answer_field_is_flagged_as_no_fallback(providers):
    pa, pb = providers(), providers()
    rep = g.health(two_host_cfg(pa, pb, a_model="missing-a"), secrets(), timeout=2)
    assert rep["probes"][0]["kind"] == "missing_content"
    assert rep["routes"]["text"]["aborts_before_fallback"] is True
    assert "H05" in codes(rep["findings"], "FAIL")


def test_out_of_credit_402(providers):
    pa, pb = providers(), providers()
    rep = g.health(two_host_cfg(pa, pb, a_model="nocredit-a"), secrets(), timeout=2)
    assert rep["probes"][0]["kind"] == "no_credit"
    assert "H04" in codes(rep["findings"], "FAIL")
    assert rep["routes"]["json"]["first_healthy"] == 2


def test_credit_exhausted_skips_backend_even_if_probe_answers(providers):
    pa, pb = providers(), providers()
    pa.credit = {"limit": 10, "limit_remaining": 0, "usage": 10, "usage_daily": 1.5, "is_free_tier": False}
    rep = g.health(two_host_cfg(pa, pb), secrets(), timeout=2, credit_api={"alpha": "openrouter"})
    assert rep["credits"]["alpha"]["remaining"] == 0
    assert "B01" in codes(rep["findings"], "FAIL")
    assert rep["routes"]["text"]["first_healthy"] == 2


def test_credit_low_and_days_left(providers):
    pa, pb = providers(), providers()
    pa.credit = {"limit": 10, "limit_remaining": 1.0, "usage": 9, "usage_daily": 2.0, "is_free_tier": False}
    rep = g.health(two_host_cfg(pa, pb), secrets(), timeout=2, credit_api={"alpha": "openrouter"}, min_credit=2,
                   max_daily=1.0)
    c = codes(rep["findings"], "WARN")
    assert {"B02", "B03", "B05"} <= c
    assert rep["credits"]["alpha"]["days_left"] == 0.5


def test_no_limit_key_reports_balance_not_visible(providers):
    pa, pb = providers(), providers()
    pa.credit = {"limit": None, "limit_remaining": None, "usage": 3, "usage_daily": 0.2, "is_free_tier": False}
    rep = g.health(two_host_cfg(pa, pb), secrets(MGMT="sk-or-mgmt-0000000000000000"), timeout=2,
                   credit_api={"alpha": "openrouter"}, mgmt_key_env="MGMT")
    assert "B04" in codes(rep["findings"], "INFO")
    assert rep["credits"]["alpha"]["credits_error"] == "HTTP 403"


def test_burn_rate_from_state_file(providers, tmp_path):
    pa, pb = providers(), providers()
    st = tmp_path / "state.json"
    pa.credit = {"limit": 20, "limit_remaining": 10, "usage": 10, "usage_daily": 0.0}
    g.health(two_host_cfg(pa, pb), secrets(), timeout=2, credit_api={"alpha": "openrouter"},
             state_path=str(st), now=1_000_000)
    pa.credit = {"limit": 20, "limit_remaining": 8, "usage": 12, "usage_daily": 0.0}
    rep = g.health(two_host_cfg(pa, pb), secrets(), timeout=2, credit_api={"alpha": "openrouter"},
                   state_path=str(st), now=1_000_000 + 86400)
    assert rep["credits"]["alpha"]["burn_per_day"] == 2.0
    assert rep["credits"]["alpha"]["days_left"] == 4.0
    assert oct(os.stat(st).st_mode & 0o777) == "0o600"
    for k in ALL_KEYS.values():
        assert k not in st.read_text()


def test_all_down(providers):
    pa, pb = providers(), providers()
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    dead = "http://127.0.0.1:%d" % s.getsockname()[1]
    s.close()
    c = cfg_greybox({
        "alpha": be(pa.url, {"err5-a": gb(JI, text=1, image=1)}, "KEY_A"),
        "beta": be(pb.url, {"rl-b": gb(JI, text=2, image=2)}, "KEY_B"),
        "gamma": be(dead, {"ok-c": gb(JI, text=3, image=3)}, "KEY_C"),
    })
    rep = g.health(c, secrets(), timeout=1)
    assert rep["probes"][2]["kind"] == "network"
    assert all(r["first_healthy"] is None for r in rep["routes"].values())
    assert g._exit_code(rep["findings"]) == 2
    text = g.prom_text(rep)
    assert 'glv_llm_route_healthy{request_type="text"} 0' in text
    assert "glv_llm_healthy_hosts 0" in text


def test_single_healthy_host_warns(providers):
    pa, pb = providers(), providers()
    rep = g.health(two_host_cfg(pa, pb, b_model="err5-b"), secrets(), timeout=2)
    assert "H07" in codes(rep["findings"], "WARN")


def test_max_probes_caps_paid_calls(providers):
    pa, pb = providers(), providers()
    c = two_host_cfg(pa, pb)
    rep = g.health(c, secrets(), timeout=2, max_probes=1)
    assert len(rep["probes"]) == 1
    assert len([r for r in pa.requests + pb.requests if r["method"] == "POST"]) == 1
    assert "H06" in codes(rep["findings"])


def test_other_provider_shapes(providers):
    pa, pb, pc = providers(), providers(), providers()
    c = cfg_default({
        "anth": be(pa.url, {"ok-claude": JI}, "KEY_A", provider="anthropic"),
        "goog": be(pb.url, {"ok-gemini": JI}, "KEY_B", provider="google"),
        "olla": be(pc.url, {"ok-llama": J}, "KEY_C", provider="ollama"),
    })
    rep = g.health(c, secrets(), timeout=2)
    assert {r["kind"] for r in rep["probes"]} == {"ok"}
    a = pa.requests[0]
    assert a["path"] == "/v1/messages" and a["headers"]["x-api-key"] == KEY_A
    assert a["headers"]["anthropic-version"] == "2023-06-01"
    gq = pb.requests[0]
    assert gq["path"] == "/v1beta/models/ok-gemini:generateContent"
    assert KEY_B not in gq["path"] and gq["headers"]["x-goog-api-key"] == KEY_B
    assert pc.requests[0]["path"] == "/api/generate"
    anth = [r for r in rep["probes"] if r["backend"] == "anth"][0]
    assert anth["ratelimit"]["anthropic-ratelimit-requests-remaining"] == "49"


def test_use_max_completion_tokens_respected(providers):
    pa, pb = providers(), providers()
    c = two_host_cfg(pa, pb)
    c["backends"]["alpha"]["models"]["ok-a"]["use_max_completion_tokens"] = True
    g.health(c, secrets(), timeout=2)
    body = pa.requests[0]["body"]
    assert "max_completion_tokens" in body and "max_tokens" not in body


# ----------------------------------------------------------------- CLI end to end, secrets never leak

def test_cli_health_never_leaks_keys(providers, tmp_path, monkeypatch):
    import yaml
    pa, pb = providers(), providers()
    pa.credit = {"limit": 5, "limit_remaining": 4, "usage": 1, "usage_daily": 0.1}
    c = two_host_cfg(pa, pb, b_model="auth-b")  # provider echoes the key in its error
    cp = tmp_path / "c.yaml"
    cp.write_text(yaml.safe_dump(c))
    for k, v in ALL_KEYS.items():
        monkeypatch.setenv(k, v)
    prom, state = tmp_path / "llm.prom", tmp_path / "state.json"
    outs = []
    for extra in ([], ["--json"]):
        buf = io.StringIO()
        rc = g.main(["health", str(cp), "--timeout", "2", "--credit-api", "alpha=openrouter",
                     "--prom", str(prom), "--state", str(state)] + extra, out=buf)
        outs.append(buf.getvalue())
        assert rc == 2  # auth failure is a FAIL
    outs += [prom.read_text(), state.read_text()]
    blob = "\n".join(outs)
    for k in ALL_KEYS.values():
        assert k not in blob
        assert k[:12] not in blob
    assert "[REDACTED]" in outs[0]
    assert "H03" in outs[0]


def test_cli_lint_and_order(tmp_path, monkeypatch):
    import yaml
    cp = tmp_path / "c.yaml"
    cp.write_text(yaml.safe_dump(BASE))
    monkeypatch.setenv("OPENROUTERKEY", "x" * 20)
    monkeypatch.delenv("HEURISTKEY", raising=False)
    monkeypatch.delenv("GEMINIKEY", raising=False)
    buf = io.StringIO()
    rc = g.main(["lint", str(cp)], out=buf)
    assert rc == 2 and "only one usable backend" in buf.getvalue()
    buf = io.StringIO()
    g.main(["order", str(cp), "--json"], out=buf)
    doc = json.loads(buf.getvalue())
    assert doc["order"]["text"] == ["openrouter:deepseek/deepseek-v3.2", "openrouter:openai/gpt-5.4-mini"]
    buf = io.StringIO()
    g.main(["lint", str(cp), "--no-env"], out=buf)
    assert "not checked" in buf.getvalue()


def test_prom_output_is_valid_for_promtool(providers, tmp_path):
    pa, pb = providers(), providers()
    pa.credit = {"limit": 5, "limit_remaining": 4, "usage": 1, "usage_daily": 0.5}
    rep = g.health(two_host_cfg(pa, pb, b_model="rl-b"), secrets(), timeout=2, credit_api={"alpha": "openrouter"})
    text = g.prom_text(rep)
    for name in ("glv_llm_probe_up", "glv_llm_probe_latency_seconds", "glv_llm_credit_remaining",
                 "glv_llm_credit_seconds_left", "glv_llm_route_first_healthy_position", "glv_llm_last_run_timestamp_seconds"):
        assert "# TYPE %s gauge" % name in text
    promtool = shutil.which("promtool") or os.path.join(
        os.path.dirname(__file__), "..", "..", "monitoring-pack", ".tools", "promtool")
    if not os.path.exists(promtool):
        pytest.skip("promtool not available")
    r = subprocess.run([promtool, "check", "metrics"], input=text, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_stats_sqlite_read_only(tmp_path):
    db = tmp_path / "stats.sqlite"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE provider_stats (provider_model TEXT PRIMARY KEY, error_count INTEGER, input_tokens "
                "INTEGER, output_tokens INTEGER, total_tokens INTEGER, cache_read_tokens INTEGER, "
                "cache_write_tokens INTEGER, image_units INTEGER)")
    con.execute("INSERT INTO provider_stats VALUES ('openrouter/deepseek', 3, 100, 20, 120, 0, 0, 0)")
    con.commit()
    con.close()
    before = os.stat(db).st_mtime_ns
    rows = g.read_stats(str(db))
    assert rows == [{"provider_model": "openrouter/deepseek", "errors": 3, "input_tokens": 100,
                     "output_tokens": 20, "total_tokens": 120}]
    assert os.stat(db).st_mtime_ns == before


def test_alert_rules_with_promtool():
    here = os.path.dirname(os.path.abspath(__file__))
    promtool = shutil.which("promtool") or os.path.join(here, "..", "..", "monitoring-pack", ".tools", "promtool")
    if not os.path.exists(promtool):
        pytest.skip("promtool not available")
    pdir = os.path.join(here, "..", "prometheus")
    r = subprocess.run([promtool, "test", "rules", "llm-chain.test.yml"], cwd=pdir, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_example_spec_builds_against_a_release_like_config():
    import yaml
    here = os.path.dirname(os.path.abspath(__file__))
    spec = yaml.safe_load(open(os.path.join(here, "..", "examples", "chain.example.yaml")))
    base = cfg_default({
        "openrouter": be("https://openrouter.ai/api", {"deepseek/deepseek-v3.2": J, "qwen/qwen3-235b-a22b-2507": J,
                                                       "anthropic/claude-haiku-4.5": JI,
                                                       "google/gemini-3-flash-preview": JI}, "OPENROUTERKEY"),
        "heurist": be("https://llm-gateway.heurist.xyz", {"meta-llama/llama-3.3-70b-instruct": J}, "HEURISTKEY"),
        "google": be("https://generativelanguage.googleapis.com", {"gemini-2.5-flash": JI}, "GEMINIKEY",
                     provider="google"),
    })
    new = g.build_chain(base, spec)
    f, order = g.lint(new, g.Secrets(env={"OPENROUTERKEY": "a", "HEURISTKEY": "b", "GEMINIKEY": "c"}))
    assert g._exit_code(f) == 0, [x.msg for x in f]
    assert len({m.host for m in order["text"]}) >= 2 and len({m.host for m in order["image-json"]}) >= 2
