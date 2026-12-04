// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {VerdictInbox} from "./VerdictInbox.sol";

/// @title VerdictEscrow
/// @notice Example consumer: a buyer locks native coin for a seller; a finalized GenLayer verdict
/// decides who gets it.
///
/// The escrow is bound at deployment to ONE GenLayer network, ONE Intelligent Contract and ONE
/// method. The verdict it accepts for order `caseId` is the exact result string
/// "<caseId>:approved" (pay the seller) or "<caseId>:rejected" (refund the buyer). Any other result,
/// a verdict from another contract, method or network, or a verdict that is not yet final in the
/// inbox is refused. If no verdict arrives before the deadline, the buyer can take the money back.
///
/// Demo and test use only: throw-away keys on a local anvil chain.
contract VerdictEscrow {
    enum State {
        None,
        Open,
        Released,
        Refunded
    }

    struct Order {
        State state;
        address buyer;
        address payable seller;
        uint64 deadline;
        uint256 amount;
        string caseId;
        bytes32 settledBy; // GenLayer tx id that settled it (0 for a deadline refund)
    }

    VerdictInbox public immutable inbox;
    uint256 public immutable glChainId;
    address public immutable glContract;
    bytes32 public immutable methodHash;

    uint256 public nextId = 1;
    mapping(uint256 => Order) private _orders;
    mapping(bytes32 => uint256) public orderOfCase; // keccak256(caseId) => order id
    mapping(bytes32 => bool) public usedVerdict; // a GenLayer tx settles at most one order

    event Opened(uint256 indexed id, string caseId, address indexed buyer, address indexed seller, uint256 amount, uint64 deadline);
    event Released(uint256 indexed id, bytes32 indexed glTxId, address seller, uint256 amount);
    event Refunded(uint256 indexed id, bytes32 indexed glTxId, address buyer, uint256 amount);

    error BadOrder();
    error CaseTaken();
    error NotOpen(uint256 id);
    error VerdictNotFinal(bytes32 glTxId);
    error WrongSource(bytes32 glTxId);
    error UnrelatedVerdict(bytes32 glTxId);
    error VerdictUsed(bytes32 glTxId);
    error TooEarly();
    error NotBuyer();
    error TransferFailed();

    constructor(VerdictInbox inbox_, uint256 glChainId_, address glContract_, string memory method_) {
        inbox = inbox_;
        glChainId = glChainId_;
        glContract = glContract_;
        methodHash = keccak256(bytes(method_));
    }

    function open(string calldata caseId, address payable seller, uint64 deadline) external payable returns (uint256 id) {
        bytes memory c = bytes(caseId);
        if (msg.value == 0 || seller == address(0) || deadline <= block.timestamp || c.length == 0 || c.length > 64) {
            revert BadOrder();
        }
        bytes32 k = keccak256(c);
        if (orderOfCase[k] != 0) revert CaseTaken();
        id = nextId++;
        orderOfCase[k] = id;
        _orders[id] = Order(State.Open, msg.sender, seller, deadline, msg.value, caseId, bytes32(0));
        emit Opened(id, caseId, msg.sender, seller, msg.value, deadline);
    }

    /// @notice Settle an order with a GenLayer verdict. Anyone may call it.
    function settle(uint256 id, bytes32 glTxId) external {
        Order storage o = _orders[id];
        if (o.state != State.Open) revert NotOpen(id);
        if (usedVerdict[glTxId]) revert VerdictUsed(glTxId);
        if (!inbox.isFinal(glTxId)) revert VerdictNotFinal(glTxId);

        VerdictInbox.Record memory r = inbox.recordOf(glTxId);
        if (r.glChainId != glChainId || r.glContract != glContract || r.methodHash != methodHash) {
            revert WrongSource(glTxId);
        }
        bytes32 h = keccak256(inbox.resultOf(glTxId));

        usedVerdict[glTxId] = true;
        o.settledBy = glTxId;
        uint256 amount = o.amount;
        if (h == keccak256(abi.encodePacked(o.caseId, ":approved"))) {
            o.state = State.Released;
            emit Released(id, glTxId, o.seller, amount);
            _pay(o.seller, amount);
        } else if (h == keccak256(abi.encodePacked(o.caseId, ":rejected"))) {
            o.state = State.Refunded;
            emit Refunded(id, glTxId, o.buyer, amount);
            _pay(payable(o.buyer), amount);
        } else {
            revert UnrelatedVerdict(glTxId);
        }
    }

    /// @notice No verdict by the deadline: the buyer takes the money back.
    function refundAfterDeadline(uint256 id) external {
        Order storage o = _orders[id];
        if (o.state != State.Open) revert NotOpen(id);
        if (msg.sender != o.buyer) revert NotBuyer();
        if (block.timestamp < o.deadline) revert TooEarly();
        o.state = State.Refunded;
        emit Refunded(id, bytes32(0), o.buyer, o.amount);
        _pay(payable(o.buyer), o.amount);
    }

    function orderOf(uint256 id) external view returns (Order memory) {
        return _orders[id];
    }

    function _pay(address payable to, uint256 amount) private {
        (bool ok,) = to.call{value: amount}("");
        if (!ok) revert TransferFailed();
    }
}
