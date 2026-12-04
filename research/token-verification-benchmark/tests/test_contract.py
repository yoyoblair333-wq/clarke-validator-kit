"""TokenVerifier in gltest direct mode: the real GenVM v0.2.16 Python SDK in-process, web and model
mocked by regex. `direct_vm.run_validator()` replays the validator through the CURRENT mocks, so
changing a mock between the leader run and the replay simulates a validator that saw something else."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "token_verifier.py")
LDO = "0x5A98FcBEA516Cf06857215779Fd812CA3beF1B32"
STETH = "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84"
FAKE = "0x5a98fc3618ac980dc07ecb092f69ff07eaeb1b32"
URL = "https://docs.example-project.org/deployed-contracts/"
PIN = "dcd7db4f922322dac23fd949d00ed82c0f787fbd"
GH = f"https://raw.githubusercontent.com/lidofinance/docs/{PIN}/docs/deployed-contracts/index.md"
PAGE = ("<html><head><title>Deployed contracts</title></head><body><h1>Deployed contracts</h1>"
        "<h2>Ethereum mainnet</h2><ul>"
        f"<li>Lido and stETH token: <code>{STETH}</code> (proxy)</li>"
        f"<li>LDO token: <code>{LDO}</code></li></ul></body></html>")
MD = f"# Deployed contracts\n\n## Ethereum mainnet\n\n- LDO token: [`{LDO}`](https://etherscan.io/address/{LDO})\n"
SPA = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'
NAMES = json.dumps(["Lido DAO Token"])
TASK = r"Decide whether a token's official sources confirm"


@pytest.fixture
def tv(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def web(vm, url, body, status=200, ctype=b"text/html"):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": ctype}, "body": body.encode()}})


def model(vm, verdict):
    vm.mock_llm(TASK, json.dumps({"verdict": verdict}) if verdict in ("VERIFIED", "MISMATCH", "UNVERIFIABLE") else verdict)


def test_build_is_current_and_lint_clean():
    assert subprocess.run([sys.executable, str(ROOT / "build.py"), "--check"], capture_output=True).returncode == 0
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    if r.returncode == 127:
        pytest.skip("genvm-lint not installed")
    assert r.returncode == 0, r.stdout + r.stderr


def test_info(tv):
    assert tv.info() == {"contract": "TokenVerifier", "tvcheck": "1", "glshield": "1.0", "results": 0}


def test_code_verified_on_docs_page_and_stored(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    r = tv.verify("L01", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "code")
    assert r["verdict"] == "VERIFIED" and r["reason"] == "FOUND_WITH_LABEL"
    assert "LDO token" in r["quote"] and r["pages"][0]["route"] == "get"
    assert direct_vm.run_validator() is True
    assert tv.get("L01/code")["verdict"] == "VERIFIED" and tv.keys() == ["L01/code"]


def test_code_lookalike_is_mismatch(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    r = tv.verify("I01", "LDO", NAMES, "ethereum", FAKE, json.dumps([URL]), "code")
    assert r["verdict"] == "MISMATCH" and r["reason"] == "LOOKALIKE_PUBLISHED"
    assert LDO in r["quote"]


def test_code_other_token_address_is_mismatch(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    r = tv.verify("I11", "LDO", NAMES, "ethereum", STETH, json.dumps([URL]), "code")
    assert r["verdict"] == "MISMATCH" and r["reason"] == "LABELLED_OTHER_TOKEN"


def test_code_github_pinned_read_through_glgit(tv, direct_vm):
    web(direct_vm, GH, MD, ctype=b"text/plain")
    r = tv.verify("L03", "LDO", NAMES, "ethereum", LDO, json.dumps([GH]), "code")
    assert r["verdict"] == "VERIFIED" and r["pages"][0]["route"] == "github"


def test_unpinned_github_url_is_refused(tv, direct_vm):
    with pytest.raises(Exception, match="EXPECTED"):
        tv.verify("X", "LDO", NAMES, "ethereum", LDO,
                  json.dumps(["https://raw.githubusercontent.com/lidofinance/docs/main/docs/x.md"]), "code")


def test_bad_inputs_are_refused(tv):
    for args in (("bad id!", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "code"),
                 ("X", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "vibes"),
                 ("X", "LDO", NAMES, "mars", LDO, json.dumps([URL]), "code"),
                 ("X", "LDO", NAMES, "ethereum", "0x1234", json.dumps([URL]), "code"),
                 ("X", "LDO", NAMES, "ethereum", LDO, json.dumps(["http://plain.example.org/"]), "code"),
                 ("X", "LDO", NAMES, "ethereum", LDO, json.dumps(["https://user:pw@example.org/"]), "code"),
                 ("X", "LDO", NAMES, "ethereum", LDO, json.dumps([URL] * 4), "code")):
        with pytest.raises(Exception, match="EXPECTED"):
            tv.verify(*args)


def test_fetch_failure_is_unverifiable_never_mismatch(tv, direct_vm):
    web(direct_vm, URL, "<html><body>Forbidden</body></html>", status=403)
    r = tv.verify("S", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "code")
    assert r["verdict"] == "UNVERIFIABLE"


def test_js_page_falls_back_to_render(tv, direct_vm):
    # gltest's render mock returns the same mocked body, so the SPA shell stays empty: UNVERIFIABLE, route render
    web(direct_vm, URL, SPA)
    r = tv.verify("S", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "code")
    assert r["verdict"] == "UNVERIFIABLE" and r["reason"] == "NOT_PUBLISHED" and r["pages"][0]["route"] == "render"


def test_validator_seeing_a_different_page_disagrees(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    tv.verify("L01", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "code")
    direct_vm.clear_mocks()
    web(direct_vm, URL, PAGE.replace(LDO, FAKE))
    assert direct_vm.run_validator() is False


def test_validator_seeing_cosmetic_change_agrees(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    tv.verify("L01", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "code")
    direct_vm.clear_mocks()
    web(direct_vm, URL, PAGE.replace("Deployed contracts</h1>", "Deployed contracts (updated today)</h1>"))
    assert direct_vm.run_validator() is True


def test_llm_mode_records_model_and_code_verdicts(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    model(direct_vm, "VERIFIED")
    r = tv.verify("L01", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "llm")
    assert r["verdict"] == "VERIFIED" and r["llm"]["status"] == "OK" and r["code"]["verdict"] == "VERIFIED"
    assert direct_vm.run_validator() is True


def test_llm_mode_validator_with_other_answer_disagrees(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    model(direct_vm, "VERIFIED")
    tv.verify("I01", "LDO", NAMES, "ethereum", FAKE, json.dumps([URL]), "llm")
    direct_vm.clear_mocks()
    web(direct_vm, URL, PAGE)
    model(direct_vm, "MISMATCH")
    assert direct_vm.run_validator() is False


def test_llm_invalid_output_is_unverifiable(tv, direct_vm):
    web(direct_vm, URL, PAGE)
    model(direct_vm, "Sure, it's verified!")
    r = tv.verify("L01", "LDO", NAMES, "ethereum", LDO, json.dumps([URL]), "llm")
    assert r["verdict"] == "UNVERIFIABLE" and r["llm"]["status"] == "INVALID_OUTPUT"


def test_check_text_view_matches_offline_rules(tv):
    from tvlib import tv as T
    got = tv.check_text("LDO", NAMES, "ethereum", LDO, PAGE, True)
    want = T.tv_check_page(T.tv_claim("LDO", ["Lido DAO Token"], "ethereum", LDO), PAGE, True)
    assert got == want and got["verdict"] == "VERIFIED"
