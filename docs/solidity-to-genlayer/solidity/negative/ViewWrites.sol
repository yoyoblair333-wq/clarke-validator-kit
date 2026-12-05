// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Negative control for pattern 17: this file must NOT compile.
contract ViewWrites {
    uint256 public touches;

    function touchInView() external view returns (uint256) {
        touches += 1; // error: a view function cannot modify state
        return touches;
    }
}
