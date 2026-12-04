"""Offline tests for glv-llmcost. Real studionet receipts in fixtures/receipts (copied
verbatim from research/prediction-market-resolution/data/tx); everything else is built here."""
import builtins
import datetime as dt
import glob
import hashlib
import http.server
import io
import json
import os
import re
import sqlite3
import sys
import threading

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
sys.path.insert(0, TOOL)
import glv_llmcost as L  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "receipts")
UTC = dt.timezone.utc


def run(*argv):
    out = io.StringIO()
    code = L.main(list(argv), out)
    return code, out.getvalue()


@pytest.fixture
def prices():
    return L.Prices()


# ---------------------------------------------------------------- price table and sources

def test_source_excerpts_hash_and_contain_every_price(prices):
    assert all(ok for _, ok, _ in prices.check_sources())
    base = os.path.dirname(prices.path)
    for k, m in prices.doc["models"].items():
        text = open(os.path.join(base, m["source"])).read()
        assert "fetched_utc: 2026-12-04" in text
        for p in (m["in"], m["out"]):
            forms = {"$%g" % p, "$%.2f" % p, "$%.3f" % p, "$%.4f" % p}
            assert any(f in text for f in forms), (k, p)


def test_prices_command_flags_tampered_excerpt(tmp_path):
    src = os.path.join(TOOL, "data")
    dst = tmp_path / "data"
    (dst / "sources").mkdir(parents=True)
    for f in glob.glob(os.path.join(src, "sources", "*")):
        (dst / "sources" / os.path.basename(f)).write_bytes(open(f, "rb").read())
    (dst / "prices.json").write_text(open(os.path.join(src, "prices.json")).read())
    code, out = run("--prices", str(dst / "prices.json"), "prices")
    assert code == 0 and "all 14 hashes match" in out
    (dst / "sources" / "xai.txt").write_text("tampered")
    code, out = run("--prices", str(dst / "prices.json"), "prices")
    assert code == 1 and "MISMATCH" in out


def test_label_matching_is_exact(prices):
    assert prices.model_of("policy:prd-deepseek-v4.1-flash-1017") == "deepseek-v4.1-flash"
    assert prices.model_of("openai/gpt-6.1-sol") == "gpt-6.1-sol"
    assert prices.model_of("policy:prd-mistral-large-2512") == "mistral-large-2512"
    assert prices.model_of("mistral-large-2411") is None          # never guessed from a near name
    assert prices.model_of("deepseek/deepseek-v3.2") is None


def test_deepseek_peak_and_offpeak(prices):
    peak = dt.datetime(2026, 12, 4, 2, 30, tzinfo=UTC)      # Friday 02:30 UTC
    off = dt.datetime(2026, 12, 4, 19, 0, tzinfo=UTC)        # Friday 19:00 UTC
    weekend = dt.datetime(2026, 12, 5, 2, 30, tzinfo=UTC)    # Saturday
    assert prices.rate("deepseek-v4.1-flash", peak) == (0.30, 1.20)
    assert prices.rate("deepseek-v4.1-flash", off) == (0.15, 0.60)
    assert prices.rate("deepseek-v4.1-flash", weekend) == (0.15, 0.60)
    assert prices.rate("deepseek-v4.1-flash", None) == (0.30, 1.20)   # unknown time: the higher rate


def test_operator_prices_are_marked(tmp_path, prices):
    extra = tmp_path / "mine.json"
    extra.write_text(json.dumps({"deepseek-v3.2": {"in": 0.25, "out": 0.4}}))
    p = L.Prices(extra=str(extra))
    assert p.model_of("openrouter/deepseek/deepseek-v3.2") == "deepseek-v3.2"
    assert p.models["deepseek-v3.2"]["kind"] == "operator"
    assert p.cost("deepseek/deepseek-v3.2", 1_000_000, 0) == pytest.approx(0.25)


# ---------------------------------------------------------------- receipts

def _raw_bills(path):
    t = json.load(open(path))
    out = []
    for cr in t["consensus_history"]["consensus_results"]:
        ls = cr.get("leader_result") or []
        ls = [ls] if isinstance(ls, dict) else ls
        for r in list(ls) + list(cr.get("validator_results") or []):
            for k, v in (((r.get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}).items():
                out.append((k.split("/", 1)[1], v["input"], v["output"]))
    return t, out


def test_seats_carry_exact_receipt_token_counts():
    for f in glob.glob(os.path.join(FIX, "*.json")):
        t, raw = _raw_bills(f)
        seats = L.seats_from_tx(t)
        got = sorted(b for s in seats for b in s["bills"])
        assert got == sorted(raw)
        assert all(s["contract"] == t["to_address"].lower() for s in seats)


def test_report_cost_equals_hand_computation(prices):
    seats, txs, files = L.load_seats([FIX])
    assert files == 5 and len(txs) == 5
    rep = L.build_report(seats, txs, prices)
    hand = 0.0
    for f in glob.glob(os.path.join(FIX, "*.json")):
        t, raw = _raw_bills(f)
        when = L.parse_time(t["created_at"])
        for lab, i, o in raw:
            pin, pout = prices.rate(prices.model_of(lab), when)
            hand += (i * pin + o * pout) / 1e6
    assert rep["total_cost"] == pytest.approx(hand)
    assert sum(e["share"] for e in rep["by_contract"].values()) == pytest.approx(1.0)
    assert sum(e["votes"] for e in rep["by_model"].values()) == rep["priced_votes"]
    assert rep["fallback"]["seats"] == 0


def _synthetic_tx(bills, primary="policy:prd-gpt-6.1-sol", secondary=None, appealed=False, h="0xsyn"):
    nc = {"address": "0xAbC0000000000000000000000000000000000001", "primary_model": {"model": primary}}
    if secondary:
        nc["secondary_model"] = {"model": secondary}
    toks = {"node-0xabc/%s" % lab: {"input": i, "output": o, "total": i + o} for lab, i, o in bills}
    rec = {"mode": "leader", "node_config": nc, "execution_stats": {"llm": {"tokens": toks}}}
    return {"hash": h, "to_address": "0xC0FFEE0000000000000000000000000000000000", "created_at": "2026-12-04T19:00:00+00:00",
            "appealed": appealed, "consensus_history": {"consensus_results": [{"leader_result": [rec], "validator_results": []}]}}


def test_fallback_and_unpriced_are_reported_not_guessed(tmp_path, prices):
    tx1 = _synthetic_tx([("policy:prd-gpt-6.1-sol", 1000, 100), ("policy:prd-claude-sonnet-5.5", 1000, 100)], h="0x1")
    tx2 = _synthetic_tx([("acme/mystery-model-9", 5000, 500)], primary="acme/mystery-model-9", h="0x2")
    p = tmp_path / "r.jsonl"
    p.write_text(json.dumps(tx1) + "\n" + json.dumps(tx2) + "\n")
    seats, txs, _ = L.load_seats([str(p)])
    rep = L.build_report(seats, txs, prices)
    assert rep["fallback"]["seats"] == 1
    assert rep["fallback"]["cost_share"] == pytest.approx(0.5)   # claude bill = gpt bill at equal prices
    assert rep["unpriced_labels"] == ["acme/mystery-model-9"]
    assert rep["priced_votes"] == 1


def test_rpc_envelope_and_kit_seat_records(tmp_path, prices):
    t = json.load(open(glob.glob(os.path.join(FIX, "*.json"))[0]))
    env = tmp_path / "env.json"
    env.write_text(json.dumps({"jsonrpc": "2.0", "id": 1, "result": t}))
    seats, txs, _ = L.load_seats([str(env)])
    assert len(txs) == 1 and any(s["bills"] for s in seats)
    kit = tmp_path / "seats.jsonl"
    kit.write_text(json.dumps({"tx": "0x9", "source": "study-a", "round": 0, "mode": "validator", "vid": "V02",
                               "label": "openai/gpt-6.1-sol", "tokens_in": 2556, "tokens_out": 237,
                               "billed_label": "openai/gpt-6.1-sol", "created_at": "2026-12-04T02:48:16+00:00"}) + "\n")
    seats, txs, _ = L.load_seats([str(kit)])
    rep = L.build_report(seats, txs, prices)
    assert rep["total_cost"] == pytest.approx((2556 * 2 + 237 * 10) / 1e6)
    assert list(rep["by_contract"]) == ["group:study-a"]


def test_validator_view_and_pseudonyms(prices):
    seats, txs, _ = L.load_seats([FIX])
    names = L.pseudonyms(seats)
    addr, vid = sorted(names.items())[0]
    rep = L.build_report(seats, txs, prices, validator=vid, pseudo=True)
    assert rep["view"] == "validator " + vid
    assert rep["votes"] == sum(1 for s in seats if s["validator"] == addr and s["bills"])
    code, out = run("report", "--receipts", FIX, "--pseudonymize", "--validator", vid)
    assert "View:   validator %s" % vid in out
    assert addr[2:10] not in out.lower()


def test_public_mode_has_no_absolute_costs(prices):
    code, out = run("report", "--receipts", FIX, "--public", "--json")
    rep = json.loads(out)
    assert rep["public"] is True and "total_cost" not in rep
    assert "cost" not in rep["per_vote"] and "per_day" not in rep["projection"]
    for grp in ("by_contract", "by_model"):
        for e in rep[grp].values():
            assert "cost" not in e and "per_vote" not in e
    code, text = run("report", "--receipts", FIX, "--public")
    assert "price units" not in text and "per day" not in text


def test_readme_publishes_no_dollar_amounts():
    readme = open(os.path.join(TOOL, "README.md")).read()
    assert not re.search(r"\$\s?\d", readme)
    assert "USD" not in readme.replace("US dollars", "")


# ---------------------------------------------------------------- what-if

def test_what_if_formula():
    p = {"rounds_per_tx": 1.0, "committee": 5, "appeal_rate": 0.0, "leader_cost": 2.0, "validator_cost": 1.0}
    assert L.what_if(p) == pytest.approx(1.0)
    base = 1 * (2 + 5 * 1)                                    # 7
    ap = 0.10 * 7 * 1 + 0.10 * 0.5 * (2 + 11 * 1)             # appeal round + half re-vote
    assert L.what_if(p, appeal=0.10) == pytest.approx((base + ap) / base)
    assert L.what_if(p, committee=7) == pytest.approx((2 + 7) / 7)
    assert L.what_if(p, appeal=0.10, revote_seats=45) == pytest.approx((base + 0.7 + 0.05 * (2 + 45)) / base)


def test_what_if_command_on_real_receipts():
    code, out = run("what-if", "--receipts", FIX, "--json")
    res = json.loads(out)
    assert code == 0
    first = res["rows"][0]
    assert first["relative_spend"] == pytest.approx(1.0)
    assert all(r["relative_spend"] >= 1.0 for r in res["rows"])


# ---------------------------------------------------------------- stats.sqlite and the LLM config

CONFIG = """lua_script_path: ${exeDir}/../config/genvm-llm-default.lua
backends:
  openrouter:
    host: https://openrouter.ai/api
    provider: openai-compatible
    key: ${ENV[OPENROUTERKEY]}
    models:
      google/gemini-3.5-flash-lite: {supports_json: true, supports_image: true}
    meta: {priority: 10}
  anthropic:
    host: https://api.anthropic.com
    provider: anthropic
    key: ${ENV[ANTHROPICKEY]}
    models:
      claude-sonnet-5.5: {supports_json: true, supports_image: true}
"""


def make_stats(path, rows):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS provider_stats (provider_model TEXT PRIMARY KEY, error_count INTEGER NOT NULL DEFAULT 0,"
                " input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0, total_tokens INTEGER NOT NULL DEFAULT 0,"
                " cache_read_tokens INTEGER NOT NULL DEFAULT 0, cache_write_tokens INTEGER NOT NULL DEFAULT 0, image_units INTEGER NOT NULL DEFAULT 0)")
    con.execute("DELETE FROM provider_stats")
    for k, i, o in rows:
        con.execute("INSERT INTO provider_stats (provider_model, input_tokens, output_tokens, total_tokens) VALUES (?,?,?,?)", (k, i, o, i + o))
    con.commit()
    con.close()


@pytest.fixture
def node(tmp_path):
    cfg = tmp_path / "genvm-module-llm.yaml"
    cfg.write_text(CONFIG)
    db = tmp_path / "stats.sqlite"
    make_stats(str(db), [("openrouter/google/gemini-3.5-flash-lite", 1_000_000, 100_000),
                         ("anthropic/claude-sonnet-5.5", 0, 0)])
    return tmp_path, str(cfg), str(db)


def test_primary_models_without_reading_keys(node, monkeypatch):
    _, cfg, _ = node
    monkeypatch.setenv("OPENROUTERKEY", "sk-or-SHOULD-NEVER-BE-READ")
    real_get = os.environ.get

    def spy(k, *a):
        assert not k.endswith("KEY"), "a key variable was read"
        return real_get(k, *a)
    monkeypatch.setattr(os.environ, "get", spy)
    firsts = L.primary_models(cfg)
    assert set(firsts.values()) == {"openrouter/google/gemini-3.5-flash-lite"}


def test_stats_read_only_and_priced(node):
    _, cfg, db = node
    before = hashlib.sha256(open(db, "rb").read()).hexdigest()
    code, out = run("report", "--stats", db, "--llm-config", cfg)
    assert code == 0 and "primary" in out and "fallback share of spend: 0.0%" in out
    assert hashlib.sha256(open(db, "rb").read()).hexdigest() == before
    rows = L.read_stats(db)
    ps = L.price_stats(rows, L.Prices())
    assert ps["cost"] == pytest.approx(1.0 * 0.30 + 0.1 * 2.50)


def test_diff_stats_handles_reset():
    a = {"k": {"in": 100, "out": 10, "cache_read": 0, "cache_write": 0, "errors": 0}}
    b = {"k": {"in": 30, "out": 1, "cache_read": 0, "cache_write": 0, "errors": 0}}
    assert L.diff_stats(b, a)["k"]["in"] == 30          # counter went down: file was recreated
    assert L.diff_stats(a, b)["k"]["in"] == 70


# ---------------------------------------------------------------- watch / alerts

class Hook(http.server.BaseHTTPRequestHandler):
    got = []

    def do_POST(self):
        n = int(self.headers.get("content-length", 0))
        Hook.got.append((self.path, json.loads(self.rfile.read(n))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


@pytest.fixture
def hook():
    Hook.got = []
    srv = http.server.HTTPServer(("127.0.0.1", 0), Hook)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield "http://127.0.0.1:%d" % srv.server_port
    srv.shutdown()


def test_watch_rate_credit_fallback_and_realert(node, hook):
    tmp, cfg, db = node
    state = str(tmp / "state.json")
    common = ["watch", "--stats", db, "--llm-config", cfg, "--state", state, "--webhook", hook + "/alert",
              "--max-daily", "1.0", "--min-days", "3", "--max-fallback-share", "0.25"]
    code, out = run(*common, "--balance", "5.0", "--now", "2026-12-04T00:00:00Z")
    assert code == 0 and "Not enough history" in out and Hook.got == []
    # 12 hours later: primary spent 0.55 more, fallback (claude) spent 1.2: rate (1.75/12h) = 3.5/day
    make_stats(db, [("openrouter/google/gemini-3.5-flash-lite", 2_000_000, 200_000),
                    ("anthropic/claude-sonnet-5.5", 100_000, 100_000)])
    code, out = run(*common, "--balance", "5.0", "--now", "2026-12-04T12:00:00Z")
    assert code == 1
    assert "3.50x your daily limit" in out
    assert "lasts about 0.9 days" in out             # (5 - 1.75) / 3.5
    assert "69% of recent LLM spend went to fallback" in out
    assert len(Hook.got) == 1 and Hook.got[0][0] == "/alert"
    assert {a["key"] for a in Hook.got[0][1]["alerts"]} == {"rate", "runway", "fallback"}
    # one hour later: same problems, no second message inside the re-alert window
    code, out = run(*common, "--balance", "5.0", "--now", "2026-12-04T13:00:00Z")
    assert len(Hook.got) == 1
    st = json.load(open(state))
    assert "sk-" not in json.dumps(st)


def test_watch_credit_used_up_is_fail(node):
    tmp, cfg, db = node
    state = str(tmp / "s.json")
    run("watch", "--stats", db, "--state", state, "--balance", "0.1", "--now", "2026-12-04T00:00:00Z", "--dry-run")
    run("watch", "--stats", db, "--state", state, "--balance", "0.1", "--now", "2026-12-04T00:00:00Z")
    make_stats(db, [("openrouter/google/gemini-3.5-flash-lite", 2_000_000, 200_000)])
    code, out = run("watch", "--stats", db, "--state", state, "--balance", "0.1", "--now", "2026-12-04T02:00:00Z", "--dry-run")
    assert code == 2 and "used up" in out and "DRY RUN" in out


def test_watch_public_messages_have_no_amounts(node):
    tmp, cfg, db = node
    code, out = run("watch", "--receipts", FIX, "--window-hours", "1", "--now", "2026-12-04T19:40:00Z",
                    "--max-daily", "0.0001", "--dry-run", "--public")
    assert "x your daily limit." in out and "per day against" not in out


def test_telegram_token_file_must_be_private_and_never_printed(node, hook, tmp_path):
    tok = tmp_path / "tg.secret"
    tok.write_text("123456:SECRETSECRETSECRETSECRETSECRETSECRET")
    os.chmod(tok, 0o644)
    _, cfg, db = node
    args = ["watch", "--receipts", FIX, "--window-hours", "1", "--now", "2026-12-04T19:40:00Z", "--max-daily", "0.0001",
            "--telegram-token-file", str(tok), "--telegram-chat", "42", "--telegram-api-base", hook]
    code, out = run(*args)
    assert code == 3 and "chmod 600" in out
    os.chmod(tok, 0o600)
    code, out = run(*args)
    assert Hook.got and Hook.got[-1][0].startswith("/bot123456:")
    assert "SECRET" not in out
    code, out = run(*args[:-1] + ["http://127.0.0.1:9"])        # closed port: failure text must not carry the token
    assert "SECRET" not in out


def test_alert_urls_must_be_https():
    with pytest.raises(L.Refused):
        L.post_json("http://example.com/hook", {})


# ---------------------------------------------------------------- secrets

@pytest.mark.parametrize("bad", ["/opt/genlayer/node.env", "/opt/genlayer/current/data/node/keystore/UTC--x",
                                 "/root/.ssh/id_ed25519", "/etc/glv/telegram.token"])
def test_refuses_secret_paths(bad):
    code, out = run("report", "--receipts", bad)
    assert code == 3 and "never reads keys" in out


def test_never_opens_node_env_during_a_full_run(node, monkeypatch):
    tmp, cfg, db = node
    real_open = builtins.open

    def guarded(p, *a, **k):
        assert "node.env" not in str(p) and "keystore" not in str(p)
        return real_open(p, *a, **k)
    monkeypatch.setattr(builtins, "open", guarded)
    assert run("report", "--receipts", FIX, "--stats", db, "--llm-config", cfg)[0] == 0
    assert run("what-if", "--receipts", FIX)[0] == 0
    assert run("watch", "--stats", db, "--state", str(tmp / "st.json"), "--dry-run")[0] == 0
