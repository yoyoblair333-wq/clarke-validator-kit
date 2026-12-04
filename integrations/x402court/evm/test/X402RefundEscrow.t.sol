// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Base} from "./utils/Base.sol";
import {VerdictInbox} from "../src/VerdictInbox.sol";
import {MockStable3009} from "../src/MockStable3009.sol";
import {X402RefundEscrow, IERC3009} from "../src/X402RefundEscrow.sol";

/// Escrow + token + reused VerdictInbox. No forge-std: Base.sol (copied from verdict-relay) is a
/// 20-line cheatcode interface.
contract X402RefundEscrowTest is Base {
    uint256 constant T0 = 1_800_000_000;
    uint64 constant DISPUTE = 600;
    uint64 constant VERDICT = 3600;
    uint64 constant GRACE = 300;
    uint64 constant DELAY = 120;
    uint64 constant WINDOW = 60;
    uint256 constant PRICE = 250_000; // 0.25 test units at 6 decimals
    address constant GLC = address(0xC0C0);
    uint256 constant BUYER_KEY = 0xB0B;
    uint256 constant OTHER_KEY = 0xBAD;
    uint256 constant K1 = 0xA11;
    uint256 constant K2 = 0xA12;
    uint256 constant K3 = 0xA13;
    bytes32 constant SPEC = 0xd4f02eaafd1a9e9de7d10972ca8e47fa7a985825c3c9c1e249c72683cb3e4f19; // sha256("spec")
    bytes32 constant RQ = 0x1f58b9145b24d108d7ac38887338b3ea3229833b9c1e418250343f907bfd1047; // sha256("request")
    bytes32 constant RS = 0xa9f4b3d22a523fdada41c85c175425bcd15b32b4cd0f54d9433accd52d7195a1; // sha256("response")

    MockStable3009 tok;
    VerdictInbox inbox;
    X402RefundEscrow esc;
    address seller = address(0x5E11E2);
    address buyer;
    uint256[3] keys;

    function setUp() public {
        vm.warp(T0);
        buyer = vm.addr(BUYER_KEY);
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
        tok = new MockStable3009("Test Stable");
        inbox = new VerdictInbox(address(this), rs, 2, DELAY, WINDOW, 60);
        esc = new X402RefundEscrow(IERC3009(address(tok)), seller, PRICE, SPEC, DISPUTE, VERDICT, GRACE, inbox, 61999, GLC, "judge");
        tok.mint(buyer, 100 * PRICE);
    }

    // ---------------------------------------------------------------- helpers

    function _auth(uint256 key, address to, uint256 value, bytes32 nonce)
        internal
        view
        returns (X402RefundEscrow.Authorization memory a, bytes memory sig)
    {
        a = X402RefundEscrow.Authorization(vm.addr(key), to, value, T0 - 1, T0 + 60, nonce);
        bytes32 d = keccak256(abi.encodePacked(
            "\x19\x01",
            tok.DOMAIN_SEPARATOR(),
            keccak256(abi.encode(tok.TRANSFER_WITH_AUTHORIZATION_TYPEHASH(), a.from, a.to, a.value, a.validAfter, a.validBefore, a.nonce))
        ));
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(key, d);
        sig = abi.encodePacked(r, s, v);
    }

    /// What an x402 facilitator does on settle: transferWithAuthorization on the token.
    function _settleX402(X402RefundEscrow.Authorization memory a, bytes memory sig) internal {
        tok.transferWithAuthorization(a.from, a.to, a.value, a.validAfter, a.validBefore, a.nonce, sig);
    }

    function _paid(bytes32 nonce) internal returns (bytes32 id, X402RefundEscrow.Authorization memory a, bytes memory sig) {
        (a, sig) = _auth(BUYER_KEY, address(esc), PRICE, nonce);
        _settleX402(a, sig);
        vm.prank(seller);
        id = esc.bind(a, sig, RQ, RS);
    }

    function _relay(bytes32 txId, address glc, bytes memory result) internal {
        VerdictInbox.Verdict memory v = VerdictInbox.Verdict(61999, glc, txId, "judge", keccak256(result), uint64(block.timestamp));
        bytes32 d = inbox.digest(v);
        bytes[] memory s = new bytes[](2);
        for (uint256 i; i < 2; ++i) {
            (uint8 pv, bytes32 r, bytes32 ss) = vm.sign(keys[i], d);
            s[i] = abi.encodePacked(r, ss, pv);
        }
        inbox.submit(v, result, s);
    }

    function _disputed(bytes32 nonce) internal returns (bytes32 id) {
        (id,,) = _paid(nonce);
        vm.prank(buyer);
        esc.dispute(id);
    }

    function _verdict(bytes32 id, string memory word) internal view returns (bytes memory) {
        return abi.encodePacked(esc.claimTextOf(id), ":", word);
    }

    // ---------------------------------------------------------------- claim identity

    function test_claim_id_matches_python_vector() public pure {
        // python: sha256(bytes.fromhex("11"*32) + sha256(b"request") + sha256(b"response") + sha256(b"spec"))
        bytes32 got = sha256(abi.encodePacked(bytes32(0x1111111111111111111111111111111111111111111111111111111111111111), RQ, RS, SPEC));
        assertEq(got, 0x7f53b8c5629b1abfc81868fae5382734303cb46455347b24acf564ebe759182c, "sha256 claim id vector");
    }

    function test_claim_text_is_lowercase_hex_of_claim_id() public {
        (bytes32 id,,) = _paid(bytes32(uint256(1)));
        bytes memory t = bytes(esc.claimTextOf(id));
        assertEq(t.length, 64, "64 hex chars");
        bytes32 c = esc.claimIdOf(id);
        assertEq(c, sha256(abi.encodePacked(id, RQ, RS, SPEC)), "claim id formula");
        for (uint256 i; i < 32; ++i) {
            uint8 hi = uint8(c[i]) >> 4;
            uint8 lo = uint8(c[i]) & 15;
            assertEq(uint8(t[2 * i]), hi < 10 ? 48 + hi : 87 + hi, "hi nibble");
            assertEq(uint8(t[2 * i + 1]), lo < 10 ? 48 + lo : 87 + lo, "lo nibble");
        }
    }

    // ---------------------------------------------------------------- binding

    function test_bind_records_payment() public {
        (bytes32 id, X402RefundEscrow.Authorization memory a,) = _paid(bytes32(uint256(1)));
        X402RefundEscrow.Payment memory p = esc.paymentOf(id);
        assertTrue(p.state == X402RefundEscrow.State.Held, "held");
        assertEq(p.buyer, buyer, "buyer from signature");
        assertEq(p.amount, PRICE, "amount");
        assertEq(uint256(p.disputeDeadline), T0 + DISPUTE, "deadline");
        assertEq(id, esc.paymentIdOf(a.from, a.nonce), "payment id");
        assertEq(esc.totalHeld(), PRICE, "held total");
        assertEq(tok.balanceOf(address(esc)), PRICE, "escrow holds the tokens");
    }

    function test_bind_only_seller() public {
        (X402RefundEscrow.Authorization memory a, bytes memory sig) = _auth(BUYER_KEY, address(esc), PRICE, bytes32(uint256(1)));
        _settleX402(a, sig);
        vm.expectRevert(X402RefundEscrow.NotSeller.selector);
        esc.bind(a, sig, RQ, RS);
    }

    function test_bind_refuses_payment_to_someone_else() public {
        (X402RefundEscrow.Authorization memory a, bytes memory sig) = _auth(BUYER_KEY, seller, PRICE, bytes32(uint256(1)));
        _settleX402(a, sig);
        vm.prank(seller);
        vm.expectRevert(X402RefundEscrow.WrongPayee.selector);
        esc.bind(a, sig, RQ, RS);
    }

    function test_bind_refuses_wrong_amount() public {
        (X402RefundEscrow.Authorization memory a, bytes memory sig) = _auth(BUYER_KEY, address(esc), PRICE - 1, bytes32(uint256(1)));
        _settleX402(a, sig);
        vm.prank(seller);
        vm.expectRevert(X402RefundEscrow.WrongAmount.selector);
        esc.bind(a, sig, RQ, RS);
    }

    function test_bind_refuses_forged_buyer() public {
        (X402RefundEscrow.Authorization memory a, bytes memory sig) = _auth(BUYER_KEY, address(esc), PRICE, bytes32(uint256(1)));
        _settleX402(a, sig);
        a.from = vm.addr(OTHER_KEY); // seller tries to attribute the payment to someone else
        vm.prank(seller);
        vm.expectRevert(X402RefundEscrow.BadSignature.selector);
        esc.bind(a, sig, RQ, RS);
    }

    function test_bind_refuses_unsettled_authorization() public {
        (X402RefundEscrow.Authorization memory a, bytes memory sig) = _auth(BUYER_KEY, address(esc), PRICE, bytes32(uint256(1)));
        vm.prank(seller);
        vm.expectRevert(X402RefundEscrow.AuthorizationNotUsed.selector);
        esc.bind(a, sig, RQ, RS);
    }

    function test_bind_twice_refused() public {
        (bytes32 id, X402RefundEscrow.Authorization memory a, bytes memory sig) = _paid(bytes32(uint256(1)));
        vm.prank(seller);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.AlreadyBound.selector, id));
        esc.bind(a, sig, RQ, RS);
    }

    function test_bind_refuses_when_tokens_never_arrived() public {
        // Same nonce, two authorizations: the one actually executed paid someone else.
        (X402RefundEscrow.Authorization memory a, bytes memory sig) = _auth(BUYER_KEY, address(esc), PRICE, bytes32(uint256(7)));
        (X402RefundEscrow.Authorization memory b, bytes memory sigB) = _auth(BUYER_KEY, address(0xD00D), PRICE, bytes32(uint256(7)));
        _settleX402(b, sigB);
        vm.prank(seller);
        vm.expectRevert(X402RefundEscrow.Insolvent.selector);
        esc.bind(a, sig, RQ, RS);
    }

    // ---------------------------------------------------------------- no dispute

    function test_release_after_window_pays_seller() public {
        (bytes32 id,,) = _paid(bytes32(uint256(1)));
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.DisputeWindowOpen.selector, id));
        esc.release(id);
        vm.warp(T0 + DISPUTE);
        esc.release(id);
        assertEq(tok.balanceOf(seller), PRICE, "seller paid");
        assertEq(esc.totalHeld(), 0, "nothing held");
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.WrongState.selector, id, X402RefundEscrow.State.Released));
        esc.release(id);
    }

    function test_dispute_only_buyer_and_only_in_window() public {
        (bytes32 id,,) = _paid(bytes32(uint256(1)));
        vm.prank(seller);
        vm.expectRevert(X402RefundEscrow.NotBuyer.selector);
        esc.dispute(id);
        vm.warp(T0 + DISPUTE);
        vm.prank(buyer);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.DisputeWindowOver.selector, id));
        esc.dispute(id);
    }

    function test_disputed_payment_cannot_be_released_by_clock() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        vm.warp(T0 + DISPUTE + 1);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.WrongState.selector, id, X402RefundEscrow.State.Disputed));
        esc.release(id);
    }

    // ---------------------------------------------------------------- verdicts

    function test_refund_verdict_pays_buyer() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        uint256 before = tok.balanceOf(buyer);
        _relay(bytes32(uint256(0xAA)), GLC, _verdict(id, "refund"));
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.VerdictNotFinal.selector, bytes32(uint256(0xAA))));
        esc.settle(id, bytes32(uint256(0xAA)));
        vm.warp(block.timestamp + DELAY);
        esc.settle(id, bytes32(uint256(0xAA)));
        assertEq(tok.balanceOf(buyer) - before, PRICE, "buyer refunded");
        assertTrue(esc.paymentOf(id).state == X402RefundEscrow.State.Refunded, "refunded");
        assertEq(esc.paymentOf(id).settledBy, bytes32(uint256(0xAA)), "settled by verdict");
    }

    function test_release_verdict_pays_seller() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        _relay(bytes32(uint256(0xAB)), GLC, _verdict(id, "release"));
        vm.warp(block.timestamp + DELAY);
        esc.settle(id, bytes32(uint256(0xAB)));
        assertEq(tok.balanceOf(seller), PRICE, "seller paid");
    }

    function test_settle_before_any_verdict_refused() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.VerdictNotFinal.selector, bytes32(uint256(0xAC))));
        esc.settle(id, bytes32(uint256(0xAC)));
    }

    function test_verdict_from_another_contract_refused() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        _relay(bytes32(uint256(0xAD)), address(0xBEEF), _verdict(id, "refund"));
        vm.warp(block.timestamp + DELAY);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.WrongSource.selector, bytes32(uint256(0xAD))));
        esc.settle(id, bytes32(uint256(0xAD)));
    }

    function test_verdict_about_other_bytes_refused() public {
        // A buyer who files the court case with a fabricated response gets a verdict for a different claim id.
        bytes32 id = _disputed(bytes32(uint256(1)));
        bytes32 fake = sha256(abi.encodePacked(id, RQ, sha256("a response the seller never sent"), SPEC));
        _relay(bytes32(uint256(0xAE)), GLC, abi.encodePacked(_hexOf(fake), ":refund"));
        vm.warp(block.timestamp + DELAY);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.UnrelatedVerdict.selector, bytes32(uint256(0xAE))));
        esc.settle(id, bytes32(uint256(0xAE)));
    }

    function test_unclear_verdict_does_not_settle() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        _relay(bytes32(uint256(0xAF)), GLC, _verdict(id, "unclear"));
        vm.warp(block.timestamp + DELAY);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.UnrelatedVerdict.selector, bytes32(uint256(0xAF))));
        esc.settle(id, bytes32(uint256(0xAF)));
    }

    function test_one_verdict_settles_one_payment() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        bytes32 id2 = _disputed(bytes32(uint256(2)));
        _relay(bytes32(uint256(0xB0)), GLC, _verdict(id, "refund"));
        vm.warp(block.timestamp + DELAY);
        esc.settle(id, bytes32(uint256(0xB0)));
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.VerdictUsed.selector, bytes32(uint256(0xB0))));
        esc.settle(id2, bytes32(uint256(0xB0)));
    }

    function test_vetoed_verdict_refused() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        _relay(bytes32(uint256(0xB1)), GLC, _verdict(id, "release"));
        vm.prank(vm.addr(keys[2]));
        inbox.veto(bytes32(uint256(0xB1)), "my read of GenLayer differs");
        vm.warp(block.timestamp + DELAY);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.VerdictNotFinal.selector, bytes32(uint256(0xB1))));
        esc.settle(id, bytes32(uint256(0xB1)));
    }

    function test_no_verdict_by_deadline_refunds_buyer() public {
        bytes32 id = _disputed(bytes32(uint256(1)));
        vm.expectRevert(X402RefundEscrow.TooEarly.selector);
        esc.refundAfterVerdictDeadline(id);
        vm.warp(T0 + VERDICT);
        uint256 before = tok.balanceOf(buyer);
        esc.refundAfterVerdictDeadline(id);
        assertEq(tok.balanceOf(buyer) - before, PRICE, "buyer refunded");
    }

    // ---------------------------------------------------------------- never bound

    function test_unbound_payment_reclaimed_by_payer_after_grace() public {
        (X402RefundEscrow.Authorization memory a, bytes memory sig) = _auth(BUYER_KEY, address(esc), PRICE, bytes32(uint256(9)));
        _settleX402(a, sig);
        vm.prank(buyer);
        vm.expectRevert(X402RefundEscrow.TooEarly.selector);
        esc.reclaimUnbound(a, sig);
        vm.warp(a.validBefore + GRACE);
        vm.expectRevert(X402RefundEscrow.NotBuyer.selector);
        esc.reclaimUnbound(a, sig);
        uint256 before = tok.balanceOf(buyer);
        vm.prank(buyer);
        esc.reclaimUnbound(a, sig);
        assertEq(tok.balanceOf(buyer) - before, PRICE, "payer reclaimed");
        bytes32 id = esc.paymentIdOf(a.from, a.nonce);
        vm.prank(seller);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.AlreadyBound.selector, id));
        esc.bind(a, sig, RQ, RS);
    }

    function test_reclaim_cannot_take_a_bound_payment() public {
        (bytes32 id, X402RefundEscrow.Authorization memory a, bytes memory sig) = _paid(bytes32(uint256(1)));
        vm.warp(a.validBefore + GRACE);
        vm.prank(buyer);
        vm.expectRevert(abi.encodeWithSelector(X402RefundEscrow.AlreadyBound.selector, id));
        esc.reclaimUnbound(a, sig);
    }

    // ---------------------------------------------------------------- accounting

    /// Fuzz: whatever mix of release, refund verdict, release verdict and deadline refund, the
    /// escrow's balance always equals what it still holds, and every unit goes to buyer or seller.
    function testFuzz_accounting(uint8 n, uint256 seed) public {
        n = uint8(bound(n, 1, 12));
        bytes32[] memory ids = new bytes32[](n);
        for (uint256 i; i < n; ++i) {
            (ids[i],,) = _paid(bytes32(i + 1));
        }
        uint256 buyerStart = tok.balanceOf(buyer);
        uint256 toSeller;
        uint256 toBuyer;
        for (uint256 i; i < n; ++i) {
            uint256 kind = uint256(keccak256(abi.encode(seed, i))) % 4;
            if (kind == 0) {
                continue; // stays held
            }
            vm.prank(buyer);
            esc.dispute(ids[i]);
            if (kind == 3) continue; // disputed, settled below by deadline
            bytes32 tx_ = bytes32(0x100 + i);
            _relay(tx_, GLC, _verdict(ids[i], kind == 1 ? "refund" : "release"));
        }
        vm.warp(T0 + VERDICT);
        for (uint256 i; i < n; ++i) {
            X402RefundEscrow.State s = esc.paymentOf(ids[i]).state;
            uint256 kind = uint256(keccak256(abi.encode(seed, i))) % 4;
            if (s == X402RefundEscrow.State.Held) {
                esc.release(ids[i]);
                toSeller += PRICE;
            } else if (kind == 3) {
                esc.refundAfterVerdictDeadline(ids[i]);
                toBuyer += PRICE;
            } else {
                esc.settle(ids[i], bytes32(0x100 + i));
                if (kind == 1) toBuyer += PRICE;
                else toSeller += PRICE;
            }
            assertEq(tok.balanceOf(address(esc)), esc.totalHeld(), "balance == held");
        }
        assertEq(esc.totalHeld(), 0, "all settled");
        assertEq(tok.balanceOf(seller), toSeller, "seller total");
        assertEq(tok.balanceOf(buyer) - buyerStart, toBuyer, "buyer total");
        assertEq(toSeller + toBuyer, uint256(n) * PRICE, "conservation");
    }

    function bound(uint256 x, uint256 lo, uint256 hi) internal pure returns (uint256) {
        return lo + (x % (hi - lo + 1));
    }

    function _hexOf(bytes32 b) internal pure returns (bytes memory out) {
        bytes memory al = "0123456789abcdef";
        out = new bytes(64);
        for (uint256 i; i < 32; ++i) {
            out[2 * i] = al[uint8(b[i]) >> 4];
            out[2 * i + 1] = al[uint8(b[i]) & 15];
        }
    }
}
