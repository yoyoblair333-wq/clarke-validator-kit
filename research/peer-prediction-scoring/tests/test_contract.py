"""PeerScores: pure helpers (plain Python) and the contract in genlayer-test direct mode.

Uses the study's real matrix (data/matrix.csv). No model or web call is involved: the contract is deterministic."""
import hashlib
import json
import types
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "peer_scores.py")
MATRIX = (ROOT / "data" / "matrix.csv").read_text()
SHA = hashlib.sha256(MATRIX.encode()).hexdigest()


def _module():
    src = Path(C).read_text().split("class PeerScores(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("ps")
    m.__dict__["gl"] = types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))
    exec(compile(src, "ps", "exec"), m.__dict__)
    return m


M = _module()


def _has_float(x):
    if isinstance(x, float):
        return True
    if isinstance(x, dict):
        return any(_has_float(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return any(_has_float(v) for v in x)
    return False


class TestHelpers:
    def test_contract_matches_offline_exact(self):
        from pps.ca import ca_exact, ppm
        rows = M.pp_parse(MATRIX)
        out = M.pp_ca(rows)
        kind = {s: k for _, s, _, k in rows}
        ref, pairs, items, _ = ca_exact([(t, s, r, "real" if k == 0 else "probe") for t, s, r, k in rows])
        got = {int(x.split(":")[0]): tuple(int(v) for v in x.split(":")[1:]) for x in out["scores"]}
        assert got == {s: (ppm(ref[s]), pairs[s], items[s]) for s in ref}
        assert set(kind) >= set(got)

    def test_constant_reporter_scores_exactly_zero(self):
        rows = [r for r in M.pp_parse(MATRIX) if r[3] == 0]
        items = sorted({r[0] for r in rows})
        rows += [[t, 99, 1, 1] for t in items]
        got = {int(x.split(":")[0]): int(x.split(":")[1]) for x in M.pp_ca(rows)["scores"]}
        assert got[99] == 0

    def test_probes_do_not_change_real_scores(self):
        allr = M.pp_parse(MATRIX)
        real = [r for r in allr if r[3] == 0]
        a = {x.split(":")[0]: x for x in M.pp_ca(allr)["scores"]}
        b = {x.split(":")[0]: x for x in M.pp_ca(real)["scores"]}
        assert all(a[k] == b[k] for k in b)

    def test_rational_add_is_exact(self):
        acc = [0, 1]
        for p, q in [(1, 3), (-2, 7), (5, 21), (1, 1)]:
            acc = M.pp_add(acc, p, q)
        assert Fraction(acc[0], acc[1]) == Fraction(1, 3) - Fraction(2, 7) + Fraction(5, 21) + 1

    def test_floor_of_negative_scores(self):
        rows = [[0, 0, 1, 0], [0, 1, 0, 0], [1, 0, 0, 0], [1, 1, 1, 0], [2, 0, 1, 0], [2, 1, 1, 0]]
        from pps.ca import ca_exact, ppm
        ref, *_ = ca_exact([(t, s, r, "real") for t, s, r, _ in rows])
        got = {int(x.split(":")[0]): int(x.split(":")[1]) for x in M.pp_ca(rows)["scores"]}
        assert got == {s: ppm(v) for s, v in ref.items()}

    @pytest.mark.parametrize("bad", ["", "a,b,c,d\n1,2,3,0", "item,seat,report,kind\n1,2,3", "item,seat,report,kind\n1,2,1,2",
                                     "item,seat,report,kind\n1,2,1,0\n1,2,0,0", "item,seat,report,kind\n-1,2,1,0",
                                     "item,seat,report,kind\n1,2,1,0\n2,2,1,1", "item,seat,report,kind\n1.5,2,1,0"])
    def test_malformed_matrices_rejected(self, bad):
        with pytest.raises(ValueError):
            M.pp_parse(bad)


@pytest.fixture
def ps(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


class TestContract:
    def test_post_then_compute(self, ps, direct_vm):
        r = ps.post_matrix(MATRIX, SHA)
        assert r == {"matrix_sha256": SHA, "rows": MATRIX.count("\n") - 1}
        out = ps.compute()
        assert not _has_float(out), "calldata cannot encode floats"
        assert out["matrix_sha256"] == SHA and out["S"] == "1001" and out["computation"] == 1
        assert json.loads(ps.get_result())["scores"] == out["scores"]
        assert ps.get_matrix_sha256() == SHA
        offline = M.pp_ca(M.pp_parse(MATRIX))
        assert out["scores"] == offline["scores"]

    def test_wrong_hash_reverts(self, ps, direct_vm):
        with direct_vm.expect_revert("does not match"):
            ps.post_matrix(MATRIX, "0" * 64)

    def test_compute_without_matrix_reverts(self, ps, direct_vm):
        with direct_vm.expect_revert("no matrix"):
            ps.compute()

    def test_repeat_compute_is_identical(self, ps, direct_vm):
        ps.post_matrix(MATRIX, SHA)
        a = ps.compute()
        b = ps.compute()
        assert a["scores"] == b["scores"] and b["computation"] == 2
