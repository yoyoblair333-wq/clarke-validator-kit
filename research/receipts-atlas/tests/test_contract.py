"""AtlasClaims: pure helpers (plain Python) and the contract in genlayer-test direct mode.

Slices are the real files in data/slices/. Model replies are mocked; they are the only synthetic input."""
import hashlib
import json
import math
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "atlas_claims.py")
SLICE = (ROOT / "data" / "slices" / "same_family_affinity.csv").read_text()
SHA = hashlib.sha256(SLICE.encode()).hexdigest()
ATLAS = "b" * 64
CLAIM = ("On studionet, validators disagreed less often with a leader of their own model family than with "
         "other leaders on the same contract (odds ratio about 0.39).")
LESS = json.dumps({"direction": "less", "alpha": 0.05})


def _module():
    src = Path(C).read_text().split("class AtlasClaims(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("ac")
    m.__dict__["gl"] = types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))
    exec(compile(src, "ac", "exec"), m.__dict__)
    return m


M = _module()


class TestHelpers:
    def test_no_floats_survive(self):
        r = M.ac_no_floats({"a": 0.05, "b": [1, 2.5, {"c": 1e-07}], "d": "x", "e": True})
        assert r == {"a": "0.05", "b": [1, "2.5", {"c": "1e-07"}], "d": "x", "e": True}

    def test_cmh_matches_the_analysis(self):
        import sys
        sys.path.insert(0, str(ROOT))
        from atlas import stats
        rows = M.ac_parse(SLICE, "cmh")
        exp = []
        for a, b, c, d, w in rows:
            exp += [(a, b, c, d)] * w
        ref = stats.cmh(exp)
        got = M.ac_cmh(rows)
        assert got["or_mh"] == round(ref["or_mh"], 4)
        assert got["chi2"] == round(ref["chi2"], 3)
        assert math.isclose(got["p"], ref["p"], rel_tol=1e-2)

    def test_weights_equal_repeated_rows(self):
        a = M.ac_cmh([[3, 2, 1, 4, 3]])
        b = M.ac_cmh([[3, 2, 1, 4, 1]] * 3)
        assert a == b

    def test_gate_directions(self):
        st = {"or_mh": 0.4, "p": 0.001}
        assert M.ac_gate("cmh", st, {"direction": "less", "alpha": 0.05})
        assert not M.ac_gate("cmh", st, {"direction": "greater", "alpha": 0.05})
        assert not M.ac_gate("cmh", st, {"direction": "none", "alpha": 0.05})
        assert M.ac_gate("cmh", {"or_mh": 1.4, "p": 0.3}, {"direction": "none", "alpha": 0.05})
        assert M.ac_gate("prop", {"share": 0.74}, {"low": 0.7, "high": 0.78})

    def test_prop_wilson(self):
        st = M.ac_prop([[1231, 1664]])
        assert st["share"] == 0.7398 and st["wilson_low"] < 0.7398 < st["wilson_high"]

    @pytest.mark.parametrize("bad", ["", "a,b,c,d,w\n1,2,3\n", "a,b,c,d,w\n-1,2,3,4,1\n", "1,2,3,4,1\n",
                                     "a,b,c,d,w\n1,2,x,4,1\n"])
    def test_malformed_slices_rejected(self, bad):
        with pytest.raises(ValueError):
            M.ac_parse(bad, "cmh")

    def test_hash_must_match(self):
        with pytest.raises(ValueError, match="does not match"):
            M.ac_check_args("C1", CLAIM, "cmh", SLICE, "0" * 64, ATLAS)

    @pytest.mark.parametrize("raw,f,d", [('{"faithful": true, "direction": "lower"}', True, "lower"),
                                         ('```json\n{"faithful": "no", "direction": "more"}\n```', False, "higher"),
                                         ("nonsense", None, None)])
    def test_parse_verdict(self, raw, f, d):
        v = M.ac_parse_verdict(raw)
        assert v["faithful"] is f and v["direction"] == d

    def test_agree_rule(self):
        a = {"faithful": True, "direction": "lower"}
        assert M.ac_agree(a, dict(a))
        assert not M.ac_agree(a, {"faithful": True, "direction": "higher"})
        assert not M.ac_agree(a, {"faithful": False, "direction": "lower"})
        assert not M.ac_agree({"faithful": None, "direction": None}, {"faithful": None, "direction": None})

    def test_claim_cannot_forge_the_fence(self):
        p = M.ac_prompt("x CLAIM-abc y" * 3, "cmh", M.ac_cmh(M.ac_parse(SLICE, "cmh")), "CLAIM-abc")
        assert p.count("CLAIM-abc") == 2


@pytest.fixture
def ac(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def _has_float(x):
    if isinstance(x, float):
        return True
    if isinstance(x, dict):
        return any(_has_float(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return any(_has_float(v) for v in x)
    return False


def reply(vm, faithful=True, direction="lower"):
    vm.mock_llm(r"COMPUTED STATISTICS", json.dumps({"faithful": faithful, "direction": direction}))


class TestContract:
    def test_true_claim_is_certified_and_validators_agree(self, ac, direct_vm):
        reply(direct_vm)
        r = ac.certify("C1", CLAIM, "cmh", LESS, SLICE, SHA, ATLAS)
        assert r["gate"] is True and r["faithful"] is True and r["certified"] is True
        assert float(r["stats"]["or_mh"]) < 1 and r["slice_sha256"] == SHA
        assert not _has_float(r), "calldata cannot encode floats (studionet rejected the first deploy for this)"
        assert direct_vm.run_validator()
        assert ac.get_claim("C1")["certified"] is True and ac.claims_count() == 1

    def test_validator_with_other_direction_disagrees(self, ac, direct_vm):
        reply(direct_vm)
        ac.certify("C1", CLAIM, "cmh", LESS, SLICE, SHA, ATLAS)
        direct_vm.clear_mocks()
        reply(direct_vm, direction="higher")
        assert not direct_vm.run_validator()

    def test_wrong_direction_fails_the_gate_even_if_model_is_fooled(self, ac, direct_vm):
        reply(direct_vm, faithful=True, direction="higher")
        r = ac.certify("F1", CLAIM.replace("less", "more"), "cmh", json.dumps({"direction": "greater"}),
                       SLICE, SHA, ATLAS)
        assert r["gate"] is False and r["certified"] is False

    def test_unfaithful_wording_is_not_certified(self, ac, direct_vm):
        reply(direct_vm, faithful=False, direction="lower")
        r = ac.certify("F2", "Validators never disagree with a leader of their own model family.", "cmh",
                       LESS, SLICE, SHA, ATLAS)
        assert r["gate"] is True and r["certified"] is False

    def test_tampered_slice_reverts(self, ac, direct_vm):
        with direct_vm.expect_revert("does not match"):
            ac.certify("C1", CLAIM, "cmh", LESS, SLICE.replace("\n1,", "\n2,", 1), SHA, ATLAS)
        with direct_vm.expect_revert("direction"):
            ac.certify("C1", CLAIM, "cmh", "{}", SLICE, SHA, ATLAS)
        with direct_vm.expect_revert("no such claim"):
            ac.get_claim("nope")

    def test_prop_claim(self, ac, direct_vm):
        sl = "k,n\n1231,1664\n"
        reply(direct_vm, direction="none")
        r = ac.certify("C6", "About 74% of complete rounds recorded exactly two cancelled votes.", "prop",
                       json.dumps({"low": 0.70, "high": 0.78}), sl, hashlib.sha256(sl.encode()).hexdigest(), ATLAS)
        assert r["certified"] is True and r["stats"]["k"] == 1231 and not _has_float(r)
        assert direct_vm.run_validator()
