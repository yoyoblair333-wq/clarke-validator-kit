"""ExecBench in genlayer-test direct mode (GenVM v0.2.16 SDK in-process, web + LLM mocked)."""
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "exec_bench.py")
URL = "https://example.com/"


def _module():
    """The contract's pure helpers, without the GenVM runtime."""
    src = (ROOT / "contracts" / "exec_bench.py").read_text()
    head = src.split("def web_part()")[0].replace("from genlayer import *", "")
    m = types.ModuleType("xb")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "xb", "exec"), m.__dict__)
    return m


M = _module()


def web(vm, body=b"<html>hello</html>", status=200):
    vm.mock_web("^" + re.escape(URL) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": b"text/html"}, "body": body}})


def llm(vm, answer="YES"):
    vm.mock_llm(r".*", answer)


@pytest.fixture
def xb(direct_vm, direct_deploy, direct_alice, sandbox):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    sandbox()
    return c


class TestHelpers:
    def test_word(self):
        assert M.word(" yes.") == "YES"
        assert M.word("No, it is not") == "NO"
        assert M.word("maybe") == "OTHER"
        assert M.word(None) == "OTHER"

    @pytest.mark.parametrize("n", [0, 1, 15, 16, 17, 4096])
    def test_pad_length(self, n):
        p = M.pad(n)
        assert len(p) == (0 if n == 0 else n + 1)
        assert p == M.pad(n)                       # deterministic

    def test_lcg_is_deterministic_and_moves(self):
        assert M.lcg(1000, 7) == M.lcg(1000, 7)
        assert M.lcg(1000, 7) != M.lcg(1001, 7)
        assert M.lcg(1, 0) == 12345

    def test_bounded(self):
        assert M.bounded(3, 0, 3, "k") == 3
        with pytest.raises(ValueError, match=r"\[EXPECTED\] k must be 0-3"):
            M.bounded(4, 0, 3, "k")


class TestDeterministicMethods:
    def test_noop_counts(self, xb):
        assert xb.noop() == 1
        assert xb.noop() == 2
        assert xb.stats()["calls"] == 2

    def test_store_blob_rewrites_in_place(self, xb):
        assert xb.store_blob(65536) == 65536
        assert xb.store_blob(10) == 10
        assert xb.stats()["blob"] == 10

    def test_tm_put_and_scan(self, xb):
        assert xb.tm_put(10) == 10
        assert xb.tm_put(5) == 15
        assert xb.tm_scan() == 15 * 32
        assert xb.stats()["tm"] == 15

    def test_arr_push(self, xb):
        assert xb.arr_push(200) == 200
        assert xb.arr_push(1) == 201

    def test_fill(self, xb):
        assert xb.fill(100, 1000) == 100
        s = xb.stats()
        assert s["tm"] == 100 and s["blob"] == 1000

    @pytest.mark.parametrize("n", [0, 1024, 65536])
    def test_echo_returns_length_only(self, xb, n):
        assert xb.echo("a" * n) == n
        assert xb.stats()["last"] == str(n)

    def test_burn_matches_helper(self, xb):
        assert xb.burn(1000) == M.lcg(1000, 1)

    @pytest.mark.parametrize("call", [
        lambda c: c.tm_put(0), lambda c: c.tm_put(2001), lambda c: c.burn(0),
        lambda c: c.store_blob(-1), lambda c: c.nd(4, "web", 0), lambda c: c.nd(1, "ftp", 0),
        lambda c: c.nd(1, "web", 20000), lambda c: c.emit_self(0)])
    def test_bounds_rejected(self, xb, direct_vm, call):
        with direct_vm.expect_revert("[EXPECTED]"):
            call(xb)


class TestNondet:
    def test_zero_blocks_touch_nothing(self, xb):
        assert xb.nd(0, "web", 0) == ""

    @pytest.mark.parametrize("k", [1, 2, 3])
    def test_web_blocks(self, xb, direct_vm, k):
        web(direct_vm)
        assert xb.nd(k, "web", 0) == ",".join(["200:18"] * k)

    def test_llm_block(self, xb, direct_vm):
        llm(direct_vm, "Yes.")
        assert xb.nd(1, "llm", 0) == "YES"

    def test_both_in_one_block(self, xb, direct_vm):
        web(direct_vm)
        llm(direct_vm, "no")
        assert xb.nd(1, "both", 0) == "200:18/NO"

    def test_out_bytes_padded_but_state_bounded(self, xb, direct_vm):
        web(direct_vm)
        out = xb.nd(1, "web", 4096)
        assert out.startswith("200:18|0123") and len(out) == 64

    def test_validator_rejects_different_body_length(self, xb, direct_vm):
        web(direct_vm)
        xb.nd(1, "web", 0)
        direct_vm.clear_mocks()
        web(direct_vm, body=b"<html>hello!</html>")
        # strict_eq goes through run_nondet; the captured validator re-runs the block
        assert direct_vm.run_validator() is False

    def test_validator_accepts_same_reading(self, xb, direct_vm):
        web(direct_vm)
        xb.nd(1, "web", 0)
        assert direct_vm.run_validator() is True


class TestSchema:
    def test_every_benchmark_method_is_public(self):
        src = (ROOT / "contracts" / "exec_bench.py").read_text()
        for m in ("noop", "store_blob", "tm_put", "arr_push", "tm_scan", "fill", "echo", "burn", "nd", "emit_self"):
            assert re.search(r"@gl\.public\.write\n    def " + m + r"\(", src), m

    def test_depends_header_pins_v0_2_16(self):
        first = (ROOT / "contracts" / "exec_bench.py").read_text().splitlines()[0]
        assert "1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" in first


sys.modules.setdefault("xb_helpers", M)
