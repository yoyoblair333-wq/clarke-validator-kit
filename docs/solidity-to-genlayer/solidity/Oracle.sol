// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of patterns 29-30.
// --8<-- [start:p29]
interface IPushOracle {
    function latestAnswer() external view returns (int256);
}

contract PriceConsumer {
    IPushOracle public immutable feed; // an off-chain network writes the value here

    constructor(IPushOracle f) {
        feed = f;
    }

    function price() external view returns (int256) {
        return feed.latestAnswer(); // the contract can only read what was pushed
    }
}
// --8<-- [end:p29]

// --8<-- [start:p30]
// No equivalent: an EVM contract cannot call a language model.
// The usual design is a request event, an off-chain worker, and a trusted callback.
contract AskViaCallback {
    address public immutable worker;
    int256 public answer;

    event Asked(string question);

    constructor(address w) {
        worker = w;
    }

    function ask() external {
        emit Asked("What is 17 + 25? Reply with the number only.");
    }

    function fulfil(int256 a) external {
        require(msg.sender == worker, "only the worker"); // you trust this one address
        answer = a;
    }
}
// --8<-- [end:p30]
