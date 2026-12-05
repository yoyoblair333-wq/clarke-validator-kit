// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of patterns 21-23.
contract Numbers {
    uint256 public stored;

    // --8<-- [start:p21]
    function addChecked(uint256 a, uint256 b) external pure returns (uint256) {
        return a + b; // reverts with Panic(0x11) on overflow since 0.8.0
    }

    function addWrapping(uint256 a, uint256 b) external pure returns (uint256) {
        unchecked { return a + b; } // wraps modulo 2**256
    }

    function echoU8(uint8 x) external pure returns (uint8) {
        return x; // the ABI decoder rejects 300 before this line runs
    }
    // --8<-- [end:p21]

    // --8<-- [start:p22]
    function div(int256 a, int256 b) external pure returns (int256) {
        return a / b; // rounds toward zero: -7 / 2 == -3
    }

    function mod(int256 a, int256 b) external pure returns (int256) {
        return a % b; // takes the sign of a: -7 % 2 == -1
    }
    // --8<-- [end:p22]

    // --8<-- [start:p23]
    function hash(string calldata text) external pure returns (bytes32) {
        return keccak256(bytes(text));
    }
    // --8<-- [end:p23]
}
