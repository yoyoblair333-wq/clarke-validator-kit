// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of patterns 10, 24, 25.
contract Env {
    // --8<-- [start:p10]
    event Transfer(address indexed from, address indexed to, uint256 amount);

    function send(address to, uint256 amount) external {
        emit Transfer(msg.sender, to, amount);
    }
    // --8<-- [end:p10]

    // --8<-- [start:p24]
    uint256 public stampedAt;
    uint256 public stampedBlock;

    function stamp() external {
        stampedAt = block.timestamp;
        stampedBlock = block.number;
    }
    // --8<-- [end:p24]

    // --8<-- [start:p25]
    function roll(uint256 salt) external view returns (uint256) {
        // predictable by miners and callers; production code uses a VRF oracle
        return uint256(keccak256(abi.encodePacked(block.prevrandao, block.timestamp, salt))) % 6 + 1;
    }
    // --8<-- [end:p25]
}
