"""glv-profile: classification, percentiles, and a short real sample of this machine."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import glv_profile as gp  # noqa: E402


def test_classify():
    assert gp.classify("/opt/genlayer/v0.6.1/bin/genlayernode run --config x") == "node"
    assert gp.classify("/opt/genlayer/v0.6.1/opt/genvm/bin/genvm-modules llm") == "genvm"
    assert gp.classify("/opt/google/chrome/chrome --headless") == "webdriver"
    assert gp.classify("/bin/alloy run") == "monitoring"
    assert gp.classify("sshd: root") is None


def test_pct():
    assert gp.pct([1, 2, 3, 4, 5], 50) == 3
    assert gp.pct([1, 2, 3, 4, 100], 95) == 100
    assert gp.pct([], 50) is None


def test_real_short_run(tmp_path):
    out = tmp_path / "r.json"
    assert gp.main(["run", "--duration", "3", "--interval", "1", "--out", str(out), "--label", "t"]) == 0
    r = json.loads(out.read_text())
    assert r["summary"]["samples"] >= 2
    assert 0 <= r["summary"]["host_cpu_pct"]["p50"] <= 100
    assert r["host"]["cpus"] >= 1


def test_compare(tmp_path, capsys):
    out = tmp_path / "r.json"
    gp.main(["run", "--duration", "2", "--interval", "1", "--out", str(out)])
    assert gp.main(["compare", str(out), str(out)]) == 0
    assert "host CPU % p50/p95" in capsys.readouterr().out


def test_no_secret_paths_read(monkeypatch, tmp_path):
    seen = []
    real = open

    def spy(path, *a, **k):
        seen.append(str(path))
        return real(path, *a, **k)
    monkeypatch.setattr("builtins.open", spy)
    gp.main(["run", "--duration", "1", "--interval", "1", "--out", str(tmp_path / "x.json")])
    assert not any(s.startswith("/proc/") and s.endswith(("/environ", "/mem")) for s in seen)
    assert not any("node.env" in s or "keystore" in s for s in seen)
