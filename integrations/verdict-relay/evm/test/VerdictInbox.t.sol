// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Base} from "./utils/Base.sol";
import {VerdictInbox} from "../src/VerdictInbox.sol";

contract VerdictInboxTest is Base {
    VerdictInbox inbox;

    // anvil's well-known dev keys 1..3 (public test keys, never used for real funds) plus an outsider
    uint256 constant K1 = 0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d;
    uint256 constant K2 = 0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a;
    uint256 constant K3 = 0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6;
    uint256 constant KX = 0xA11CE;

    uint64 constant DELAY = 600;
    uint64 constant WINDOW = 300;
    uint64 constant SKEW = 60;
    uint256 constant T0 = 1_800_000_000;

    bytes constant RESULT = "order-7:approved";
    address constant GLC = 0x1234567890AbcdEF1234567890aBcdef12345678;
    bytes32 constant TX = keccak256("gl-tx-1");

    uint256[] keys; // sorted by address

    function setUp() public {
        vm.warp(T0);
        keys = _sorted([K1, K2, K3]);
        address[] memory rs = new address[](3);
        for (uint256 i; i < 3; ++i) {
            rs[i] = vm.addr(keys[i]);
        }
        inbox = new VerdictInbox(address(this), rs, 2, DELAY, WINDOW, SKEW);
    }

    // ------------------------------------------------------------ helpers

    function _sorted(uint256[3] memory ks) internal pure returns (uint256[] memory out) {
        out = new uint256[](3);
        for (uint256 i; i < 3; ++i) {
            out[i] = ks[i];
        }
        for (uint256 i; i < 3; ++i) {
            for (uint256 j = i + 1; j < 3; ++j) {
                if (vm.addr(out[j]) < vm.addr(out[i])) (out[i], out[j]) = (out[j], out[i]);
            }
        }
    }

    function _v(bytes memory result, uint64 finalizedAt) internal pure returns (VerdictInbox.Verdict memory) {
        return VerdictInbox.Verdict(61999, GLC, TX, "judge", keccak256(result), finalizedAt);
    }

    function _sig(uint256 k, bytes32 d) internal pure returns (bytes memory) {
        (uint8 v, bytes32 r, bytes32 s) = vm.sign(k, d);
        return abi.encodePacked(r, s, v);
    }

    function _sigs(VerdictInbox.Verdict memory v, uint256 a, uint256 b) internal view returns (bytes[] memory s) {
        bytes32 d = inbox.digest(v);
        s = new bytes[](2);
        s[0] = _sig(keys[a], d);
        s[1] = _sig(keys[b], d);
    }

    function _record() internal returns (VerdictInbox.Verdict memory v) {
        v = _v(RESULT, uint64(T0 - 10));
        inbox.submit(v, RESULT, _sigs(v, 0, 1));
    }

    // ------------------------------------------------------------ EIP-712 encoding

    function test_digestMatchesManualEip712() public view {
        VerdictInbox.Verdict memory v = _v(RESULT, 123);
        bytes32 ds = keccak256(
            abi.encode(
                keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
                keccak256("VerdictInbox"),
                keccak256("1"),
                block.chainid,
                address(inbox)
            )
        );
        bytes32 sh = keccak256(
            abi.encode(
                keccak256(
                    "Verdict(uint256 glChainId,address glContract,bytes32 txId,string method,bytes32 resultHash,uint64 finalizedAt)"
                ),
                uint256(61999),
                GLC,
                TX,
                keccak256("judge"),
                keccak256(RESULT),
                uint64(123)
            )
        );
        assertEq(inbox.digest(v), keccak256(abi.encodePacked("\x19\x01", ds, sh)), "digest");
        assertEq(inbox.domainSeparator(), ds, "domain");
    }

    // ------------------------------------------------------------ signatures

    function test_recordsWithTwoOfThree() public {
        _record();
        VerdictInbox.Record memory r = inbox.recordOf(TX);
        assertTrue(r.status == VerdictInbox.Status.Recorded, "recorded");
        assertEq(r.signers, 2, "signers");
        assertEq(r.glContract, GLC, "contract");
        assertEq(r.methodHash, keccak256("judge"), "method");
    }

    function test_allThreeSignersAccepted() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes32 d = inbox.digest(v);
        bytes[] memory s = new bytes[](3);
        for (uint256 i; i < 3; ++i) {
            s[i] = _sig(keys[i], d);
        }
        inbox.submit(v, RESULT, s);
        assertEq(inbox.recordOf(TX).signers, 3, "3 signers");
    }

    function test_rejectsOutsiderSigner() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes32 d = inbox.digest(v);
        bytes[] memory s = new bytes[](2);
        (uint256 a, uint256 b) = vm.addr(KX) < vm.addr(keys[0]) ? (KX, keys[0]) : (keys[0], KX);
        s[0] = _sig(a, d);
        s[1] = _sig(b, d);
        uint256 idx = a == KX ? 0 : 1;
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.UnknownSigner.selector, idx, vm.addr(KX)));
        inbox.submit(v, RESULT, s);
    }

    function test_rejectsTamperedResultHash() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 0, 1);
        bytes memory forged = "order-7:rejected";
        v.resultHash = keccak256(forged); // relayers signed "approved"; recovered signers are random
        vm.expectRevert();
        inbox.submit(v, forged, s);
    }

    function test_rejectsResultBytesThatDoNotMatchHash() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 0, 1);
        vm.expectRevert(VerdictInbox.ResultHashMismatch.selector);
        inbox.submit(v, "order-7:rejected", s);
    }

    function test_rejectsBadLengthSignature() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 0, 1);
        s[1] = abi.encodePacked(bytes32(0), bytes32(0));
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.BadSignature.selector, 1));
        inbox.submit(v, RESULT, s);
    }

    function test_rejectsMalleableHighS() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes32 d = inbox.digest(v);
        (uint8 pv, bytes32 r, bytes32 ss) = vm.sign(keys[1], d);
        uint256 n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
        bytes[] memory s = new bytes[](2);
        s[0] = _sig(keys[0], d);
        s[1] = abi.encodePacked(r, bytes32(n - uint256(ss)), pv == 27 ? uint8(28) : uint8(27)); // same signer, flipped s
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.BadSignature.selector, 1));
        inbox.submit(v, RESULT, s);
    }

    function test_signatureForOtherEvmChainRejected() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 0, 1); // signed for this chain id
        vm.chainId(8453);
        vm.expectRevert();
        inbox.submit(v, RESULT, s);
    }

    function test_signatureForOtherInboxRejected() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 0, 1);
        VerdictInbox other = new VerdictInbox(address(this), inbox.relayers(), 2, DELAY, WINDOW, SKEW);
        vm.expectRevert();
        other.submit(v, RESULT, s);
    }

    // ------------------------------------------------------------ threshold

    function test_belowThresholdRejected() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = new bytes[](1);
        s[0] = _sig(keys[0], inbox.digest(v));
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.BelowThreshold.selector, 1, 2));
        inbox.submit(v, RESULT, s);
    }

    function test_duplicateSignerRejected() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes32 d = inbox.digest(v);
        bytes[] memory s = new bytes[](2);
        s[0] = _sig(keys[0], d);
        s[1] = _sig(keys[0], d);
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.SignersNotSorted.selector, 1));
        inbox.submit(v, RESULT, s);
    }

    function test_unsortedSignersRejected() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 1, 0);
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.SignersNotSorted.selector, 1));
        inbox.submit(v, RESULT, s);
    }

    function test_removedRelayerNoLongerCounts() public {
        address[] memory rs = new address[](3);
        rs[0] = vm.addr(keys[0]);
        rs[1] = vm.addr(keys[2]);
        rs[2] = vm.addr(KX);
        inbox.setRelayers(rs, 2);
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 0, 1); // keys[1] was removed
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.UnknownSigner.selector, 1, vm.addr(keys[1])));
        inbox.submit(v, RESULT, s);
    }

    function test_raisedThresholdApplies() public {
        inbox.setRelayers(inbox.relayers(), 3);
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes[] memory s = _sigs(v, 0, 1);
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.BelowThreshold.selector, 2, 3));
        inbox.submit(v, RESULT, s);
    }

    function test_configRequiresStrictMajority() public {
        address[] memory rs = inbox.relayers();
        vm.expectRevert(VerdictInbox.BadConfig.selector);
        inbox.setRelayers(rs, 1); // 1 of 3 is not a majority
        address[] memory four = new address[](4);
        for (uint256 i; i < 3; ++i) {
            four[i] = rs[i];
        }
        four[3] = vm.addr(KX);
        vm.expectRevert(VerdictInbox.BadConfig.selector);
        inbox.setRelayers(four, 2); // 2 of 4: two disjoint quorums could exist
        four[3] = rs[0];
        vm.expectRevert(VerdictInbox.BadConfig.selector);
        inbox.setRelayers(four, 3); // duplicate relayer
    }

    function test_onlyOwnerAdmin() public {
        address[] memory rs = inbox.relayers();
        vm.prank(vm.addr(KX));
        vm.expectRevert(VerdictInbox.NotOwner.selector);
        inbox.setRelayers(rs, 2);
        vm.prank(vm.addr(KX));
        vm.expectRevert(VerdictInbox.NotOwner.selector);
        inbox.setDelays(0, 0, 0);
    }

    // ------------------------------------------------------------ replay and conflicts

    function test_replaySameAttestationRejected() public {
        VerdictInbox.Verdict memory v = _record();
        bytes[] memory s = _sigs(v, 0, 1);
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.AlreadyRecorded.selector, TX));
        inbox.submit(v, RESULT, s);
        // a different quorum signing the same verdict is still a replay of the same fact
        bytes[] memory s2 = _sigs(v, 1, 2);
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.AlreadyRecorded.selector, TX));
        inbox.submit(v, RESULT, s2);
    }

    function test_equivocationFreezesRecord() public {
        _record();
        bytes memory other = "order-7:rejected";
        VerdictInbox.Verdict memory v2 = _v(other, uint64(T0 - 10));
        inbox.submit(v2, other, _sigs(v2, 1, 2));
        assertTrue(inbox.recordOf(TX).status == VerdictInbox.Status.Disputed, "disputed");
        vm.warp(T0 + DELAY + WINDOW + 1);
        assertTrue(!inbox.isFinal(TX), "frozen");
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.NotFinal.selector, TX));
        inbox.resultOf(TX);
    }

    function test_rejectedRecordCanNeverBeRewritten() public {
        _record();
        vm.prank(vm.addr(keys[2]));
        inbox.veto(TX, "result differs from my read");
        inbox.resolveDispute(TX, false);
        bytes memory other = "order-7:rejected";
        VerdictInbox.Verdict memory v2 = _v(other, uint64(T0 - 10));
        bytes[] memory s = _sigs(v2, 1, 2);
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.RecordClosed.selector, TX, VerdictInbox.Status.Rejected));
        inbox.submit(v2, other, s);
    }

    // ------------------------------------------------------------ delay and challenge window

    function test_notFinalBeforeConfirmationDelay() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        inbox.submit(v, RESULT, _sigs(v, 0, 1));
        vm.warp(T0 + WINDOW); // challenge window over, confirmation delay not
        assertTrue(!inbox.isFinal(TX), "not final yet");
        assertEq(inbox.secondsUntilFinal(TX), DELAY - WINDOW, "remaining");
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.NotFinal.selector, TX));
        inbox.resultOf(TX);
        vm.warp(T0 + DELAY - 1);
        assertTrue(!inbox.isFinal(TX), "one second early");
        vm.warp(T0 + DELAY);
        assertTrue(inbox.isFinal(TX), "final");
        assertEq(inbox.resultOf(TX), RESULT, "result");
    }

    function test_challengeWindowAppliesEvenToOldVerdicts() public {
        // A verdict finalized long ago and relayed now must still sit out the challenge window.
        vm.warp(T0 + 10 days);
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        inbox.submit(v, RESULT, _sigs(v, 0, 1));
        assertTrue(!inbox.isFinal(TX), "in challenge window");
        vm.warp(T0 + 10 days + WINDOW);
        assertTrue(inbox.isFinal(TX), "final");
    }

    function test_futureFinalizedAtRejected() public {
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0 + SKEW + 1));
        bytes[] memory s = _sigs(v, 0, 1);
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.FinalizedInFuture.selector, uint64(T0 + SKEW + 1), T0));
        inbox.submit(v, RESULT, s);
        v = _v(RESULT, uint64(T0 + SKEW)); // within the allowed clock skew
        inbox.submit(v, RESULT, _sigs(v, 0, 1));
    }

    function test_singleRelayerVetoInWindow() public {
        _record();
        vm.prank(vm.addr(keys[2])); // the relayer that did NOT sign
        inbox.veto(TX, "GenLayer shows this tx as appealed");
        vm.warp(T0 + DELAY + WINDOW + 1);
        assertTrue(!inbox.isFinal(TX), "vetoed");
        inbox.resolveDispute(TX, true); // owner upholds: window restarts
        assertTrue(!inbox.isFinal(TX), "window restarted");
        vm.warp(block.timestamp + WINDOW);
        assertTrue(inbox.isFinal(TX), "final after upheld");
    }

    function test_vetoAfterWindowOrByOutsiderRejected() public {
        _record();
        vm.prank(vm.addr(KX));
        vm.expectRevert(VerdictInbox.NotRelayer.selector);
        inbox.veto(TX, "x");
        vm.warp(T0 + WINDOW);
        vm.prank(vm.addr(keys[0]));
        vm.expectRevert(abi.encodeWithSelector(VerdictInbox.ChallengeWindowOver.selector, TX));
        inbox.veto(TX, "late");
    }

    function test_unknownTxIsNotFinal() public view {
        assertTrue(!inbox.isFinal(keccak256("nothing")), "unknown");
    }

    // ------------------------------------------------------------ fuzz

    /// Any subset of the relayer set records iff its size >= threshold.
    function testFuzz_thresholdBoundary(uint8 mask, uint8 k) public {
        mask = uint8(bound(mask, 1, 7));
        k = uint8(bound(k, 2, 3)); // strict majority of 3
        inbox.setRelayers(inbox.relayers(), k);
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0));
        bytes32 d = inbox.digest(v);
        uint256 n;
        for (uint256 i; i < 3; ++i) {
            if (mask & (1 << i) != 0) ++n;
        }
        bytes[] memory s = new bytes[](n);
        uint256 j;
        for (uint256 i; i < 3; ++i) {
            if (mask & (1 << i) != 0) s[j++] = _sig(keys[i], d);
        }
        if (n < k) {
            vm.expectRevert(abi.encodeWithSelector(VerdictInbox.BelowThreshold.selector, n, k));
            inbox.submit(v, RESULT, s);
        } else {
            inbox.submit(v, RESULT, s);
            assertEq(inbox.recordOf(TX).signers, n, "signers");
        }
    }

    /// isFinal flips exactly at max(finalizedAt + delay, recordedAt + window).
    function testFuzz_finalityBoundary(uint32 age, uint32 later) public {
        age = uint32(bound(age, 0, 3 days));
        VerdictInbox.Verdict memory v = _v(RESULT, uint64(T0 - age));
        inbox.submit(v, RESULT, _sigs(v, 0, 1));
        uint256 a = T0 - age + DELAY;
        uint256 b = T0 + WINDOW;
        uint256 t = a > b ? a : b;
        uint256 at = T0 + bound(later, 0, 2 days);
        vm.warp(at);
        assertTrue(inbox.isFinal(TX) == (at >= t), "boundary");
    }

    function bound(uint256 x, uint256 lo, uint256 hi) internal pure returns (uint256) {
        return lo + (x % (hi - lo + 1));
    }
}
