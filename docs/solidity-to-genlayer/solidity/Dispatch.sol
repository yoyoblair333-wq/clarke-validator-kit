// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of patterns 09, 11, 13, 17-20.
contract Dispatch {
    address public owner;
    uint256 public feeBps;
    uint256 public touches;
    mapping(address => uint256) public deposits;

    // --8<-- [start:p09]
    constructor(uint256 initialFeeBps) {
        owner = msg.sender;
        feeBps = initialFeeBps;
    }
    // --8<-- [end:p09]

    // --8<-- [start:p11]
    function whoami() external view returns (address) {
        return msg.sender;
    }

    function isOwner() external view returns (bool) {
        return msg.sender == owner;
    }
    // --8<-- [end:p11]

    // --8<-- [start:p13]
    modifier onlyOwner() {
        require(msg.sender == owner, "caller is not the owner");
        _;
    }

    function setFee(uint256 newFeeBps) external onlyOwner {
        feeBps = newFeeBps;
    }
    // --8<-- [end:p13]

    // --8<-- [start:p17]
    function getTouches() external view returns (uint256) {
        return touches;
    }
    // a `view` function that writes state does not compile
    // --8<-- [end:p17]

    // --8<-- [start:p18]
    function _feeFor(uint256 amount) internal view returns (uint256) {
        return amount * feeBps / 10_000;
    }

    function quote(uint256 amount) external view returns (uint256) {
        return amount - _feeFor(amount);
    }
    // --8<-- [end:p18]

    // --8<-- [start:p19]
    function deposit() external payable {
        deposits[msg.sender] += msg.value;
    }

    function register() external {} // sending value here reverts

    function contractBalance() external view returns (uint256) {
        return address(this).balance;
    }
    // --8<-- [end:p19]

    // --8<-- [start:p20]
    function withdraw(uint256 amount) external {
        require(amount <= deposits[msg.sender], "insufficient deposit");
        deposits[msg.sender] -= amount;            // effects first
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "send failed");                 // the balance has already dropped here
    }
    // --8<-- [end:p20]
}
