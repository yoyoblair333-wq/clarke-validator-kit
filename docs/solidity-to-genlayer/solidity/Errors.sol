// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of patterns 14-16.
contract Errors {
    uint256 public balanceLeft = 100;
    string[] public audit;

    // --8<-- [start:p14]
    error InsufficientBalance(uint256 requested, uint256 available);

    function withdraw(uint256 amount) external {
        require(amount <= balanceLeft, "insufficient balance");
        balanceLeft -= amount;
    }

    function withdrawCustomError(uint256 amount) external {
        if (amount > balanceLeft) revert InsufficientBalance(amount, balanceLeft);
        balanceLeft -= amount;
    }
    // --8<-- [end:p14]

    // --8<-- [start:p15]
    function writeThenRevert() external {
        balanceLeft = 0;
        audit.push("drained");
        revert("rolled back"); // both writes above are discarded
    }
    // --8<-- [end:p15]

    // --8<-- [start:p16]
    function writeThenCatch() external {
        try this.risky() {
        } catch {
            audit.push("caught"); // risky()'s own writes were undone
        }
    }

    function risky() external {
        balanceLeft = 1;
        revert("inner failure");
    }
    // --8<-- [end:p16]
}
