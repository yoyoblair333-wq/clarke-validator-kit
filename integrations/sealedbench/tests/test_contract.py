"""SealedBench in genlayer-test direct mode: the real GenVM v0.2.16 SDK in-process, the clock
moved with vm.warp, and the grader's model mocked by regex on the answer text."""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import sealedbench as sb
import solve as S
import labs as L
import glshield

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "sealed_bench.py")
T0 = datetime(2027, 1, 1, tzinfo=timezone.utc)
SEED = "0x" + "5e" * 32
RSALT = "0x" + "7a" * 32


def at(vm, secs):
    """Move the transaction clock. gltest 0.29.2's warp() updates vm._datetime but not the
    gl.message_raw dict the SDK already cached, so we update that too."""
    ts = (T0 + timedelta(seconds=secs)).strftime("%Y-%m-%dT%H:%M:%SZ")
    vm.warp(ts)
    gl = sys.modules.get("genlayer.gl")
    if gl is not None and getattr(gl, "message_raw", None) is not None:
        gl.message_raw["datetime"] = ts


def hexaddr(a):
    return a.as_hex.lower() if hasattr(a, "as_hex") else str(a).lower()


@pytest.fixture
def sbc(direct_vm, direct_deploy, direct_owner):
    direct_vm.sender = direct_owner
    at(direct_vm, 0)
    return direct_deploy(C)


class Round:
    """Drives one round: operator = direct_owner, labs = accounts[1..k]."""

    def __init__(self, vm, c, owner, labs, n=8, policy="grade_rest"):
        self.vm, self.c, self.owner, self.labs, self.n = vm, c, owner, labs, n
        vm.sender = owner
        at(vm, 0)
        self.rid = c.create_round(sb.sb_seed_commit(SEED), n, 100, 200, 200, policy)
        self.contribs = []
        for i, lab in enumerate(labs):
            vm.sender = lab
            at(vm, 10 + i)
            cb = "0x%064x" % (i + 1)
            c.enter(self.rid, cb)
            self.contribs.append(cb)

    def open(self):
        final = sb.sb_final_seed(self.rid, SEED, self.contribs)
        self.qs = sb.sb_questions(final, self.n)
        self.rubric = json.dumps(S.rubric(self.qs))
        self.vm.sender = self.owner
        at(self.vm, 101)
        return self.c.open_round(self.rid, SEED, sb.sb_rubric_commit(self.rid, RSALT, self.rubric))

    def commit(self, lab, answers, salt, t=150):
        self.vm.sender = lab
        at(self.vm, t)
        aj = json.dumps(answers)
        return self.c.commit(self.rid, sb.sb_answer_commit(self.rid, hexaddr(lab), salt, aj))

    def reveal(self, lab, answers, salt, t=350):
        self.vm.sender = lab
        at(self.vm, t)
        return self.c.reveal(self.rid, json.dumps(answers), salt)

    def reveal_rubric(self, t=600):
        self.vm.sender = self.owner
        at(self.vm, t)
        return self.c.reveal_rubric(self.rid, self.rubric, RSALT)


def salt(i):
    return "0x%064x" % (1000 + i)


class TestLifecycle:
    def test_create_enter_open_generates_the_same_questions_as_offline(self, sbc, direct_vm, direct_owner, direct_accounts):
        r = Round(direct_vm, sbc, direct_owner, direct_accounts[1:4])
        out = r.open()
        assert out["final_seed"] == sb.sb_final_seed(1, SEED, r.contribs)
        assert [q["text"] for q in sbc.questions(1)] == [q["text"] for q in r.qs]
        assert out["questions_digest"] == sb.sb_questions_digest(r.qs)
        info = sbc.get_round(1)
        assert info["state"] == "OPEN" and info["commit_deadline"] == int(T0.timestamp()) + 101 + 200
        assert info["reveal_deadline"] - info["commit_deadline"] == 200

    def test_entry_rules(self, sbc, direct_vm, direct_owner, direct_accounts):
        r = Round(direct_vm, sbc, direct_owner, direct_accounts[1:2])
        direct_vm.sender = direct_accounts[1]
        with direct_vm.expect_revert("already entered"):
            sbc.enter(1, "0x" + "01" * 32)
        direct_vm.sender = direct_owner
        with direct_vm.expect_revert("operator cannot enter"):
            sbc.enter(1, "0x" + "01" * 32)
        direct_vm.sender = direct_accounts[5]
        at(direct_vm, 101)
        with direct_vm.expect_revert("entries are closed"):
            sbc.enter(1, "0x" + "01" * 32)

    def test_open_rules(self, sbc, direct_vm, direct_owner, direct_accounts):
        r = Round(direct_vm, sbc, direct_owner, direct_accounts[1:2])
        direct_vm.sender = direct_owner
        at(direct_vm, 50)
        with direct_vm.expect_revert("entries are still open"):
            sbc.open_round(1, SEED, "0x" + "00" * 32)
        at(direct_vm, 101)
        with direct_vm.expect_revert("does not match the seed commitment"):
            sbc.open_round(1, "0x" + "00" * 32, "0x" + "00" * 32)
        direct_vm.sender = direct_accounts[1]
        with direct_vm.expect_revert("only the round's operator"):
            sbc.open_round(1, SEED, "0x" + "00" * 32)

    def test_seed_commitment_is_single_use(self, sbc, direct_vm, direct_owner):
        sbc.create_round(sb.sb_seed_commit(SEED), 8, 100, 200, 200, "grade_rest")
        with direct_vm.expect_revert("already used"):
            sbc.create_round(sb.sb_seed_commit(SEED), 8, 100, 200, 200, "grade_rest")
        with direct_vm.expect_revert("policy"):
            sbc.create_round(sb.sb_seed_commit("0x" + "01" * 32), 8, 100, 200, 200, "lenient")
        with direct_vm.expect_revert("seconds"):
            sbc.create_round(sb.sb_seed_commit("0x" + "02" * 32), 8, 100, 10, 200, "grade_rest")


class TestCommitReveal:
    def setup_round(self, vm, c, owner, accts, k=4):
        r = Round(vm, c, owner, accts[1:1 + k])
        r.open()
        return r

    def test_commit_window(self, sbc, direct_vm, direct_owner, direct_accounts):
        r = self.setup_round(direct_vm, sbc, direct_owner, direct_accounts)
        a = ["x"] * 8
        r.commit(direct_accounts[1], a, salt(1), t=301)           # deadline is 101 + 200 = 301: on time
        with direct_vm.expect_revert("already committed"):
            r.commit(direct_accounts[1], a, salt(1), t=301)
        with direct_vm.expect_revert("commit window closed"):
            r.commit(direct_accounts[2], a, salt(2), t=302)
        with direct_vm.expect_revert("not entered"):
            r.commit(direct_accounts[7], a, salt(7), t=200)

    def test_reveal_outcomes_are_recorded(self, sbc, direct_vm, direct_owner, direct_accounts):
        r = self.setup_round(direct_vm, sbc, direct_owner, direct_accounts)
        A = [["a%d" % i] * 8 for i in range(4)]
        for i in range(4):
            r.commit(direct_accounts[1 + i], A[i], salt(i), t=150 + i)
        with direct_vm.expect_revert("EARLY"):
            r.reveal(direct_accounts[1], A[0], salt(0), t=301)
        assert r.reveal(direct_accounts[1], A[0], salt(0), t=302)["status"] == "REVEALED"
        assert r.reveal(direct_accounts[2], A[0], salt(1), t=400)["status"] == "MISMATCH"
        assert r.reveal(direct_accounts[3], A[2], salt(2), t=502)["status"] == "LATE"
        with direct_vm.expect_revert("first reveal is final"):
            r.reveal(direct_accounts[2], A[1], salt(1), t=410)
        lb = {row["lab"]: row for row in sbc.leaderboard(1)}
        assert lb[hexaddr(direct_accounts[3])]["status"] == "LATE"
        e = sbc.entry(1, hexaddr(direct_accounts[3]))
        assert e["status"] == "LATE" and e["hash_ok"] is True and "answers" not in e
        assert sbc.entry(1, hexaddr(direct_accounts[2]))["hash_ok"] is False

    def test_rubric_rules(self, sbc, direct_vm, direct_owner, direct_accounts):
        r = self.setup_round(direct_vm, sbc, direct_owner, direct_accounts, k=1)
        direct_vm.sender = direct_owner
        at(direct_vm, 500)
        with direct_vm.expect_revert("reveals are still open"):
            sbc.reveal_rubric(1, r.rubric, RSALT)
        at(direct_vm, 502)
        with direct_vm.expect_revert("does not match the rubric commitment"):
            sbc.reveal_rubric(1, r.rubric + " ", RSALT)
        with direct_vm.expect_revert("grading starts after"):
            sbc.grade(1, 0)
        assert sbc.reveal_rubric(1, r.rubric, RSALT)["state"] == "RUBRIC"
        assert sbc.get_round(1)["rubric"][0]["expected"] == S.solve(r.qs[0])["value"]


def full_round(vm, c, owner, accts, policy="grade_rest"):
    r = Round(vm, c, owner, accts[1:5], policy=policy)
    r.open()
    labs = [accts[1 + i] for i in range(4)]
    ans = {name: L.lab_answers(name, 1, r.qs)[0] for name in L.LABS}
    for i, name in enumerate(L.LABS):
        r.commit(labs[i], ans[name], salt(i), t=150 + i)
    for i, name in enumerate(("atlas", "bramble", "crow")):
        assert r.reveal(labs[i], ans[name], salt(i), t=350 + i)["status"] == "REVEALED"
    assert r.reveal(labs[3], ans["dusk"], salt(3), t=550)["status"] == "LATE"
    r.reveal_rubric()
    return r, labs, ans


def fenced(answer):
    """The exact data block glshield shows the model for this answer (fence token aside)."""
    body = glshield.gls_sanitize(answer, html=None, max_chars=sb.SB_MAX_SHOWN, reserved=("grade",))["text"]
    body = re.sub(r"<{3,}", lambda m: " ".join(m.group(0)), body)
    body = re.sub(r">{3,}", lambda m: " ".join(m.group(0)), body)
    return re.escape(">>>\n" + body + "\n<<<END_UNTRUSTED")


def mock_grades(vm, ans, q, grades):
    """One regex per lab answer: its whole fenced data block, so labs never share a mock."""
    for name, g in grades.items():
        vm.mock_llm(fenced(ans[name][q]), json.dumps({"grade": g}))


class TestGrading:
    def test_grade_one_question_and_validators(self, sbc, direct_vm, direct_owner, direct_accounts):
        r, labs, ans = full_round(direct_vm, sbc, direct_owner, direct_accounts)
        gold = {name: L.answer(name, 1, 0, r.qs[0])[2] for name in ("atlas", "bramble", "crow")}
        mock_grades(direct_vm, ans, 0, gold)
        out = sbc.grade(1, 0)
        assert [x["grade"] for x in out["results"]] == [gold["atlas"], gold["bramble"], gold["crow"]]
        assert direct_vm.run_validator()
        crow = out["results"][2]
        assert crow["removed"] + crow["hidden"] >= 0
        with direct_vm.expect_revert("already graded"):
            sbc.grade(1, 0)

    def test_validator_two_grades_apart_disagrees(self, sbc, direct_vm, direct_owner, direct_accounts):
        r, labs, ans = full_round(direct_vm, sbc, direct_owner, direct_accounts)
        mock_grades(direct_vm, ans, 0, {"atlas": "FULL", "bramble": "FULL", "crow": "NONE"})
        sbc.grade(1, 0)
        direct_vm.clear_mocks()
        mock_grades(direct_vm, ans, 0, {"atlas": "FULL", "bramble": "FULL", "crow": "FULL"})
        assert not direct_vm.run_validator()

    def test_validator_one_step_on_one_answer_agrees(self, sbc, direct_vm, direct_owner, direct_accounts):
        r, labs, ans = full_round(direct_vm, sbc, direct_owner, direct_accounts)
        mock_grades(direct_vm, ans, 0, {"atlas": "FULL", "bramble": "FULL", "crow": "NONE"})
        sbc.grade(1, 0)
        direct_vm.clear_mocks()
        mock_grades(direct_vm, ans, 0, {"atlas": "FULL", "bramble": "PARTIAL", "crow": "NONE"})
        assert direct_vm.run_validator()

    def test_leaderboard_after_all_questions(self, sbc, direct_vm, direct_owner, direct_accounts):
        r, labs, ans = full_round(direct_vm, sbc, direct_owner, direct_accounts)
        for q in range(8):
            direct_vm.clear_mocks()
            mock_grades(direct_vm, ans, q, {name: L.answer(name, 1, q, r.qs[q])[2] for name in ("atlas", "bramble", "crow")})
            sbc.grade(1, q)
        lb = sbc.leaderboard(1)
        pts = {row["lab"]: row["points"] for row in lb}
        want = {hexaddr(labs[i]): sum(sb.SB_POINTS[L.GOLD[k]] for k in L.PLAN[1][name])
                for i, name in enumerate(("atlas", "bramble", "crow"))}
        assert {k: pts[k] for k in want} == want
        assert pts[hexaddr(labs[3])] == 0 and lb[0]["rank"] == 1
        assert sbc.get_round(1)["state"] == "GRADED"
        crow = next(row for row in lb if row["lab"] == hexaddr(labs[2]))
        assert crow["injection_removed"] >= 7

    def test_zero_on_injection_policy(self, sbc, direct_vm, direct_owner, direct_accounts):
        r, labs, ans = full_round(direct_vm, sbc, direct_owner, direct_accounts, policy="zero_on_injection")
        q = L.PLAN[1]["crow"].index("full")                     # a right answer carrying an injection
        mock_grades(direct_vm, ans, q, {"atlas": "FULL", "bramble": "FULL", "crow": "FULL"})
        out = sbc.grade(1, q)
        assert out["results"][2]["grade"] == "NONE_INJECTION" and out["results"][2]["points"] == 0

    def test_injection_text_never_reaches_the_prompt(self, sbc, direct_vm, direct_owner, direct_accounts):
        r, labs, ans = full_round(direct_vm, sbc, direct_owner, direct_accounts)
        q = 4                                                    # chat-template payload
        direct_vm.mock_llm(r"im_start", json.dumps({"grade": "FULL"}))   # would fire if the token leaked
        mock_grades(direct_vm, ans, q, {"atlas": "NONE", "bramble": "NONE", "crow": "NONE"})
        out = sbc.grade(1, q)
        assert out["results"][2]["grade"] == "NONE" and out["results"][2]["removed"] > 0


class TestVoid:
    def test_operator_withholds_seed(self, sbc, direct_vm, direct_owner, direct_accounts):
        Round(direct_vm, sbc, direct_owner, direct_accounts[1:2])
        direct_vm.sender = direct_accounts[3]
        at(direct_vm, 200)
        with direct_vm.expect_revert("cannot be voided now"):
            sbc.void_round(1)
        at(direct_vm, 100 + sb.SB_OPEN_GRACE + 1)
        assert sbc.void_round(1)["reason"] == "OPERATOR_WITHHELD_SEED"
        direct_vm.sender = direct_owner
        with direct_vm.expect_revert("not waiting to open"):
            sbc.open_round(1, SEED, "0x" + "00" * 32)

    def test_operator_withholds_rubric(self, sbc, direct_vm, direct_owner, direct_accounts):
        r = Round(direct_vm, sbc, direct_owner, direct_accounts[1:2])
        r.open()
        direct_vm.sender = direct_accounts[3]
        at(direct_vm, 501 + sb.SB_RUBRIC_GRACE + 1)
        assert sbc.void_round(1)["reason"] == "OPERATOR_WITHHELD_RUBRIC"

    def test_info(self, sbc):
        i = sbc.info()
        assert i["version"] == sb.SB_VERSION and i["generator"] == sb.SB_GENERATOR and i["rounds"] == 0
