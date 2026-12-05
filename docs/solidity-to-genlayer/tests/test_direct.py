"""Direct Mode half of the suite (genlayer-test 0.29.2, runner py-genlayer:1jb45aa8...).

Three kinds of test, by name:
  test_pNN_*     a claim of the guide, in a case where Direct Mode runs the same std code
                 as GenVM (storage, arithmetic, hashing, UserError text, argument decoding);
  test_ctl_*     negative controls: written the way a Solidity developer would expect,
                 they must fail (marked xfail(strict=True), so an unexpected pass is an error);
  test_dm_pNN_*  what a Direct Mode test shows for a pattern whose real behaviour needs GenVM.
                 These pass when Direct Mode behaves as predicted; the guide gives the GenVM
                 result from studionet next to them.
Run:  python -m pytest tests/test_direct.py   (from this folder, with genlayer-test 0.29.2)
"""
import pytest

from conftest import contract, raised

U256_MAX = 2 ** 256 - 1


class _LazyAddresses(dict):
    """Addresses are made on first use, after a deploy has put the pinned SDK on sys.path."""

    def __missing__(self, k):
        from gltest.direct.loader import create_address
        a = create_address("s2g-" + k)
        assert type(a).__name__ == "Address"
        self[k] = a
        return a


@pytest.fixture
def addrs():
    return _LazyAddresses()


# ---------------------------------------------------------------- P01 state variables
def test_p01_fields_start_at_zero_values(direct_deploy, observe):
    c = direct_deploy(contract("storage_basics.py"))
    d = observe("defaults", c.defaults())
    assert d == {"count": 0, "paused": False, "label": ""}
    c.increment()
    assert observe("after_increment", c.get_count()) == 1


def test_p01_plain_int_field_is_refused(direct_deploy, observe):
    try:
        direct_deploy(contract("bad_int_field.py"))
        cause = None
    except ImportError as e:  # genlayer-test wraps errors raised while the contract module loads
        cause = e.__cause__
    observe("exception", type(cause).__name__)
    observe("message", str(cause))
    assert type(cause).__name__ == "TypeError"
    assert "use `bigint` or one of sized integers" in str(cause)


# ---------------------------------------------------------------- P02 mapping reads
def test_p02_missing_key_raises_keyerror(direct_deploy, addrs, observe):
    c = direct_deploy(contract("storage_basics.py"))
    exc, _ = raised(c.balance_of_unchecked, addrs["alice"])
    observe("exception", exc)
    assert exc == "KeyError"
    assert observe("get_with_default", c.balance_of(addrs["alice"])) == 0


@pytest.mark.xfail(strict=True, reason="negative control: a TreeMap read written as if a missing key returned 0")
def test_ctl_p02_missing_key_read_as_zero(direct_deploy, addrs):
    c = direct_deploy(contract("storage_basics.py"))
    assert c.balance_of_unchecked(addrs["alice"]) == 0


# ---------------------------------------------------------------- P03 delete, length, iteration
def test_p03_iteration_is_sorted_and_delete_of_missing_key_raises(direct_deploy, addrs, observe):
    c = direct_deploy(contract("storage_basics.py"))
    order = [addrs["carol"], addrs["alice"], addrs["dave"], addrs["bob"]]
    for i, a in enumerate(order):
        c.credit(a, i + 1)
    got = observe("holders", c.holders())
    inserted = [a.as_hex for a in order]
    observe("insertion_order", inserted)
    assert got == sorted(inserted, key=lambda h: bytes.fromhex(h[2:]))
    assert got != inserted
    assert observe("holder_count", c.holder_count()) == 4
    c.close(addrs["bob"])
    assert c.holder_count() == 3
    exc, _ = raised(c.close, addrs["bob"])
    assert observe("delete_missing_exception", exc) == "KeyError"


@pytest.mark.xfail(strict=True, reason="negative control: delete of a missing key expected to be a no-op, as in Solidity")
def test_ctl_p03_delete_missing_is_noop(direct_deploy, addrs):
    c = direct_deploy(contract("storage_basics.py"))
    c.close(addrs["alice"])


# ---------------------------------------------------------------- P04 nested mappings
def test_p04_nested_write_needs_inner_map(direct_deploy, direct_vm, addrs, observe):
    c = direct_deploy(contract("storage_basics.py"))
    direct_vm.sender = addrs["alice"]
    exc, _ = raised(c.approve_naive, addrs["bob"], 5)
    assert observe("naive_first_approval", exc) == "KeyError"
    c.approve(addrs["bob"], 5)
    assert observe("allowance", c.allowance(addrs["alice"], addrs["bob"])) == 5
    c.approve_naive(addrs["carol"], 7)  # works once the inner map exists
    assert observe("naive_after_inner_exists", c.allowance(addrs["alice"], addrs["carol"])) == 7


# ---------------------------------------------------------------- P05 arrays
def test_p05_negative_index_and_empty_pop(direct_deploy, observe):
    c = direct_deploy(contract("storage_basics.py"))
    for v in (10, 20, 30):
        c.push(v)
    assert observe("last_via_minus_one", c.last()) == 30
    c.pop()
    assert observe("len_after_pop", c.items_len()) == 2
    assert c.last() == 20
    c.pop()
    c.pop()
    exc, msg = raised(c.pop)
    observe("empty_pop", [exc, msg])
    assert exc == "Exception" and "empty" in msg
    exc2, _ = raised(c.last)
    assert observe("last_on_empty", exc2) == "IndexError"


# ---------------------------------------------------------------- P06 structs
def test_p06_storage_reference_and_explicit_copy(direct_deploy, observe):
    c = direct_deploy(contract("storage_basics.py"))
    c.add_proposal("a")
    assert observe("after_append_then_local_edit", c.votes_of(0)) == 0
    c.vote(0)
    assert observe("after_vote_via_reference", c.votes_of(0)) == 1
    c.vote_on_copy(0)
    assert observe("after_vote_on_copy", c.votes_of(0)) == 1


# ---------------------------------------------------------------- P07 return values
def test_dm_p07_direct_returns_python_tuple(direct_deploy, observe):
    c = direct_deploy(contract("storage_basics.py"))
    v = c.summary_tuple()
    observe("type", type(v).__name__)
    assert isinstance(v, tuple)


# ---------------------------------------------------------------- P08 constants
def test_p08_constant_guard(direct_deploy, observe):
    c = direct_deploy(contract("storage_basics.py"))
    exc, msg = raised(c.set_fee, 501)
    observe("set_fee_501", [exc, msg])
    assert exc in ("UserError", "ContractRollback") and msg == "fee too high"
    c.set_fee(100)
    assert c.get_fee() == 100


def test_dm_p08_direct_keeps_undeclared_attribute(direct_deploy, observe):
    c = direct_deploy(contract("storage_basics.py"))
    c.set_undeclared(7)
    assert observe("max_fee_after", c.max_fee()) == 7


# ---------------------------------------------------------------- P09 constructor
def test_p09_constructor_args(direct_deploy, direct_vm, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    assert observe("fee", c.get_fee()) == 30
    assert observe("owner_is_deployer", c.is_owner()) is True


# ---------------------------------------------------------------- P11 msg.sender
def test_p11_sender_is_an_address_not_a_string(direct_deploy, direct_vm, addrs, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    owner_hex = c.whoami()
    observe("whoami", owner_hex)
    assert c.is_owner() is True
    assert observe("is_owner_by_string_as_owner", c.is_owner_by_string(owner_hex)) is False
    direct_vm.sender = addrs["bob"]
    assert observe("is_owner_as_bob", c.is_owner()) is False
    assert c.whoami() == addrs["bob"].as_hex


# ---------------------------------------------------------------- P13 modifiers
def test_p13_owner_check_uses_usererror(direct_deploy, direct_vm, addrs, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    c.set_fee(40)
    direct_vm.sender = addrs["bob"]
    exc, msg = raised(c.set_fee, 50)
    observe("non_owner", [exc, msg])
    assert msg == "caller is not the owner"
    assert c.get_fee() == 40


def test_dm_p13_direct_calls_unmarked_method(direct_deploy, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    exc, _ = raised(c.set_fee_broken, 55)
    observe("exception", exc)
    assert exc is None and c.get_fee() == 55


# ---------------------------------------------------------------- P14-P16 errors
def test_p14_usererror_message(direct_deploy, observe):
    c = direct_deploy(contract("errors.py"))
    exc, msg = raised(c.withdraw, 1000)
    observe("withdraw_1000", [exc, msg])
    assert msg == "insufficient balance"


def test_dm_p14_direct_shows_assert_text(direct_deploy, observe):
    c = direct_deploy(contract("errors.py"))
    exc, msg = raised(c.withdraw_with_assert, 1000)
    observe("withdraw_with_assert_1000", [exc, msg])
    assert exc == "AssertionError" and msg == "insufficient balance"


def test_dm_p15_direct_keeps_writes_of_failed_call(direct_deploy, observe):
    c = direct_deploy(contract("errors.py"))
    raised(c.write_then_revert)
    assert observe("state_after", c.state()) == "0|drained"


def test_p16_caught_error_keeps_earlier_writes(direct_deploy, observe):
    c = direct_deploy(contract("errors.py"))
    c.write_then_catch()
    assert observe("state_after", c.state()) == "1|caught"


# ---------------------------------------------------------------- P17-P19 call surface
def test_dm_p17_direct_keeps_write_in_view(direct_deploy, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    c.touch_in_view()
    assert observe("touches_after", c.get_touches()) == 1


def test_p18_internal_helper(direct_deploy, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    assert observe("quote_10000", c.quote(10000)) == 9970


def test_dm_p18_direct_calls_internal_helper(direct_deploy, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    exc, v = raised(c._fee_for, 10000)
    observe("call", [exc, v])
    assert exc is None and v == 30


def test_dm_p19_direct_accepts_value_on_non_payable(direct_deploy, direct_vm, observe):
    c = direct_deploy(contract("dispatch.py"), 30)
    direct_vm.deal(direct_vm.sender, 10 ** 18)
    direct_vm.value = 5
    try:
        exc, _ = raised(c.register)
    finally:
        direct_vm.value = 0
    assert observe("exception", exc) is None


# ---------------------------------------------------------------- P21 overflow
def test_p21_overflow_unchecked_in_memory_checked_on_store(direct_deploy, observe):
    c = direct_deploy(contract("numbers.py"))
    assert observe("add_in_memory", c.add_in_memory(U256_MAX, 1)) == 2 ** 256
    exc, msg = raised(c.store_sum, U256_MAX, 1)
    observe("store_sum", [exc, msg])
    assert exc == "OverflowError"
    assert c.get_stored() == 0
    c.store_sum(U256_MAX - 1, 1)
    assert c.get_stored() == U256_MAX


def test_p21_arguments_not_range_checked(direct_deploy, observe):
    c = direct_deploy(contract("numbers.py"))
    assert observe("echo_u8_300", c.echo_u8(300)) == 300
    assert observe("echo_u8_minus5", c.echo_u8(-5)) == -5


# ---------------------------------------------------------------- P22 division
def test_p22_floor_division_and_modulo(direct_deploy, observe):
    c = direct_deploy(contract("numbers.py"))
    assert observe("div_floor", c.div_floor(-7, 2)) == -4
    assert observe("div_like_solidity", c.div_like_solidity(-7, 2)) == -3
    assert observe("mod_floor", c.mod_floor(-7, 2)) == 1
    assert c.div_like_solidity(7, -2) == -3 and c.div_like_solidity(-7, -2) == 3


@pytest.mark.xfail(strict=True, reason="negative control: Solidity's -7 / 2 == -3 written with Python's //")
def test_ctl_p22_floor_division_as_solidity(direct_deploy):
    c = direct_deploy(contract("numbers.py"))
    assert c.div_floor(-7, 2) == -3


def test_dm_p22_direct_returns_float(direct_deploy, observe):
    c = direct_deploy(contract("numbers.py"))
    v = c.div_true(7, 2)
    observe("value", v)
    assert isinstance(v, float)


# ---------------------------------------------------------------- P23 keccak
KECCAK_EMPTY = "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
SHA3_EMPTY = "a7ffc6f8bf1ed76651c14756a061d662f580ff4de43b49fa82d80a4b80f8434a"


def test_p23_keccak_is_not_sha3(direct_deploy, observe):
    c = direct_deploy(contract("numbers.py"))
    h = observe("hashes_empty", c.hashes(""))
    assert h["keccak256"] == KECCAK_EMPTY
    assert h["sha3_256"] == SHA3_EMPTY


@pytest.mark.xfail(strict=True, reason="negative control: hashlib.sha3_256 used as if it were Solidity's keccak256")
def test_ctl_p23_sha3_as_keccak(direct_deploy):
    c = direct_deploy(contract("numbers.py"))
    assert c.hashes("")["sha3_256"] == KECCAK_EMPTY


# ---------------------------------------------------------------- P10 events (field binding only)
def test_p10_indexed_fields_bind_in_sorted_order(direct_deploy, addrs, observe):
    c = direct_deploy(contract("env.py"))
    r = observe("event_fields", c.event_fields(addrs["alice"], addrs["bob"]))
    assert r["signature"] == "TransferUnsorted(from_,to)"
    assert r["to"] == addrs["bob"].as_hex  # passed second, declared first
    assert r["from_"] == addrs["alice"].as_hex


def test_dm_p10_direct_emit(direct_deploy, addrs, observe):
    c = direct_deploy(contract("env.py"))
    exc, msg = raised(c.send, addrs["bob"], 5)
    observe("send", [exc, (msg if exc else None)])
    observe("sends_after", c.get_sends())


# ---------------------------------------------------------------- P24-P25 time and randomness
def test_dm_p24_warp_does_not_move_time_time(direct_deploy, direct_vm, observe):
    c = direct_deploy(contract("env.py"))
    direct_vm.warp("2030-01-01T00:00:00Z")
    c.stamp()
    s = observe("stamps", c.stamps())
    assert s["unix"] == 1893456000
    assert s["time"] != s["unix"]


def test_dm_p25_direct_random_advances(direct_deploy, observe):
    c = direct_deploy(contract("env.py"))
    a, b = c.roll(), c.roll()
    observe("two_rolls", [a, b])
    assert a != b


# ---------------------------------------------------------------- P29-P30 web and LLM
LICENSE_URL = "https://raw.githubusercontent.com/genlayerlabs/genvm/387e1a66e920cb2dfadcdce40ab2d28da02efd1e/LICENSE"


def test_p29_web_fetch_in_strict_eq(direct_deploy, direct_vm, observe):
    import re
    direct_vm.mock_web(re.escape(LICENSE_URL), {"status": 200, "body": b"Business Source License 1.1\nmore\n"})
    c = direct_deploy(contract("oracle.py"), LICENSE_URL)
    c.refresh()
    assert observe("state", c.get_state())["first_line"] == "Business Source License 1.1"


def test_p30_llm_answer_parsed(direct_deploy, direct_vm, observe):
    direct_vm.mock_llm(r"17 \+ 25", "The answer is 42.")
    c = direct_deploy(contract("oracle.py"), LICENSE_URL)
    c.ask()
    assert observe("state", c.get_state())["answer"] == 42


def test_dm_p30_direct_mock_json_like_reply_becomes_int(direct_deploy, direct_vm, observe):
    direct_vm.mock_llm(r"17 \+ 25", "42")
    c = direct_deploy(contract("oracle.py"), LICENSE_URL)
    exc, msg = raised(c.ask)
    observe("ask", [exc, msg])
    assert exc == "TypeError"  # re.findall got an int: exec_prompt is typed str and returns str on GenVM


# ---------------------------------------------------------------- provenance
def test_sdk_files_are_the_pinned_std(direct_deploy, observe):
    """Record sha256 of every std file Direct Mode actually loaded (verify.py compares them with genvm v0.2.16)."""
    import hashlib
    import os
    import sys
    direct_deploy(contract("numbers.py"))
    std_root = os.path.dirname(os.path.dirname(sys.modules["genlayer"].__file__))
    files = {}
    for dp, _, fns in os.walk(std_root):
        for fn in fns:
            if fn.endswith(".py"):
                p = os.path.join(dp, fn)
                files[os.path.relpath(p, std_root)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    observe("std_dir", os.path.basename(std_root))
    observe("files", dict(sorted(files.items())))
    assert os.path.basename(std_root) == "11rhn002yfajawsz7fai6mykznbxkxs6l91iskj5cm82c92qhy3v"
