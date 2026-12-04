// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {Base} from "./utils/Base.sol";
import {MockStable3009} from "../src/MockStable3009.sol";

/// The EIP-3009 behaviour x402's exact-EVM facilitator relies on: signature by `from`, validity
/// window, single-use nonce, and both call forms (v,r,s and bytes).
contract MockStable3009Test is Base {
    uint256 constant T0 = 1_800_000_000;
    uint256 constant KEY = 0xB0B;
    MockStable3009 tok;
    address from;
    address to = address(0xE5C);

    function setUp() public {
        vm.warp(T0);
        tok = new MockStable3009("Test Stable");
        from = vm.addr(KEY);
        tok.mint(from, 1_000_000);
    }

    function _sig(bytes32 typehash, uint256 key, address to_, uint256 value, uint256 va, uint256 vb, bytes32 nonce)
        internal
        view
        returns (uint8 v, bytes32 r, bytes32 s)
    {
        bytes32 d = keccak256(abi.encodePacked(
            "\x19\x01", tok.DOMAIN_SEPARATOR(), keccak256(abi.encode(typehash, vm.addr(key), to_, value, va, vb, nonce))
        ));
        return vm.sign(key, d);
    }

    function test_domain_separator_is_eip712() public view {
        bytes32 want = keccak256(abi.encode(
            keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
            keccak256("Test Stable"), keccak256("1"), block.chainid, address(tok)
        ));
        assertEq(tok.DOMAIN_SEPARATOR(), want, "domain");
    }

    function test_transfer_with_authorization_vrs_and_bytes() public {
        bytes32 th = tok.TRANSFER_WITH_AUTHORIZATION_TYPEHASH();
        (uint8 v, bytes32 r, bytes32 s) = _sig(th, KEY, to, 100, T0 - 1, T0 + 60, bytes32(uint256(1)));
        tok.transferWithAuthorization(from, to, 100, T0 - 1, T0 + 60, bytes32(uint256(1)), v, r, s);
        (v, r, s) = _sig(th, KEY, to, 50, T0 - 1, T0 + 60, bytes32(uint256(2)));
        tok.transferWithAuthorization(from, to, 50, T0 - 1, T0 + 60, bytes32(uint256(2)), abi.encodePacked(r, s, v));
        assertEq(tok.balanceOf(to), 150, "moved");
        assertTrue(tok.authorizationState(from, bytes32(uint256(1))), "nonce 1 used");
        assertTrue(tok.authorizationState(from, bytes32(uint256(2))), "nonce 2 used");
    }

    function test_nonce_is_single_use() public {
        bytes32 th = tok.TRANSFER_WITH_AUTHORIZATION_TYPEHASH();
        (uint8 v, bytes32 r, bytes32 s) = _sig(th, KEY, to, 100, T0 - 1, T0 + 60, bytes32(uint256(1)));
        tok.transferWithAuthorization(from, to, 100, T0 - 1, T0 + 60, bytes32(uint256(1)), v, r, s);
        vm.expectRevert(MockStable3009.AuthorizationUsedAlready.selector);
        tok.transferWithAuthorization(from, to, 100, T0 - 1, T0 + 60, bytes32(uint256(1)), v, r, s);
    }

    function test_validity_window() public {
        bytes32 th = tok.TRANSFER_WITH_AUTHORIZATION_TYPEHASH();
        (uint8 v, bytes32 r, bytes32 s) = _sig(th, KEY, to, 1, T0 + 10, T0 + 60, bytes32(uint256(3)));
        vm.expectRevert(MockStable3009.AuthorizationNotYetValid.selector);
        tok.transferWithAuthorization(from, to, 1, T0 + 10, T0 + 60, bytes32(uint256(3)), v, r, s);
        (v, r, s) = _sig(th, KEY, to, 1, T0 - 100, T0, bytes32(uint256(4)));
        vm.expectRevert(MockStable3009.AuthorizationExpired.selector);
        tok.transferWithAuthorization(from, to, 1, T0 - 100, T0, bytes32(uint256(4)), v, r, s);
    }

    function test_wrong_signer_or_tampered_value_refused() public {
        bytes32 th = tok.TRANSFER_WITH_AUTHORIZATION_TYPEHASH();
        (uint8 v, bytes32 r, bytes32 s) = _sig(th, 0xBAD, to, 1, T0 - 1, T0 + 60, bytes32(uint256(5)));
        vm.expectRevert(MockStable3009.InvalidSignature.selector);
        tok.transferWithAuthorization(from, to, 1, T0 - 1, T0 + 60, bytes32(uint256(5)), v, r, s);
        (v, r, s) = _sig(th, KEY, to, 1, T0 - 1, T0 + 60, bytes32(uint256(6)));
        vm.expectRevert(MockStable3009.InvalidSignature.selector);
        tok.transferWithAuthorization(from, to, 2, T0 - 1, T0 + 60, bytes32(uint256(6)), v, r, s);
    }

    function test_high_s_refused() public {
        bytes32 th = tok.TRANSFER_WITH_AUTHORIZATION_TYPEHASH();
        (uint8 v, bytes32 r, bytes32 s) = _sig(th, KEY, to, 1, T0 - 1, T0 + 60, bytes32(uint256(7)));
        uint256 n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
        bytes32 s2 = bytes32(n - uint256(s));
        uint8 v2 = v == 27 ? 28 : 27;
        vm.expectRevert(MockStable3009.InvalidSignature.selector);
        tok.transferWithAuthorization(from, to, 1, T0 - 1, T0 + 60, bytes32(uint256(7)), v2, r, s2);
    }

    function test_receive_with_authorization_needs_payee_as_caller() public {
        bytes32 th = tok.RECEIVE_WITH_AUTHORIZATION_TYPEHASH();
        (uint8 v, bytes32 r, bytes32 s) = _sig(th, KEY, to, 9, T0 - 1, T0 + 60, bytes32(uint256(8)));
        vm.expectRevert(MockStable3009.CallerMustBePayee.selector);
        tok.receiveWithAuthorization(from, to, 9, T0 - 1, T0 + 60, bytes32(uint256(8)), v, r, s);
        vm.prank(to);
        tok.receiveWithAuthorization(from, to, 9, T0 - 1, T0 + 60, bytes32(uint256(8)), v, r, s);
        assertEq(tok.balanceOf(to), 9, "received");
    }
}
