"""Known divergences between genlayer-test Direct Mode and GenVM, as failing tests.

Drop this file and reproducers/contracts/v03/ into a project that uses genlayer-test
0.30.x and run `pytest`. Every test asserts what GenVM did on studionet for the same
contract (transaction hash in the docstring). Each one FAILS under Direct Mode today; a
test starts passing when Direct Mode is brought in line with GenVM.

Only behaviours that docs/direct-runner.md does not state are here. The three documented
ones (validators do not run; unmocked requests raise; messages to an address are not
delivered) are listed in the README, not tested.

    GENVM_PREBUILT_DIR=<tree holding runner py-genlayer:1zr6nqk5...> pytest reproducers/test_known_divergences.py
"""
import os
import re
from pathlib import Path

import pytest

C = Path(__file__).parent / "contracts" / "v03"
URL = "https://raw.githubusercontent.com/genlayerlabs/genvm/abb71bf891695b737e6a4f5211f4740a3b25543d/LICENSE"
LICENSE = os.environ.get("DMF_LICENSE", "/tmp/r3ideas/genvm/LICENSE")


def mock_license(vm):
    vm.mock_web(re.escape(URL), {"status": 200, "body": open(LICENSE, "rb").read(), "method": "GET"})


def test_r01_failed_call_does_not_keep_storage(direct_vm, direct_deploy):
    """GenVM rolls the write back (tx 0x9698ced4...0558, dump '0')."""
    c = direct_deploy(str(C / "R01.py"))
    with direct_vm.expect_revert("no"):
        c.f()
    assert c.dump() == "0"


def test_r02_sys_exit_zero_is_a_clean_return(direct_vm, direct_deploy):
    """GenVM returns null (tx 0x8c345201...2625); Direct raises SystemExit."""
    c = direct_deploy(str(C / "R02.py"))
    try:
        result = c.f()
    except SystemExit:
        pytest.fail("Direct Mode raised SystemExit; GenVM returned null")
    assert result is None


def test_r03_unencodable_return_fails(direct_vm, direct_deploy):
    """GenVM fails with exit_code 1 when the return value is a float (tx 0xcb7ce6b2...9690)."""
    c = direct_deploy(str(C / "R03.py"))
    with pytest.raises(Exception):
        c.f()


def test_r04_tuple_return_arrives_as_list(direct_vm, direct_deploy):
    """GenVM returns [1, 2] (tx 0xb68b99bd...418f)."""
    c = direct_deploy(str(C / "R04.py"))
    assert c.f() == [1, 2]


def test_r05_default_recursion_limit(direct_vm, direct_deploy):
    """Recursion 5000 deep fails in GenVM (tx 0x615e028c...d5fd). In Direct the limit is
    100000 because py_ecc/__init__.py raises it for the whole test process."""
    c = direct_deploy(str(C / "R05.py"))
    with pytest.raises(Exception):
        c.f()


def test_r06_str_hash_is_fixed(direct_vm, direct_deploy):
    """GenVM: hash('a') == 1044374687 (tx 0xb9ba106b...0f07). Host CPython randomises it per process."""
    c = direct_deploy(str(C / "R06.py"))
    assert c.f() == 1044374687


def test_r07_time_time_follows_warp(direct_vm, direct_deploy):
    """GenVM: time.time() agrees with datetime.now() (tx 0x1eab7a7a...7bba)."""
    direct_vm.warp("2024-06-15T12:00:00Z")
    c = direct_deploy(str(C / "R07.py"))
    assert c.f() is True


def test_r08_undecorated_method_is_not_callable(direct_vm, direct_deploy):
    """GenVM refuses the call (tx 0xbfb48767...ef7b)."""
    c = direct_deploy(str(C / "R08.py"))
    with pytest.raises(Exception):
        c.f()


def test_r09_value_to_non_payable_is_refused(direct_vm, direct_deploy):
    """GenVM refuses value sent to a non-payable write (tx 0xe482a547...db58)."""
    c = direct_deploy(str(C / "R09.py"))
    direct_vm.deal(direct_vm.sender, 10)
    direct_vm.value = 1
    try:
        with pytest.raises(Exception):
            c.f()
    finally:
        direct_vm.value = 0


def test_r10_view_does_not_change_state(direct_vm, direct_deploy):
    """A read of the view leaves storage at '0' in GenVM (contract 0x47ad7A1B...622f)."""
    c = direct_deploy(str(C / "R10.py"))
    c.f()
    assert c.dump() == "0"


def test_r12_web_response_has_headers(direct_vm, direct_deploy):
    """GenVM's response for the pinned file had 23 headers (tx 0xd92b3f50...f2f4)."""
    mock_license(direct_vm)
    c = direct_deploy(str(C / "R12.py"))
    assert c.f() > 0


def test_r13_render_is_not_the_raw_body(direct_vm, direct_deploy):
    """GenVM's render(mode='text') of the pinned file hashes to 96963b97... (tx 0xc86b0283...8f3d)."""
    mock_license(direct_vm)
    c = direct_deploy(str(C / "R13.py"))
    assert c.f().startswith("96963b97380f5181")


def test_r14_nondet_call_outside_nondet_block_fails(direct_vm, direct_deploy):
    """GenVM fails a web request made in deterministic code (tx 0xfdae31c5...efc0)."""
    mock_license(direct_vm)
    c = direct_deploy(str(C / "R14.py"))
    with pytest.raises(Exception):
        c.f()


def test_r16_llm_reply_stays_a_string(direct_vm, direct_deploy):
    """GenVM's exec_prompt returns str (tx 0xa2248f04...c003); the Direct mock json-parses '7' to int."""
    direct_vm.mock_llm(r".*", "7")
    c = direct_deploy(str(C / "R16.py"))
    assert c.f() == "str"


def test_r18_unencodable_leader_result_fails(direct_vm, direct_deploy):
    """GenVM fails when the leader returns a float (tx 0xc3ef2f5d...e79e)."""
    c = direct_deploy(str(C / "R18.py"))
    with pytest.raises(Exception):
        c.f()


def test_r19_storage_is_read_only_in_nondet(direct_vm, direct_deploy):
    """GenVM fails a storage write inside run_nondet and keeps storage '0' (tx 0xcb6e6b6b...bc06)."""
    c = direct_deploy(str(C / "R19.py"))
    with pytest.raises(Exception):
        c.f()
    assert c.dump() == "0"


def test_r20_platform_is_wasi(direct_vm, direct_deploy):
    """GenVM: sys.platform == 'wasi' (tx 0xa60c6cf2...4637)."""
    c = direct_deploy(str(C / "R20.py"))
    assert c.f() == "wasi"


def test_r21_malformed_runner_header_is_rejected(direct_vm, direct_deploy):
    """GenVM rejects a second comment line under the Depends header (tx 0x4df566ba...dcc8)."""
    with pytest.raises(Exception):
        direct_deploy(str(C / "R21.py"))
