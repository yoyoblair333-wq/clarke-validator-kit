// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {ValidationRegistry} from "../src/ValidationRegistry.sol";
import {MockIdentityRegistry} from "../src/MockIdentityRegistry.sol";

/// Minimal cheatcode interface (no forge-std dependency).
interface Vm {
    function prank(address) external;
    function expectRevert(bytes calldata) external;
}

/// The relayer's encoding against Solidity's own. VECTOR is the exact calldata that
/// relayer/abienc.py produces for the arguments below; tests/test_abi.py reads this file and
/// checks that Python produces the same bytes. Here, Solidity's abi.encodeCall must produce the
/// same bytes, and the registry must accept them from the validator and nobody else.
contract ValidationRegistryTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    ValidationRegistry reg;
    MockIdentityRegistry idr;
    address constant VALIDATOR = 0x70997970C51812dc3A010C7d01b50e0d17dc79C8;
    address constant OWNER = 0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC;
    bytes32 constant RH = 0x50590b2caec41fea3bda17de88150220f42b442406a0b08075805e6c4a49b74d;
    bytes32 constant RESP_HASH = 0x2505269ec8cf2d823ce483cd268ae4a30c250f53a0b810ec765d292a3e0b0eca;
    string constant URI = "genlayer://studionet/0x00000000000000000000000000000000000000e8/get_evidence/0x50590b2caec41fea3bda17de88150220f42b442406a0b08075805e6c4a49b74d";
    string constant TAG = "gl:summarize";
    bytes constant VECTOR = hex"3d659a9650590b2caec41fea3bda17de88150220f42b442406a0b08075805e6c4a49b74d000000000000000000000000000000000000000000000000000000000000006400000000000000000000000000000000000000000000000000000000000000a02505269ec8cf2d823ce483cd268ae4a30c250f53a0b810ec765d292a3e0b0eca0000000000000000000000000000000000000000000000000000000000000160000000000000000000000000000000000000000000000000000000000000008f67656e6c617965723a2f2f73747564696f6e65742f3078303030303030303030303030303030303030303030303030303030303030303030303030303065382f6765745f65766964656e63652f3078353035393062326361656334316665613362646131376465383831353032323066343262343432343036613062303830373538303565366334613439623734640000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000c676c3a73756d6d6172697a650000000000000000000000000000000000000000";
    bytes constant REQUEST_VECTOR = hex"aaf400c400000000000000000000000070997970c51812dc3a010c7d01b50e0d17dc79c80000000000000000000000000000000000000000000000000000000000000001000000000000000000000000000000000000000000000000000000000000008050590b2caec41fea3bda17de88150220f42b442406a0b08075805e6c4a49b74d0000000000000000000000000000000000000000000000000000000000000007646174613a2c7800000000000000000000000000000000000000000000000000";

    function setUp() public {
        idr = new MockIdentityRegistry();
        reg = new ValidationRegistry(address(idr));
        idr.mint(OWNER, 1);
        vm.prank(OWNER);
        reg.validationRequest(VALIDATOR, 1, "data:,x", RH);
    }

    function test_python_vector_equals_abi_encodeCall() public pure {
        bytes memory mine = abi.encodeCall(ValidationRegistry.validationResponse, (RH, 100, URI, RESP_HASH, TAG));
        require(keccak256(mine) == keccak256(VECTOR), "response encoding differs");
        bytes memory req = abi.encodeCall(ValidationRegistry.validationRequest, (VALIDATOR, 1, "data:,x", RH));
        require(keccak256(req) == keccak256(REQUEST_VECTOR), "request encoding differs");
    }

    function test_registry_accepts_the_python_calldata_from_the_validator() public {
        vm.prank(VALIDATOR);
        (bool ok,) = address(reg).call(VECTOR);
        require(ok, "call failed");
        (address v, uint256 agent, uint8 r, bytes32 h, string memory tag,) = reg.getValidationStatus(RH);
        require(v == VALIDATOR && agent == 1 && r == 100 && h == RESP_HASH, "status");
        require(keccak256(bytes(tag)) == keccak256(bytes(TAG)), "tag");
        address[] memory vs = new address[](1);
        vs[0] = VALIDATOR;
        (uint64 n, uint8 avg) = reg.getSummary(1, vs, TAG);
        require(n == 1 && avg == 100, "summary");
    }

    function test_python_calldata_from_anyone_else_reverts() public {
        vm.prank(OWNER);
        (bool ok, bytes memory ret) = address(reg).call(VECTOR);
        require(!ok, "should revert");
        require(keccak256(ret) == keccak256(abi.encodeWithSignature("Error(string)", "not validator")), "reason");
    }

    function test_response_above_100_reverts() public {
        vm.prank(VALIDATOR);
        vm.expectRevert(bytes("resp>100"));
        reg.validationResponse(RH, 101, URI, RESP_HASH, TAG);
    }

    function test_a_later_response_overwrites_and_summary_averages() public {
        vm.prank(VALIDATOR);
        reg.validationResponse(RH, 40, URI, RESP_HASH, TAG);
        vm.prank(VALIDATOR);
        (bool ok,) = address(reg).call(VECTOR);
        require(ok, "call failed");
        bytes32 rh2 = keccak256("second");
        vm.prank(OWNER);
        reg.validationRequest(VALIDATOR, 1, "data:,y", rh2);
        vm.prank(VALIDATOR);
        reg.validationResponse(rh2, 0, "", bytes32(0), TAG);
        address[] memory vs = new address[](0);
        (uint64 n, uint8 avg) = reg.getSummary(1, vs, TAG);
        require(n == 2 && avg == 50, "summary");
        (n, avg) = reg.getSummary(1, vs, "gl:other");
        require(n == 0 && avg == 0, "tag filter");
    }
}
