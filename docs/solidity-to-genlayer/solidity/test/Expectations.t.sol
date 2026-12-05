// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {StorageBasics} from "../StorageBasics.sol";
import {Dispatch} from "../Dispatch.sol";
import {Errors} from "../Errors.sol";
import {Numbers} from "../Numbers.sol";
import {Callee, Caller, ICallee} from "../Calls.sol";
import {RegistryV1, RegistryV2, Proxy} from "../Upgradable.sol";

// Executes the Solidity side of the guide, so each "a Solidity developer expects" line is observed, not assumed.
// Plain contracts, no libraries: a test passes when it does not revert.
contract Expectations {
    StorageBasics sb;
    Dispatch d;
    Errors e;
    Numbers n;

    function setUp() public {
        sb = new StorageBasics();
        d = new Dispatch(30);
        e = new Errors();
        n = new Numbers();
    }

    function test_p01_defaults_and_auto_getter() public view {
        require(sb.count() == 0 && !sb.paused() && bytes(sb.label()).length == 0);
    }

    function test_p02_missing_key_reads_zero() public view {
        require(sb.balanceOf(address(0xBEEF)) == 0);
    }

    function test_p03_delete_missing_key_is_a_no_op() public {
        sb.close(address(0xBEEF));
    }

    function test_p04_nested_mapping_first_write() public {
        sb.approve(address(0xBEEF), 5);
        require(sb.allowances(address(this), address(0xBEEF)) == 5);
    }

    function test_p05_pop_on_empty_reverts() public {
        (bool ok, ) = address(sb).call(abi.encodeWithSignature("pop()"));
        require(!ok);
    }

    function test_p06_storage_reference_and_memory_copy() public {
        sb.addProposal("a");
        sb.vote(0);
        require(sb.voteOnCopy(0) == 2);
        (, uint256 votes) = sb.proposals(0);
        require(votes == 1);
    }

    function test_p08_constant_guard() public {
        (bool ok, ) = address(sb).call(abi.encodeWithSignature("setFee(uint256)", 501));
        require(!ok);
    }

    function test_p14_require_message_reaches_caller() public {
        try e.withdraw(1000) {
            revert("should have reverted");
        } catch Error(string memory reason) {
            require(keccak256(bytes(reason)) == keccak256("insufficient balance"));
        }
    }

    function test_p15_revert_discards_writes() public {
        (bool ok, ) = address(e).call(abi.encodeWithSignature("writeThenRevert()"));
        require(!ok && e.balanceLeft() == 100);
    }

    function test_p16_try_catch_undoes_the_callee_writes() public {
        e.writeThenCatch();
        require(e.balanceLeft() == 100); // risky() set it to 1, then was rolled back
        require(keccak256(bytes(e.audit(0))) == keccak256("caught"));
    }

    function test_p19_value_to_non_payable_reverts() public {
        (bool ok, ) = address(d).call{value: 1}(abi.encodeWithSignature("register()"));
        require(!ok);
        d.deposit{value: 7}();
        require(d.contractBalance() == 7);
    }

    function test_p21_checked_overflow_wrapping_and_abi_range() public {
        (bool ok, ) = address(n).call(abi.encodeWithSignature("addChecked(uint256,uint256)", type(uint256).max, 1));
        require(!ok);
        require(n.addWrapping(type(uint256).max, 1) == 0);
        (bool ok2, ) = address(n).call(abi.encodeWithSignature("echoU8(uint8)", uint256(300)));
        require(!ok2);
    }

    function test_p22_division_rounds_toward_zero() public view {
        require(n.div(-7, 2) == -3);
        require(n.mod(-7, 2) == -1);
    }

    function test_p23_keccak_of_empty_string() public view {
        require(n.hash("") == 0xc5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470);
    }

    function test_p12_p27_calls_are_synchronous() public {
        Callee c = new Callee();
        Caller k = new Caller(ICallee(address(c)));
        k.poke(false); // its own require checks after == before + 1
        require(c.hits() == 1 && c.lastSender() == address(k));
        (bool ok, ) = address(k).call(abi.encodeWithSignature("poke(bool)", true));
        require(!ok); // the callee's revert reverts the caller
    }

    function test_p28_proxy_keeps_storage_across_upgrade() public {
        RegistryV1 v1 = new RegistryV1();
        Proxy p = new Proxy(address(v1));
        RegistryV1(address(p)).setNote("hello");
        p.upgradeTo(address(new RegistryV2()));
        require(keccak256(bytes(RegistryV2(address(p)).version())) == keccak256("v2"));
        require(keccak256(bytes(RegistryV2(address(p)).note())) == keccak256("hello"));
    }
}
