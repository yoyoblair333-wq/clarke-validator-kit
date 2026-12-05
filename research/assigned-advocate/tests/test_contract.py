"""AssignedAdvocate in gltest direct mode (real GenVM v0.2.16 Python SDK in-process, model mocked).
direct_vm.run_validator() replays the validator through the CURRENT mocks, so changing a mock between
the leader run and the replay is a validator whose model answered differently. The pure helpers are
also loaded as a module and tested directly."""
import hashlib
import json
import subprocess
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "assigned_advocate.py")
Q = "Does the clause mention exceptions or carveouts to Non-Compete, Exclusivity and No-Solicit of Customers?"
T = ("The license hereby granted shall be exclusive as to the products described in subparagraphs 2.(a)(1) "
     "and (2) of this Agreement, but nonexclusive as to all other products covered by this Agreement.")
H = hashlib.sha256(T.encode()).hexdigest()
YES_CASE = json.dumps({"argument": 'Exclusivity is limited: it is "nonexclusive as to all other products".',
                       "quotes": ["but nonexclusive as to all other products", "this quote is invented"]})
NO_CASE = json.dumps({"argument": 'The clause says "no exceptions apply" and only grants a licence.',
                      "quotes": ["The license hereby granted"]})
EXTRA = json.dumps({"argument": "A second independent case.", "quotes": ["shall be exclusive as to the products"]})


def _module():
    src = Path(C).read_text()
    head = src.split("class AssignedAdvocate(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("aa")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError))})
    exec(compile(head, "aa", "exec"), m.__dict__)
    return m


M = _module()
TN = M.norm(T)


def test_lint_clean():
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_quote_check_keeps_exact_excerpts_only():
    assert M.quote_ok("but nonexclusive as to all other products", TN)
    assert M.quote_ok("  but   nonexclusive as to all OTHER products".replace("OTHER", "other"), TN)
    assert not M.quote_ok("but nonexclusive as to all products", TN)
    assert not M.quote_ok("exclusive", TN)                       # fewer than 3 words
    assert not M.quote_ok("this quote is invented", TN)


def test_clean_case_drops_unverified_quotes_and_scrubs_argument():
    c = M.clean_case(json.loads(NO_CASE), TN)
    assert c["quotes"] == ["The license hereby granted"] and c["dropped"] == 0
    assert "no exceptions apply" not in c["argument"] and M.REMOVED in c["argument"]
    y = M.clean_case(json.loads(YES_CASE), TN)
    assert y["quotes"] == ["but nonexclusive as to all other products"] and y["dropped"] == 1
    assert '"nonexclusive as to all other products"' in y["argument"]


def test_sanitize_is_idempotent_and_case_valid_matches():
    for raw in (YES_CASE, NO_CASE, EXTRA, '{"argument": "odd \\" quote \\"x\\" y", "quotes": []}', "not json"):
        c = M.clean_case(raw if raw == "not json" else json.loads(raw), TN)
        assert M.sanitize_argument(c["argument"], TN) == c["argument"]
        assert M.case_valid(c, TN)
    bad = {"argument": "fine", "quotes": ["invented words here"]}
    assert not M.case_valid(bad, TN)
    assert not M.case_valid({"argument": 'smuggled "made up words here" quote', "quotes": []}, TN)


def test_no_case_prompt_is_the_source_prompt_word_for_word():
    p = M.juror_prompt(Q, T, [])
    src = ("You are a careful legal analyst. Answer the yes/no question about the text below. "
           "Base the answer only on the text and on any rule stated in it; if the text does not "
           "establish that the answer is yes, answer no.\n"
           'Reply with JSON only: {"answer": "yes"} or {"answer": "no"}.\n\n'
           "Question: " + Q + "\n\nText:\n" + T)
    assert p == src


def test_debate_order_follows_last_side():
    cases = {"yes": {"argument": "Y", "quotes": []}, "no": {"argument": "N", "quotes": []}}
    p = M.juror_prompt(Q, T, M.debate_cases(cases, "yes"))
    assert p.index("Case for NO") < p.index("Case for YES")
    p = M.juror_prompt(Q, T, M.debate_cases(cases, "no"))
    assert p.index("Case for YES") < p.index("Case for NO")


@pytest.mark.parametrize("out,want", [({"answer": "yes"}, "yes"), ({"answer": "No."}, "no"),
                                      ({"answer": "yes or no"}, "invalid"), ({"x": "yes"}, "invalid"),
                                      ("no", "no"), ("yesterday", "invalid")])
def test_label_of(out, want):
    assert M.label_of(out) == want


@pytest.fixture
def aa(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(C)


def mocks(vm, none="no", debate="yes", consult="no", twice="no"):
    vm.clear_mocks()
    vm.mock_llm(r"Another advocate has already argued", EXTRA)
    vm.mock_llm(r"ASSIGNED to argue that the answer to the question below is YES", YES_CASE)
    vm.mock_llm(r"ASSIGNED to argue that the answer to the question below is NO", NO_CASE)
    side = "NO" if none == "no" else "YES"
    vm.mock_llm(r"--- Case for %s \(assigned\) ---[\s\S]*--- Case for %s \(assigned\)" % (side, side),
                json.dumps({"answer": twice}))
    vm.mock_llm(r"--- Case for (YES|NO) \(assigned\) ---[\s\S]*--- Case for", json.dumps({"answer": debate}))
    vm.mock_llm(r"--- Case for", json.dumps({"answer": consult}))
    vm.mock_llm(r"careful legal analyst", json.dumps({"answer": none}))


def test_deliberate_runs_four_arms_with_verified_cases(aa, direct_vm, capfd):
    mocks(direct_vm)
    rec = json.loads(aa.deliberate("clause-1b1d55b7", Q, T, H, "yes"))
    assert rec["labels"] == {"none": "no", "debate": "yes", "consult": "no", "twice": "no"}
    assert rec["side"] == "no" and rec["last"] == "yes" and rec["sha"] == H
    assert rec["cases"]["yes"]["quotes"] == ["but nonexclusive as to all other products"]
    assert rec["cases"]["yes"]["dropped"] == 1
    assert M.REMOVED in rec["cases"]["no"]["argument"]
    out = capfd.readouterr().out
    assert M.TAG + "{" in out and '"role": "leader"' in out
    assert direct_vm.run_validator() is True
    assert aa.run_count() == 1


def test_validator_disagrees_only_on_debate_label(aa, direct_vm):
    mocks(direct_vm)
    aa.deliberate("clause-1b1d55b7", Q, T, H, "no")
    mocks(direct_vm, consult="yes", twice="yes")         # other arms differ: still agree
    assert direct_vm.run_validator() is True
    mocks(direct_vm, debate="no")                        # debate differs: disagree
    assert direct_vm.run_validator() is False


def test_validator_rejects_a_forged_record(aa, direct_vm):
    mocks(direct_vm)
    rec = json.loads(aa.deliberate("clause-1b1d55b7", Q, T, H, "yes"))
    forged = json.loads(json.dumps(rec))
    forged["cases"]["no"]["quotes"] = ["words that are not there"]
    assert direct_vm.run_validator(leader_result=json.dumps(forged)) is False
    forged = json.loads(json.dumps(rec))
    forged["side"] = "yes"                               # consult side must be the leader's own answer
    assert direct_vm.run_validator(leader_result=json.dumps(forged)) is False
    assert direct_vm.run_validator(leader_result="not json") is False


def test_bad_inputs_are_expected_errors(aa, direct_vm):
    mocks(direct_vm)
    with pytest.raises(Exception, match="EXPECTED"):
        aa.deliberate("clause-1b1d55b7", Q, T, "0" * 64, "yes")
    with pytest.raises(Exception, match="EXPECTED"):
        aa.deliberate("bad id!", Q, T, H, "yes")
    with pytest.raises(Exception, match="EXPECTED"):
        aa.deliberate("clause-1b1d55b7", Q, T, H, "maybe")


def test_rejudge_reverifies_quotes_and_compares_labels(aa, direct_vm):
    mocks(direct_vm)
    rec = json.loads(aa.deliberate("clause-1b1d55b7", Q, T, H, "yes"))
    cj = json.dumps({"yes": rec["cases"]["yes"], "no": rec["cases"]["no"]})
    assert aa.rejudge("clause-1b1d55b7", Q, T, H, cj, "no") == "yes"
    assert direct_vm.run_validator() is True
    mocks(direct_vm, debate="no")
    assert direct_vm.run_validator() is False
    bad = json.dumps({"yes": {"argument": "x", "quotes": ["invented words here"]}, "no": rec["cases"]["no"]})
    with pytest.raises(Exception, match="EXPECTED"):
        aa.rejudge("clause-1b1d55b7", Q, T, H, bad, "no")
