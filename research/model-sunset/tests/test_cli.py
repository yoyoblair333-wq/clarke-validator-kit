import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "..", "ai-monoculture", "data", "studionet_validators_raw.json")


def run(*args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "sunset.py"), *args, "--today", "2026-12-04"],
                       capture_output=True, text=True, cwd=ROOT)
    return p.returncode, p.stdout


def test_default_config_fails_on_grok3():
    code, out = run("examples/genvm-module-llm.default.yaml")
    assert code == 2
    assert "RETIRED_REDIRECTED grok-3" in out and "grok-4.3" in out


def test_json_output_and_window():
    code, out = run("examples/models.txt", "--days", "146", "--json")
    d = json.loads(out)
    by = {r["model_id"]: r for r in d["rows"]}
    assert by["mistral-large-2512"]["code"] == "DEPRECATED"
    assert by["some-unknown-model"]["code"] == "UNKNOWN"
    code, out = run("examples/models.txt", "--days", "147", "--json")
    assert {r["model_id"]: r for r in json.loads(out)["rows"]}["mistral-large-2512"]["code"] == "RETIRING"


def test_studionet_list_flags_mistral_validator():
    code, out = run(RAW, "--json")
    rows = json.loads(out)["rows"]
    hits = [r for r in rows if r["code"] == "RETIRING"]
    assert [r["model_id"] for r in hits] == ["mistral-large-2512"] and hits[0]["position"] == "first"
    assert code == 2


def test_greybox_docs_default_has_no_failures():
    code, out = run("examples/greybox-docs-default.chain.yaml")
    assert code == 1 and not any(l.startswith("FAIL") for l in out.splitlines())
    assert "WINDOW_OPEN" in out and "PREVIEW" in out


def test_no_network_no_keys():
    src = open(os.path.join(ROOT, "sunset.py")).read()
    for mod in ("sunsetkit/checker.py", "sunsetkit/configs.py", "sunsetkit/registry.py"):
        src += open(os.path.join(ROOT, mod)).read()
    for bad in ("import urllib", "import requests", "import socket", "http.client", ".config/glkit",
                "from urllib", "import httpx"):
        assert bad not in src
