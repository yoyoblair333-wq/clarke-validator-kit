// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

/// @title VerdictInbox
/// @notice Records finalized GenLayer verdicts on an EVM chain, so EVM contracts can act on them.
///
/// A verdict is a GenLayer transaction that reached FINALIZED, plus the value its Intelligent
/// Contract returned. A set of n relayers watches GenLayer; when k of them sign the same EIP-712
/// `Verdict`, anyone can submit it here. The inbox then waits two clocks before it calls the
/// verdict final:
///
///   1. `confirmationDelay` seconds after GenLayer finality (`finalizedAt`), a safety margin on
///      top of GenLayer's own appeal window, and
///   2. `challengeWindow` seconds after the verdict was recorded here, during which ANY single
///      relayer can veto it. k relayers are needed to write; one honest relayer is enough to stop
///      a forged verdict from being acted on.
///
/// A second quorum that signs a different result for the same GenLayer transaction is
/// equivocation: the record is frozen as Disputed and only the owner (a timelock or multisig in
/// production) can resolve it.
///
/// Nothing here verifies GenLayer state itself. See the README's trust model.
contract VerdictInbox {
    // ------------------------------------------------------------------ types

    struct Verdict {
        uint256 glChainId; // GenLayer network: 61999 studionet, 4221 testnet chain (Bradbury/Clarke)
        address glContract; // the Intelligent Contract that produced the verdict
        bytes32 txId; // GenLayer transaction id
        string method; // method that was called (or view method read, see relayer docs)
        bytes32 resultHash; // keccak256 of the canonical result bytes
        uint64 finalizedAt; // unix seconds at which the transaction became final on GenLayer
    }

    enum Status {
        None,
        Recorded,
        Disputed,
        Rejected
    }

    struct Record {
        Status status;
        uint8 signers; // number of valid relayer signatures at submission
        uint64 finalizedAt;
        uint64 recordedAt;
        uint256 glChainId;
        address glContract;
        bytes32 methodHash;
        bytes32 resultHash;
        bytes32 digest; // EIP-712 digest that was recorded, to tell a replay from a conflict
    }

    // ------------------------------------------------------------------ constants

    bytes32 public constant VERDICT_TYPEHASH = keccak256(
        "Verdict(uint256 glChainId,address glContract,bytes32 txId,string method,bytes32 resultHash,uint64 finalizedAt)"
    );
    bytes32 private constant DOMAIN_TYPEHASH =
        keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)");
    bytes32 private constant NAME_HASH = keccak256("VerdictInbox");
    bytes32 private constant VERSION_HASH = keccak256("1");
    /// secp256k1n / 2: signatures with a larger s are malleable copies and are refused.
    uint256 private constant HALF_N = 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0;
    uint256 public constant MAX_RELAYERS = 32;

    // ------------------------------------------------------------------ state

    address public owner;
    uint8 public threshold;
    uint64 public confirmationDelay;
    uint64 public challengeWindow;
    uint64 public maxClockSkew;

    address[] private _relayers;
    mapping(address => bool) public isRelayer;
    mapping(bytes32 => Record) private _records;
    mapping(bytes32 => bytes) private _results;

    uint256 private immutable _cachedChainId;
    bytes32 private immutable _cachedDomainSeparator;

    // ------------------------------------------------------------------ events

    event VerdictRecorded(
        bytes32 indexed txId, uint256 indexed glChainId, address indexed glContract, bytes32 resultHash, uint64 finalizedAt, uint8 signers
    );
    event VerdictVetoed(bytes32 indexed txId, address indexed relayer, string reason);
    event Equivocation(bytes32 indexed txId, bytes32 recordedDigest, bytes32 conflictingDigest);
    event DisputeResolved(bytes32 indexed txId, bool upheld);
    event RelayerSetChanged(address[] relayers, uint8 threshold);
    event DelaysChanged(uint64 confirmationDelay, uint64 challengeWindow, uint64 maxClockSkew);
    event OwnershipTransferred(address indexed from, address indexed to);

    // ------------------------------------------------------------------ errors

    error NotOwner();
    error NotRelayer();
    error BadConfig();
    error ResultHashMismatch();
    error FinalizedInFuture(uint64 finalizedAt, uint256 nowTs);
    error BadSignature(uint256 index);
    error UnknownSigner(uint256 index, address signer);
    error SignersNotSorted(uint256 index);
    error BelowThreshold(uint256 valid, uint8 threshold);
    error AlreadyRecorded(bytes32 txId);
    error RecordClosed(bytes32 txId, Status status);
    error ChallengeWindowOver(bytes32 txId);
    error NotDisputed(bytes32 txId);
    error NotFinal(bytes32 txId);

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(
        address owner_,
        address[] memory relayers_,
        uint8 threshold_,
        uint64 confirmationDelay_,
        uint64 challengeWindow_,
        uint64 maxClockSkew_
    ) {
        owner = owner_;
        emit OwnershipTransferred(address(0), owner_);
        _setRelayers(relayers_, threshold_);
        _setDelays(confirmationDelay_, challengeWindow_, maxClockSkew_);
        _cachedChainId = block.chainid;
        _cachedDomainSeparator = _buildDomainSeparator();
    }

    // ------------------------------------------------------------------ EIP-712

    function domainSeparator() public view returns (bytes32) {
        return block.chainid == _cachedChainId ? _cachedDomainSeparator : _buildDomainSeparator();
    }

    function _buildDomainSeparator() private view returns (bytes32) {
        return keccak256(abi.encode(DOMAIN_TYPEHASH, NAME_HASH, VERSION_HASH, block.chainid, address(this)));
    }

    /// @notice The EIP-712 digest relayers sign. Exposed so a relayer can cross-check its own encoding.
    function digest(Verdict calldata v) public view returns (bytes32) {
        bytes32 structHash = keccak256(
            abi.encode(
                VERDICT_TYPEHASH, v.glChainId, v.glContract, v.txId, keccak256(bytes(v.method)), v.resultHash, v.finalizedAt
            )
        );
        return keccak256(abi.encodePacked("\x19\x01", domainSeparator(), structHash));
    }

    // ------------------------------------------------------------------ submit

    /// @notice Record a verdict signed by at least `threshold` relayers.
    /// @param v       the signed verdict
    /// @param result  the canonical result bytes; keccak256(result) must equal v.resultHash
    /// @param sigs    65-byte signatures (r, s, v), ordered by strictly ascending signer address
    function submit(Verdict calldata v, bytes calldata result, bytes[] calldata sigs) external {
        if (keccak256(result) != v.resultHash) revert ResultHashMismatch();
        if (v.finalizedAt > block.timestamp + maxClockSkew) revert FinalizedInFuture(v.finalizedAt, block.timestamp);

        bytes32 d = digest(v);
        uint256 valid = _countSigners(d, sigs);
        if (valid < threshold) revert BelowThreshold(valid, threshold);

        Record storage r = _records[v.txId];
        if (r.status != Status.None) {
            if (r.digest == d) revert AlreadyRecorded(v.txId);
            if (r.status == Status.Rejected) revert RecordClosed(v.txId, r.status);
            // A full quorum signed two different verdicts for one GenLayer transaction: freeze it.
            if (r.status == Status.Recorded) r.status = Status.Disputed;
            emit Equivocation(v.txId, r.digest, d);
            return;
        }

        r.status = Status.Recorded;
        // valid <= relayer count <= MAX_RELAYERS (32): each counted signer is a distinct relayer
        // forge-lint: disable-next-line(unsafe-typecast)
        r.signers = uint8(valid);
        r.finalizedAt = v.finalizedAt;
        r.recordedAt = uint64(block.timestamp);
        r.glChainId = v.glChainId;
        r.glContract = v.glContract;
        r.methodHash = keccak256(bytes(v.method));
        r.resultHash = v.resultHash;
        r.digest = d;
        _results[v.txId] = result;
        // forge-lint: disable-next-line(unsafe-typecast)
        emit VerdictRecorded(v.txId, v.glChainId, v.glContract, v.resultHash, v.finalizedAt, uint8(valid));
    }

    function _countSigners(bytes32 d, bytes[] calldata sigs) private view returns (uint256 n) {
        address last;
        for (uint256 i; i < sigs.length; ++i) {
            address s = _recover(d, sigs[i], i);
            if (s <= last) revert SignersNotSorted(i); // strict order: no duplicates, no reuse
            if (!isRelayer[s]) revert UnknownSigner(i, s);
            last = s;
            ++n;
        }
    }

    function _recover(bytes32 d, bytes calldata sig, uint256 i) private pure returns (address) {
        if (sig.length != 65) revert BadSignature(i);
        bytes32 r = bytes32(sig[0:32]);
        bytes32 s = bytes32(sig[32:64]);
        uint8 v = uint8(sig[64]);
        if (uint256(s) > HALF_N || (v != 27 && v != 28)) revert BadSignature(i);
        address a = ecrecover(d, v, r, s);
        if (a == address(0)) revert BadSignature(i);
        return a;
    }

    // ------------------------------------------------------------------ challenge

    /// @notice Any single relayer can freeze a recorded verdict during the challenge window.
    function veto(bytes32 txId, string calldata reason) external {
        if (!isRelayer[msg.sender]) revert NotRelayer();
        Record storage r = _records[txId];
        if (r.status != Status.Recorded) revert RecordClosed(txId, r.status);
        if (block.timestamp >= uint256(r.recordedAt) + challengeWindow) revert ChallengeWindowOver(txId);
        r.status = Status.Disputed;
        emit VerdictVetoed(txId, msg.sender, reason);
    }

    /// @notice Owner resolves a dispute. Upheld: back to Recorded, and the challenge window restarts.
    /// Not upheld: Rejected for good; this transaction id can never be recorded again.
    function resolveDispute(bytes32 txId, bool upheld) external onlyOwner {
        Record storage r = _records[txId];
        if (r.status != Status.Disputed) revert NotDisputed(txId);
        if (upheld) {
            r.status = Status.Recorded;
            r.recordedAt = uint64(block.timestamp);
        } else {
            r.status = Status.Rejected;
            delete _results[txId];
        }
        emit DisputeResolved(txId, upheld);
    }

    // ------------------------------------------------------------------ reads

    /// @notice True once a verdict is recorded, undisputed, `confirmationDelay` past GenLayer
    /// finality and `challengeWindow` past recording.
    function isFinal(bytes32 txId) public view returns (bool) {
        Record storage r = _records[txId];
        return r.status == Status.Recorded && block.timestamp >= uint256(r.finalizedAt) + confirmationDelay
            && block.timestamp >= uint256(r.recordedAt) + challengeWindow;
    }

    /// @notice The canonical result bytes of a final verdict. Reverts if it is not final.
    function resultOf(bytes32 txId) external view returns (bytes memory) {
        if (!isFinal(txId)) revert NotFinal(txId);
        return _results[txId];
    }

    /// @notice The stored record, final or not. Consumers must also check `isFinal`.
    function recordOf(bytes32 txId) external view returns (Record memory) {
        return _records[txId];
    }

    /// @notice Seconds until `isFinal` turns true for a recorded verdict (0 when final or not recorded).
    function secondsUntilFinal(bytes32 txId) external view returns (uint256) {
        Record storage r = _records[txId];
        if (r.status != Status.Recorded) return 0;
        uint256 a = uint256(r.finalizedAt) + confirmationDelay;
        uint256 b = uint256(r.recordedAt) + challengeWindow;
        uint256 t = a > b ? a : b;
        return t > block.timestamp ? t - block.timestamp : 0;
    }

    function relayers() external view returns (address[] memory) {
        return _relayers;
    }

    // ------------------------------------------------------------------ admin

    function setRelayers(address[] calldata relayers_, uint8 threshold_) external onlyOwner {
        _setRelayers(relayers_, threshold_);
    }

    function setDelays(uint64 confirmationDelay_, uint64 challengeWindow_, uint64 maxClockSkew_) external onlyOwner {
        _setDelays(confirmationDelay_, challengeWindow_, maxClockSkew_);
    }

    function transferOwnership(address to) external onlyOwner {
        emit OwnershipTransferred(owner, to);
        owner = to;
    }

    function _setRelayers(address[] memory relayers_, uint8 threshold_) private {
        uint256 n = relayers_.length;
        // k must be a strict majority of n: two disjoint quorums can never both exist.
        if (n == 0 || n > MAX_RELAYERS || threshold_ == 0 || threshold_ > n || uint256(threshold_) * 2 <= n) {
            revert BadConfig();
        }
        for (uint256 i; i < _relayers.length; ++i) {
            isRelayer[_relayers[i]] = false;
        }
        delete _relayers;
        for (uint256 i; i < n; ++i) {
            address a = relayers_[i];
            if (a == address(0) || isRelayer[a]) revert BadConfig();
            isRelayer[a] = true;
            _relayers.push(a);
        }
        threshold = threshold_;
        emit RelayerSetChanged(relayers_, threshold_);
    }

    function _setDelays(uint64 confirmationDelay_, uint64 challengeWindow_, uint64 maxClockSkew_) private {
        if (maxClockSkew_ > 1 hours) revert BadConfig();
        confirmationDelay = confirmationDelay_;
        challengeWindow = challengeWindow_;
        maxClockSkew = maxClockSkew_;
        emit DelaysChanged(confirmationDelay_, challengeWindow_, maxClockSkew_);
    }
}
