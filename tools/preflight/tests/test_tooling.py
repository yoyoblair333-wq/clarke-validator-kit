"""Pacing and back-off, spec loading, the run plan, the harness builder, report rendering and
the command line. Nothing here touches the network."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from preflight_core import analyze, harness, live, receipts, report, runner

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures"
CLI = [sys.executable, str(ROOT / "preflight.py")]


class FakeClock:
    def __init__(self):
        self.t = 0.0
        self.slept = []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


class TestPacer:
    def test_spaces_requests_to_the_rate(self):
        fc = FakeClock()
        p = live.Pacer(rpm=60, sleep=fc.sleep, clock=fc.clock)
        for _ in range(4):
            p.call(lambda: None)
        assert fc.t == pytest.approx(3.0) and p.requests == 4

    def test_weight_counts_several_requests(self):
        fc = FakeClock()
        p = live.Pacer(rpm=120, sleep=fc.sleep, clock=fc.clock)
        p.call(lambda: None, weight=3)
        p.call(lambda: None)
        assert fc.t == pytest.approx(1.5) and p.requests == 4

    def test_backs_off_on_rate_limit_then_succeeds(self):
        fc = FakeClock()
        p = live.Pacer(rpm=6000, sleep=fc.sleep, clock=fc.clock)
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] < 4:
                raise RuntimeError("RPC error -32029: rate limit exceeded")
            return "ok"
        assert p.call(flaky) == "ok"
        assert p.backoffs == 3
        assert [s for s in fc.slept if s >= 5] == [5.0, 10.0, 20.0]

    def test_backoff_is_capped_and_gives_up(self):
        fc = FakeClock()
        p = live.Pacer(rpm=6000, sleep=fc.sleep, clock=fc.clock, max_tries=7)
        with pytest.raises(RuntimeError):
            p.call(lambda: (_ for _ in ()).throw(RuntimeError("429 Too Many Requests")))
        assert max(fc.slept) == 60.0 and p.backoffs == 6

    def test_other_errors_are_not_retried(self):
        p = live.Pacer(rpm=6000, sleep=lambda s: None)
        with pytest.raises(ValueError):
            p.call(lambda: (_ for _ in ()).throw(ValueError("execution reverted")))
        assert p.backoffs == 0


def test_keys_are_created_private_and_reused(tmp_path):
    pytest.importorskip("eth_account")
    path = str(tmp_path / "keys.json")
    k1 = live.key_for("preflight-test", path)
    assert live.key_for("preflight-test", path) == k1
    assert oct(os.stat(path).st_mode & 0o777) == "0o600"
    assert list(json.load(open(path))) == ["preflight-test"]


def test_decided_and_finalized():
    assert live.decided({"lifecycle": {"state": "accepted", "outcome": "accepted"}})
    assert not live.decided({"lifecycle": {"state": "proposing"}})
    assert live.finalized({"lifecycle": {"state": "finalized"}})


def write_spec(tmp_path, **kw):
    (tmp_path / "c.py").write_text("x = 1\n")
    spec = {"contract": "c.py", "method": "m", "cases": [{"args": ["a"]}, {"args": ["b"]}]}
    spec.update(kw)
    p = tmp_path / "s.json"
    p.write_text(json.dumps(spec))
    return str(p)


class TestSpec:
    def test_defaults_and_relative_paths(self, tmp_path):
        s = runner.load_spec(write_spec(tmp_path))
        assert s["runs"] == 3 and s["name"] == "c"
        assert s["contract"] == str(tmp_path / "c.py")
        assert [c["id"] for c in s["cases"]] == ["case-1", "case-2"]

    def test_cli_override(self, tmp_path):
        assert runner.load_spec(write_spec(tmp_path), {"runs": 5})["runs"] == 5

    @pytest.mark.parametrize("kw,msg", [
        ({"function": "f.py:g"}, "exactly one of"),
        ({"cases": []}, "non-empty"),
        ({"runs": 0}, "between 1 and 50"),
        ({"method": None}, "no method"),
        ({"surprise": 1}, "unknown spec keys"),
        ({"cases": [{"id": "a"}, {"id": "a"}]}, "duplicate"),
        ({"cases": [{"args": [], "repeat": 2}]}, "unknown keys"),
        ({"cases": [{"args": [], "runs": 99}]}, "between 1 and 50"),
    ])
    def test_rejects_bad_specs(self, tmp_path, kw, msg):
        with pytest.raises(runner.SpecError, match=msg):
            runner.load_spec(write_spec(tmp_path, **kw))

    def test_plan_interleaves_and_honours_per_case_runs(self, tmp_path):
        s = runner.load_spec(write_spec(tmp_path, runs=2, cases=[
            {"id": "a", "args": []}, {"id": "b", "args": [], "runs": 3}]))
        assert [(j["case"], j["i"]) for j in runner.plan(s)] == [
            ("a", 0), ("b", 0), ("a", 1), ("b", 1), ("b", 2)]
        assert len(runner.plan(s, 2)) == 2

    def test_function_spec_sends_json_args_to_probe(self, tmp_path):
        (tmp_path / "f.py").write_text("def g(x):\n    return x\n")
        p = tmp_path / "s.json"
        p.write_text(json.dumps({"function": "f.py:g", "cases": [{"args": [1, "two"]}]}))
        s = runner.load_spec(str(p))
        assert runner.call_for(s, s["cases"][0]) == ("probe", ['[1, "two"]'])
        deploy_src, lint_src, focus = runner.contract_source(s)
        assert "class PreflightHarness" in deploy_src and "PreflightHarness" not in lint_src
        assert focus(s["cases"][0]) == "g"


class TestHarnessBuild:
    def test_keeps_the_header_and_adds_one_method(self):
        src = (ROOT / "examples" / "headline_mood.py").read_text()
        out = harness.build(src, "mood")
        assert out.splitlines()[0] == src.splitlines()[0]
        assert out.count("@gl.public.write") == 1 and "result = mood(*args)" in out

    def test_adds_header_and_import_when_missing(self):
        out = harness.build("def f():\n    return 1\n", "f")
        assert out.startswith(harness.DEFAULT_DEPENDS) and "from genlayer import *" in out

    @pytest.mark.parametrize("src,fn,msg", [
        ("def f(): pass\n", "g", "no module-level function"),
        ("class C(gl.Contract):\n    pass\ndef f(): pass\n", "f", "already defines a contract"),
        ("def f(:\n", "f", "does not parse"),
    ])
    def test_errors(self, src, fn, msg):
        with pytest.raises(harness.HarnessError, match=msg):
            harness.build(src, fn)


def sample_cases():
    t = lambda n: receipts.tx_metrics(json.loads((FIX / (n + ".json")).read_text()))  # noqa: E731
    return [analyze.summarise_case("free text", "summ", ["x"], [t("stalled_free_text")] * 2,
                                   principles=["strict_eq"]),
            analyze.summarise_case("label", "label", ["y"], [t("agreed_label")] * 2)]


class TestReport:
    def test_markdown_has_answer_table_and_every_hash(self):
        cases = sample_cases()
        md = report.markdown({"name": "demo", "runs": 2, "source_sha256": "ab" * 32,
                              "address": "0x" + "1" * 40, "deploy_tx": "0x" + "2" * 64},
                             cases, [])
        assert "**1 of 2 inputs will likely stall or fail to agree (1 STALLS, 1 PASSES).**" in md
        assert "| free text | `summ` | ✕ STALLS | 0/2" in md
        for c in cases:
            for h in c["txs"]:
                assert h in md
        assert "explorer-studio.genlayer.com/address/0x" + "1" * 40 in md

    def test_overall_line_when_all_pass(self):
        assert report.overall_line(sample_cases()[1:]) == \
            "The one input tried reached agreement (1 PASSES)."

    def test_svg_is_well_formed_with_labels_and_tooltips(self):
        import xml.etree.ElementTree as ET
        svg = report.svg_chart(sample_cases())
        root = ET.fromstring(svg)
        texts = "".join(root.itertext())
        assert "free text" in texts and "STALLS" in texts and "agreed in round 1" in texts
        assert "prefers-color-scheme: dark" in svg
        assert svg.count("<title>") >= 2


class TestCli:
    def run(self, *args):
        return subprocess.run(CLI + list(args), capture_output=True, text=True, cwd=str(ROOT))

    def test_lint_exit_codes(self):
        r = self.run("lint", "examples/support_desk.py")
        assert r.returncode == 1 and "PF101" in r.stdout and "summary_exact" in r.stdout
        assert self.run("lint", "examples/support_desk.py", "--fail-on", "never").returncode == 0
        assert self.run("lint", "examples/support_desk.py", "--function", "triage").returncode == 0

    def test_lint_json(self):
        r = self.run("lint", "examples/headline_mood.py", "--json", "--fail-on", "never")
        assert [f["rule"] for f in json.loads(r.stdout)] == ["PF110"]

    def test_dry_run_sends_nothing(self):
        r = self.run("run", "examples/support_desk.spec.json", "--dry-run")
        assert r.returncode == 0 and "28 transaction(s)" in r.stdout

    def test_harness_and_spec_errors(self):
        assert "class PreflightHarness" in self.run("harness",
                                                    "examples/headline_mood.py:mood").stdout
        assert self.run("harness", "examples/headline_mood.py:nope").returncode == 2

    def test_replay_benchmark(self, tmp_path):
        bench = ROOT.parents[1] / "research" / "equivalence-benchmark"
        if not (bench / "data" / "metrics.jsonl").exists():
            pytest.skip("benchmark data not in this checkout")
        r = self.run("replay-benchmark", "--out", str(tmp_path))
        assert r.returncode == 0
        assert "summarize / strict" in r.stdout and "STALLS" in r.stdout
        data = json.load(open(tmp_path / "report.json"))
        verdicts = {c["case"]: c["verdict"] for c in data["cases"]}
        assert len(verdicts) == 17 and sum(c["n"] for c in data["cases"]) == 408
        assert verdicts["summarize / strict"] == "STALLS"
        assert verdicts["price / strict"] == "ROTATES"
        assert verdicts["price / strict_canonical"] == "PASSES"
        assert verdicts["extract / noncomparative"] == "UNUSABLE"


def test_function_specs_lint_only_the_function_under_test():
    src = (ROOT / "examples" / "headline_mood.py").read_text()
    raw = runner.lint_findings({"function": "headline_mood.py:mood"}, src)
    fixed = runner.lint_findings({"function": "headline_mood.py:mood_canonical"}, src)
    assert [f.rule for f in raw] == ["PF110"] and fixed == []
