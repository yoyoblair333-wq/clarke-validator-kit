// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

// Solidity side of pattern 28: a minimal proxy that delegates to a replaceable implementation.
// --8<-- [start:p28]
contract RegistryV1 {
    string public note; // lives in slot 0 of the PROXY's storage

    function setNote(string calldata n) external {
        note = n;
    }

    function version() external pure virtual returns (string memory) {
        return "v1";
    }
}

contract RegistryV2 is RegistryV1 {
    uint256 public edits; // new state goes after the old layout

    function version() external pure override returns (string memory) {
        return "v2";
    }
}

contract Proxy {
    // EIP-1967 slots: keccak256("eip1967.proxy.implementation") - 1 and keccak256("eip1967.proxy.admin") - 1
    bytes32 private constant IMPL = 0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc;
    bytes32 private constant ADMIN = 0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103;

    constructor(address impl) {
        assembly {
            sstore(IMPL, impl)
            sstore(ADMIN, caller())
        }
    }

    function upgradeTo(address newImpl) external {
        address admin;
        assembly { admin := sload(ADMIN) }
        require(msg.sender == admin, "not admin");
        assembly { sstore(IMPL, newImpl) }
    }

    fallback() external payable {
        assembly {
            let impl := sload(IMPL)
            calldatacopy(0, 0, calldatasize())
            let ok := delegatecall(gas(), impl, 0, calldatasize(), 0, 0)
            returndatacopy(0, 0, returndatasize())
            switch ok case 0 { revert(0, returndatasize()) } default { return(0, returndatasize()) }
        }
    }

    receive() external payable {}
}
// --8<-- [end:p28]
