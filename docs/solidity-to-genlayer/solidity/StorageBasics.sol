// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of patterns 01-08.
contract StorageBasics {
    // --8<-- [start:p01]
    uint256 public count;      // `public` generates a getter
    address public owner;
    bool public paused;
    string public label;

    function increment() external {
        count += 1;
    }
    // --8<-- [end:p01]

    mapping(address => uint256) public balances;
    mapping(address => mapping(address => uint256)) public allowances;
    uint256[] public items;

    // --8<-- [start:p06]
    struct Proposal {
        string title;
        uint256 votes;
    }
    Proposal[] public proposals;

    function addProposal(string calldata title) external {
        proposals.push(Proposal(title, 0));
    }

    function vote(uint256 i) external {
        Proposal storage p = proposals[i]; // reference
        p.votes += 1;                      // persists
    }

    function voteOnCopy(uint256 i) external view returns (uint256) {
        Proposal memory p = proposals[i];  // copy
        p.votes += 1;                      // does not persist
        return p.votes;
    }
    // --8<-- [end:p06]

    // --8<-- [start:p08]
    uint256 public constant MAX_FEE_BPS = 500;
    address public immutable deployer;
    uint256 public feeBps = 30;

    constructor() {
        deployer = msg.sender;
        owner = msg.sender;
    }

    function setFee(uint256 newFeeBps) external {
        require(newFeeBps <= MAX_FEE_BPS, "fee too high");
        feeBps = newFeeBps;
    }
    // --8<-- [end:p08]

    // --8<-- [start:p02]
    function balanceOf(address who) external view returns (uint256) {
        return balances[who]; // 0 for an address never written
    }
    // --8<-- [end:p02]

    // --8<-- [start:p03]
    function credit(address who, uint256 amount) external {
        balances[who] += amount;
    }

    function close(address who) external {
        delete balances[who]; // no error if it was already 0
    }
    // a mapping has no length and cannot be iterated
    // --8<-- [end:p03]

    // --8<-- [start:p04]
    function approve(address spender, uint256 amount) external {
        allowances[msg.sender][spender] = amount; // inner mapping always "exists"
    }
    // --8<-- [end:p04]

    // --8<-- [start:p05]
    function push(uint256 value) external {
        items.push(value);
    }

    function pop() external {
        items.pop(); // returns nothing; reverts on an empty array
    }

    function last() external view returns (uint256) {
        return items[items.length - 1]; // no negative indexes
    }
    // --8<-- [end:p05]

    // --8<-- [start:p07]
    function summary() external view returns (string memory, uint256) {
        return (label, count);
    }

    function proposal(uint256 i) external view returns (Proposal memory) {
        return proposals[i];
    }
    // --8<-- [end:p07]
}
