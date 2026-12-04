// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import {VerdictInbox} from "./VerdictInbox.sol";

interface IERC3009 {
    function DOMAIN_SEPARATOR() external view returns (bytes32);
    function authorizationState(address authorizer, bytes32 nonce) external view returns (bool);
    function balanceOf(address who) external view returns (uint256);
    function transfer(address to, uint256 value) external returns (bool);
}

/// @title X402RefundEscrow
/// @notice The `payTo` of an x402-paid API. The buyer's x402 payment (scheme `exact`, EIP-3009
/// `transferWithAuthorization`) lands here instead of with the seller, and is held for a dispute
/// window. If the buyer does not dispute, the seller is paid. If the buyer disputes, a finalized
/// RefundCourt verdict from GenLayer, carried by Verdict Relay's k-of-n `VerdictInbox`, decides:
/// "<claim>:release" pays the seller, "<claim>:refund" pays the buyer.
///
/// One escrow serves one seller, one price and one published service spec (`specHash`). Because
/// the buyer's EIP-3009 authorization names this contract as `to`, the buyer's own signature
/// commits to that spec: there is no way to pay under one spec and be judged under another.
///
/// After the payment settles, the seller binds it here together with SHA-256 commitments to the
/// exact request and response bytes. The claim id the court must rule on is
///   sha256(paymentId ‖ requestHash ‖ responseHash ‖ specHash),
/// so a verdict about any other bytes (a fabricated response, another spec) cannot settle it.
///
/// Test and demo use only: a local anvil chain, a mock token, anvil's public dev accounts.
contract X402RefundEscrow {
    enum State {
        None,
        Held,
        Disputed,
        Released,
        Refunded,
        Reclaimed
    }

    /// The EIP-3009 authorization exactly as it travels in the x402 PAYMENT-SIGNATURE payload.
    struct Authorization {
        address from;
        address to;
        uint256 value;
        uint256 validAfter;
        uint256 validBefore;
        bytes32 nonce;
    }

    struct Payment {
        State state;
        address buyer;
        uint64 boundAt;
        uint64 disputeDeadline;
        uint64 verdictDeadline; // set when disputed
        uint256 amount;
        bytes32 requestHash; // sha256 of the request body bytes
        bytes32 responseHash; // sha256 of the response body bytes
        bytes32 settledBy; // GenLayer tx id of the verdict (0 otherwise)
    }

    bytes32 public constant TRANSFER_WITH_AUTHORIZATION_TYPEHASH = keccak256(
        "TransferWithAuthorization(address from,address to,uint256 value,uint256 validAfter,uint256 validBefore,bytes32 nonce)"
    );
    uint256 private constant HALF_N = 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0;

    IERC3009 public immutable token;
    address public immutable seller;
    uint256 public immutable price; // atomic token units, equal to the x402 `amount`
    bytes32 public immutable specHash; // sha256 of the published spec bytes
    uint64 public immutable disputeWindow;
    uint64 public immutable verdictWindow;
    uint64 public immutable bindGrace;
    VerdictInbox public immutable inbox;
    uint256 public immutable glChainId;
    address public immutable glContract;
    bytes32 public immutable methodHash;

    uint256 public totalHeld;
    mapping(bytes32 => Payment) private _payments;
    mapping(bytes32 => bool) public usedVerdict;

    event Bound(bytes32 indexed id, address indexed buyer, uint256 amount, bytes32 requestHash, bytes32 responseHash, bytes32 claimId);
    event Disputed(bytes32 indexed id, bytes32 claimId, uint64 verdictDeadline);
    event Released(bytes32 indexed id, bytes32 indexed glTxId, uint256 amount);
    event Refunded(bytes32 indexed id, bytes32 indexed glTxId, uint256 amount);
    event Reclaimed(bytes32 indexed id, uint256 amount);

    error NotSeller();
    error NotBuyer();
    error BadConfig();
    error WrongPayee();
    error WrongAmount();
    error BadSignature();
    error AuthorizationNotUsed();
    error AlreadyBound(bytes32 id);
    error Insolvent();
    error WrongState(bytes32 id, State state);
    error DisputeWindowOver(bytes32 id);
    error DisputeWindowOpen(bytes32 id);
    error TooEarly();
    error VerdictNotFinal(bytes32 glTxId);
    error WrongSource(bytes32 glTxId);
    error UnrelatedVerdict(bytes32 glTxId);
    error VerdictUsed(bytes32 glTxId);
    error TransferFailed();

    constructor(
        IERC3009 token_,
        address seller_,
        uint256 price_,
        bytes32 specHash_,
        uint64 disputeWindow_,
        uint64 verdictWindow_,
        uint64 bindGrace_,
        VerdictInbox inbox_,
        uint256 glChainId_,
        address glContract_,
        string memory method_
    ) {
        if (seller_ == address(0) || price_ == 0 || specHash_ == 0 || disputeWindow_ == 0 || verdictWindow_ == 0) {
            revert BadConfig();
        }
        token = token_;
        seller = seller_;
        price = price_;
        specHash = specHash_;
        disputeWindow = disputeWindow_;
        verdictWindow = verdictWindow_;
        bindGrace = bindGrace_;
        inbox = inbox_;
        glChainId = glChainId_;
        glContract = glContract_;
        methodHash = keccak256(bytes(method_));
    }

    // ------------------------------------------------------------------ identity

    function paymentIdOf(address from, bytes32 nonce) public pure returns (bytes32) {
        return keccak256(abi.encode(from, nonce));
    }

    /// sha256(paymentId ‖ requestHash ‖ responseHash ‖ specHash): what RefundCourt computes too.
    function claimIdOf(bytes32 id) public view returns (bytes32) {
        Payment storage p = _payments[id];
        return sha256(abi.encodePacked(id, p.requestHash, p.responseHash, specHash));
    }

    /// The verdict prefix: the claim id as 64 lowercase hex characters, as RefundCourt returns it.
    function claimTextOf(bytes32 id) public view returns (string memory) {
        return _hex(claimIdOf(id));
    }

    function paymentOf(bytes32 id) external view returns (Payment memory) {
        return _payments[id];
    }

    // ------------------------------------------------------------------ binding

    /// @notice Seller registers a settled x402 payment with its request/response commitments.
    function bind(Authorization calldata a, bytes calldata signature, bytes32 requestHash, bytes32 responseHash)
        external
        returns (bytes32 id)
    {
        if (msg.sender != seller) revert NotSeller();
        id = _checkSettled(a, signature);
        _payments[id] = Payment({
            state: State.Held,
            buyer: a.from,
            boundAt: uint64(block.timestamp),
            disputeDeadline: uint64(block.timestamp) + disputeWindow,
            verdictDeadline: 0,
            amount: a.value,
            requestHash: requestHash,
            responseHash: responseHash,
            settledBy: bytes32(0)
        });
        totalHeld += a.value;
        emit Bound(id, a.from, a.value, requestHash, responseHash, claimIdOf(id));
    }

    /// @notice A payment the seller never bound: after `validBefore + bindGrace` the payer takes it back.
    function reclaimUnbound(Authorization calldata a, bytes calldata signature) external {
        if (msg.sender != a.from) revert NotBuyer();
        if (block.timestamp < a.validBefore + bindGrace) revert TooEarly();
        bytes32 id = _checkSettled(a, signature);
        _payments[id].state = State.Reclaimed;
        _payments[id].buyer = a.from;
        _payments[id].amount = a.value;
        emit Reclaimed(id, a.value);
        _pay(a.from, a.value);
    }

    function _checkSettled(Authorization calldata a, bytes calldata signature) private view returns (bytes32 id) {
        if (a.to != address(this)) revert WrongPayee();
        if (a.value != price) revert WrongAmount();
        bytes32 d = keccak256(abi.encodePacked(
            "\x19\x01",
            token.DOMAIN_SEPARATOR(),
            keccak256(abi.encode(TRANSFER_WITH_AUTHORIZATION_TYPEHASH, a.from, a.to, a.value, a.validAfter, a.validBefore, a.nonce))
        ));
        if (_recover(d, signature) != a.from) revert BadSignature();
        if (!token.authorizationState(a.from, a.nonce)) revert AuthorizationNotUsed();
        id = paymentIdOf(a.from, a.nonce);
        if (_payments[id].state != State.None) revert AlreadyBound(id);
        if (token.balanceOf(address(this)) < totalHeld + a.value) revert Insolvent();
    }

    // ------------------------------------------------------------------ lifecycle

    /// @notice Buyer contests the response inside the dispute window.
    function dispute(bytes32 id) external {
        Payment storage p = _payments[id];
        if (p.state != State.Held) revert WrongState(id, p.state);
        if (msg.sender != p.buyer) revert NotBuyer();
        if (block.timestamp >= p.disputeDeadline) revert DisputeWindowOver(id);
        p.state = State.Disputed;
        p.verdictDeadline = uint64(block.timestamp) + verdictWindow;
        emit Disputed(id, claimIdOf(id), p.verdictDeadline);
    }

    /// @notice No dispute by the deadline: anyone can release the payment to the seller.
    function release(bytes32 id) external {
        Payment storage p = _payments[id];
        if (p.state != State.Held) revert WrongState(id, p.state);
        if (block.timestamp < p.disputeDeadline) revert DisputeWindowOpen(id);
        p.state = State.Released;
        totalHeld -= p.amount;
        emit Released(id, bytes32(0), p.amount);
        _pay(seller, p.amount);
    }

    /// @notice Settle a disputed payment with a finalized RefundCourt verdict. Anyone may call it.
    function settle(bytes32 id, bytes32 glTxId) external {
        Payment storage p = _payments[id];
        if (p.state != State.Disputed) revert WrongState(id, p.state);
        if (usedVerdict[glTxId]) revert VerdictUsed(glTxId);
        if (!inbox.isFinal(glTxId)) revert VerdictNotFinal(glTxId);
        VerdictInbox.Record memory r = inbox.recordOf(glTxId);
        if (r.glChainId != glChainId || r.glContract != glContract || r.methodHash != methodHash) revert WrongSource(glTxId);

        bytes32 h = keccak256(inbox.resultOf(glTxId));
        string memory claim = claimTextOf(id);
        usedVerdict[glTxId] = true;
        p.settledBy = glTxId;
        totalHeld -= p.amount;
        if (h == keccak256(abi.encodePacked(claim, ":release"))) {
            p.state = State.Released;
            emit Released(id, glTxId, p.amount);
            _pay(seller, p.amount);
        } else if (h == keccak256(abi.encodePacked(claim, ":refund"))) {
            p.state = State.Refunded;
            emit Refunded(id, glTxId, p.amount);
            _pay(p.buyer, p.amount);
        } else {
            revert UnrelatedVerdict(glTxId);
        }
    }

    /// @notice Disputed and no usable verdict by the verdict deadline: the buyer is refunded. Either
    /// party may file the case at RefundCourt, so a seller with a good response has every reason to.
    function refundAfterVerdictDeadline(bytes32 id) external {
        Payment storage p = _payments[id];
        if (p.state != State.Disputed) revert WrongState(id, p.state);
        if (block.timestamp < p.verdictDeadline) revert TooEarly();
        p.state = State.Refunded;
        totalHeld -= p.amount;
        emit Refunded(id, bytes32(0), p.amount);
        _pay(p.buyer, p.amount);
    }

    // ------------------------------------------------------------------ helpers

    function _pay(address to, uint256 amount) private {
        if (!token.transfer(to, amount)) revert TransferFailed();
    }

    function _recover(bytes32 d, bytes calldata sig) private pure returns (address) {
        if (sig.length != 65) revert BadSignature();
        bytes32 r;
        bytes32 s;
        uint8 v;
        assembly {
            r := calldataload(sig.offset)
            s := calldataload(add(sig.offset, 32))
            v := byte(0, calldataload(add(sig.offset, 64)))
        }
        if (v < 27) v += 27;
        if (uint256(s) > HALF_N) revert BadSignature();
        address who = ecrecover(d, v, r, s);
        if (who == address(0)) revert BadSignature();
        return who;
    }

    function _hex(bytes32 b) private pure returns (string memory) {
        bytes memory alphabet = "0123456789abcdef";
        bytes memory out = new bytes(64);
        for (uint256 i; i < 32; ++i) {
            out[2 * i] = alphabet[uint8(b[i]) >> 4];
            out[2 * i + 1] = alphabet[uint8(b[i]) & 0x0f];
        }
        return string(out);
    }
}
