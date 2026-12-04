// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title MockIdentityRegistry
/// @notice Test stand-in for the ERC-8004 Identity Registry: only the three ERC-721 reads the
///         Validation Registry calls (ownerOf, getApproved, isApprovedForAll), plus a mint.
///         Local chain only; not an ERC-721 implementation.
contract MockIdentityRegistry {
    mapping(uint256 => address) private _owners;
    mapping(uint256 => address) private _approved;
    mapping(address => mapping(address => bool)) private _operators;

    function mint(address to, uint256 agentId) external {
        require(_owners[agentId] == address(0), "minted");
        require(to != address(0), "zero");
        _owners[agentId] = to;
    }

    function ownerOf(uint256 agentId) external view returns (address) {
        address o = _owners[agentId];
        require(o != address(0), "no agent");
        return o;
    }

    function approve(address to, uint256 agentId) external {
        require(msg.sender == _owners[agentId], "not owner");
        _approved[agentId] = to;
    }

    function getApproved(uint256 agentId) external view returns (address) {
        return _approved[agentId];
    }

    function setApprovalForAll(address operator, bool ok) external {
        _operators[msg.sender][operator] = ok;
    }

    function isApprovedForAll(address owner, address operator) external view returns (bool) {
        return _operators[owner][operator];
    }
}
