// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Base} from "./utils/Base.sol";
import {VerdictInbox} from "../src/VerdictInbox.sol";
import {VerdictEscrow} from "../src/VerdictEscrow.sol";

contract Reenter {
    VerdictEscrow public esc;
    uint256 public id;
    bytes32 public tx_;
    bool public tried;

    function arm(VerdictEscrow e, uint256 i, bytes32 t) external {
        esc = e;
        id = i;
        tx_ = t;
    }

    receive() external payable {
        if (!tried) {
            tried = true;
            try esc.settle(id, tx_) {} catch {}
        }
    }
}

contract VerdictEscrowTest is Base {
    VerdictInbox inbox;
    VerdictEscrow esc;

    uint256 constant K1 = 0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d;
    uint256 constant K2 = 0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a;
    uint256 constant K3 = 0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6;
    uint256 constant T0 = 1_800_000_000;
    uint64 constant DELAY = 600;
    uint64 constant WINDOW = 300;
    address constant GLC = 0x1234567890AbcdEF1234567890aBcdef12345678;

    address buyer = address(0xB0B);
    address payable seller = payable(address(0x5E11E2));
    uint256[3] keys;

    function setUp() public {
        vm.warp(T0);
        keys = [K1, K2, K3];
        for (uint256 i; i < 3; ++i) {
            for (uint256 j = i + 1; j < 3; ++j) {
                if (vm.addr(keys[j]) < vm.addr(keys[i])) (keys[i], keys[j]) = (keys[j], keys[i]);
            }
        }
        address[] memory rs = new address[](3);
        for (uint256 i; i < 3; ++i) {
            rs[i] = vm.addr(keys[i]);
        }
        inbox = new VerdictInbox(address(this), rs, 2, DELAY, WINDOW, 60);
        esc = new VerdictEscrow(inbox, 61999, GLC, "judge");
        vm.deal(buyer, 100 ether);
    }

    function _open(string memory caseId) internal returns (uint256 id) {
        vm.prank(buyer);
        id = esc.open{value: 1 ether}(caseId, seller, uint64(T0 + 7 days));
    }

    function _relay(bytes32 txId, uint256 glChain, address glc, string memory method, bytes memory result) internal {
        VerdictInbox.Verdict memory v = VerdictInbox.Verdict(glChain, glc, txId, method, keccak256(result), uint64(T0));
        bytes32 d = inbox.digest(v);
        bytes[] memory s = new bytes[](2);
        for (uint256 i; i < 2; ++i) {
            (uint8 pv, bytes32 r, bytes32 ss) = vm.sign(keys[i], d);
            s[i] = abi.encodePacked(r, ss, pv);
        }
        inbox.submit(v, result, s);
    }

    function _relay(bytes32 txId, bytes memory result) internal {
        _relay(txId, 61999, GLC, "judge", result);
    }

    function _final() internal {
        vm.warp(T0 + DELAY);
    }

    function test_approvedVerdictReleasesToSeller() public {
        uint256 id = _open("order-7");
        _relay(keccak256("t1"), "order-7:approved");
        _final();
        esc.settle(id, keccak256("t1"));
        assertEq(seller.balance, 1 ether, "seller paid");
        assertTrue(esc.orderOf(id).state == VerdictEscrow.State.Released, "released");
        assertEq(esc.orderOf(id).settledBy, keccak256("t1"), "settledBy");
    }

    function test_rejectedVerdictRefundsBuyer() public {
        uint256 id = _open("order-8");
        _relay(keccak256("t2"), "order-8:rejected");
        _final();
        esc.settle(id, keccak256("t2"));
        assertEq(buyer.balance, 100 ether, "buyer refunded");
        assertEq(seller.balance, 0, "seller unpaid");
    }

    function test_unrelayedVerdictRefused() public {
        uint256 id = _open("order-7");
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.VerdictNotFinal.selector, keccak256("t1")));
        esc.settle(id, keccak256("t1"));
    }

    function test_recordedButNotFinalRefused() public {
        uint256 id = _open("order-7");
        _relay(keccak256("t1"), "order-7:approved");
        vm.warp(T0 + DELAY - 1);
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.VerdictNotFinal.selector, keccak256("t1")));
        esc.settle(id, keccak256("t1"));
        assertEq(seller.balance, 0, "nothing paid");
    }

    function test_vetoedVerdictRefused() public {
        uint256 id = _open("order-7");
        _relay(keccak256("t1"), "order-7:approved");
        vm.prank(vm.addr(keys[2]));
        inbox.veto(keccak256("t1"), "appealed on GenLayer");
        _final();
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.VerdictNotFinal.selector, keccak256("t1")));
        esc.settle(id, keccak256("t1"));
    }

    function test_verdictForOtherCaseRefused() public {
        uint256 id = _open("order-7");
        _open("order-77");
        _relay(keccak256("t1"), "order-77:approved");
        _final();
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.UnrelatedVerdict.selector, keccak256("t1")));
        esc.settle(id, keccak256("t1"));
    }

    function test_wrongContractMethodOrNetworkRefused() public {
        uint256 id = _open("order-7");
        _relay(keccak256("a"), 61999, address(0xBAD), "judge", "order-7:approved");
        _relay(keccak256("b"), 61999, GLC, "judge_v2", "order-7:approved");
        _relay(keccak256("c"), 4221, GLC, "judge", "order-7:approved");
        _final();
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.WrongSource.selector, keccak256("a")));
        esc.settle(id, keccak256("a"));
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.WrongSource.selector, keccak256("b")));
        esc.settle(id, keccak256("b"));
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.WrongSource.selector, keccak256("c")));
        esc.settle(id, keccak256("c"));
    }

    function test_unclearResultRefused() public {
        uint256 id = _open("order-7");
        _relay(keccak256("t1"), "order-7:maybe");
        _final();
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.UnrelatedVerdict.selector, keccak256("t1")));
        esc.settle(id, keccak256("t1"));
    }

    function test_settleTwiceRefused() public {
        uint256 id = _open("order-7");
        _relay(keccak256("t1"), "order-7:approved");
        _final();
        esc.settle(id, keccak256("t1"));
        vm.expectRevert(abi.encodeWithSelector(VerdictEscrow.NotOpen.selector, id));
        esc.settle(id, keccak256("t1"));
    }

    function test_deadlineRefund() public {
        uint256 id = _open("order-7");
        vm.prank(buyer);
        vm.expectRevert(VerdictEscrow.TooEarly.selector);
        esc.refundAfterDeadline(id);
        vm.warp(T0 + 7 days);
        vm.prank(seller);
        vm.expectRevert(VerdictEscrow.NotBuyer.selector);
        esc.refundAfterDeadline(id);
        vm.prank(buyer);
        esc.refundAfterDeadline(id);
        assertEq(buyer.balance, 100 ether, "refunded");
    }

    function test_duplicateCaseRejected() public {
        _open("order-7");
        vm.prank(buyer);
        vm.expectRevert(VerdictEscrow.CaseTaken.selector);
        esc.open{value: 1 ether}("order-7", seller, uint64(T0 + 1 days));
    }

    function test_reentrantSellerCannotDoublePay() public {
        Reenter r = new Reenter();
        vm.prank(buyer);
        uint256 id = esc.open{value: 1 ether}("order-9", payable(address(r)), uint64(T0 + 1 days));
        vm.prank(buyer);
        esc.open{value: 1 ether}("order-10", payable(address(r)), uint64(T0 + 1 days));
        _relay(keccak256("t9"), "order-9:approved");
        _final();
        r.arm(esc, id, keccak256("t9"));
        esc.settle(id, keccak256("t9"));
        assertEq(address(r).balance, 1 ether, "paid once");
        assertTrue(r.tried(), "re-entry attempted");
        assertEq(address(esc).balance, 1 ether, "other order untouched");
    }
}
