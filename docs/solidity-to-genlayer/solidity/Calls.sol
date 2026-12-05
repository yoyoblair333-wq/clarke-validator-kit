// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of patterns 12, 26, 27.
// --8<-- [start:p26]
interface ICallee {
    function getHits() external view returns (uint256);
    function hit() external;
    function fail() external;
}
// --8<-- [end:p26]

contract Callee is ICallee {
    uint256 public hits;
    address public lastSender;
    address public lastOrigin;

    // --8<-- [start:p12]
    function hit() external {
        hits += 1;
        lastSender = msg.sender; // the calling contract
        lastOrigin = tx.origin;  // the account that signed
    }
    // --8<-- [end:p12]

    function fail() external pure {
        revert("callee refused");
    }

    function getHits() external view returns (uint256) {
        return hits;
    }
}

contract Caller {
    ICallee public target;
    string public log;

    constructor(ICallee t) {
        target = t;
    }

    // --8<-- [start:p27]
    function poke(bool makeItFail) external {
        uint256 before = target.getHits();
        if (makeItFail) {
            target.fail();  // reverts this whole transaction
        } else {
            target.hit();   // runs now, inside this transaction
        }
        uint256 afterHits = target.getHits(); // already before + 1
        require(afterHits == before + 1);
    }
    // --8<-- [end:p27]
}
