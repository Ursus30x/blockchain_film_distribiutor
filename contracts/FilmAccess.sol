// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title FilmAccess - jednorazowe bilety dostępu do filmów.
/// @notice Każdy bilet (aktywo) ma uuid, właściciela i status ACTIVE/REDEEMED.
///         Transfer i REDEEM są autoryzowane podpisem EIP-712 aktualnego właściciela,
///         więc dowolny "relayer" może je wysłać, ale nie może ich sfałszować.
contract FilmAccess {
    enum Status { NONE, ACTIVE, REDEEMED }
    enum OpType { ISSUE, TRANSFER, REDEEM }

    struct Ticket {
        address owner;
        Status status;
        uint64 nonce; // licznik operacji podpisanych dla tego biletu (ochrona przed replay)
        string film;
    }

    struct Op {
        OpType opType;
        bytes16 assetId;
        address from; // poprzedni właściciel (0x0 dla ISSUE)
        address to; // nowy właściciel (0x0 dla REDEEM)
        bytes32 opId; // unikalny identyfikator operacji
        uint64 blockNumber;
        uint64 timestamp;
    }

    address public immutable issuer;
    bytes32 public immutable DOMAIN_SEPARATOR;

    bytes32 public constant TRANSFER_TYPEHASH =
        keccak256("Transfer(bytes16 assetId,address to,uint64 nonce)");
    bytes32 public constant REDEEM_TYPEHASH = keccak256("Redeem(bytes16 assetId,uint64 nonce)");

    mapping(bytes16 => Ticket) private tickets;
    mapping(bytes16 => Op[]) private history;
    mapping(bytes32 => bool) public executed; // opId => już wykonana
    bytes16[] private ids;

    event Issued(bytes16 indexed assetId, address indexed to, bytes32 opId, string film);
    event Transferred(bytes16 indexed assetId, address indexed from, address indexed to, bytes32 opId);
    event Redeemed(bytes16 indexed assetId, address indexed owner, bytes32 opId);

    constructor() {
        issuer = msg.sender;
        DOMAIN_SEPARATOR = keccak256(
            abi.encode(
                keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"),
                keccak256("FilmAccess"),
                keccak256("1"),
                block.chainid,
                address(this)
            )
        );
    }

    // ------------------------------------------------------------------ ISSUE
    function issue(bytes16 assetId, address to, string calldata film) external {
        require(msg.sender == issuer, "only issuer can issue");
        require(assetId != bytes16(0), "empty asset id");
        require(to != address(0), "zero owner");
        require(tickets[assetId].status == Status.NONE, "asset id already exists");

        tickets[assetId] = Ticket(to, Status.ACTIVE, 0, film);
        ids.push(assetId);
        bytes32 opId = keccak256(abi.encode(address(this), "ISSUE", assetId));
        executed[opId] = true;
        _log(OpType.ISSUE, assetId, address(0), to, opId);
        emit Issued(assetId, to, opId, film);
    }

    // --------------------------------------------------------------- TRANSFER
    function transfer(bytes16 assetId, address to, uint64 nonce, bytes calldata signature) external {
        bytes32 opId = transferDigest(assetId, to, nonce);
        Ticket storage t = _authorize(assetId, nonce, opId, signature);
        require(to != address(0), "zero recipient");

        address from = t.owner;
        t.owner = to;
        _log(OpType.TRANSFER, assetId, from, to, opId);
        emit Transferred(assetId, from, to, opId);
    }

    // ----------------------------------------------------------------- REDEEM
    function redeem(bytes16 assetId, uint64 nonce, bytes calldata signature) external {
        bytes32 opId = redeemDigest(assetId, nonce);
        Ticket storage t = _authorize(assetId, nonce, opId, signature);

        t.status = Status.REDEEMED; // właściciel pozostaje bez zmian
        _log(OpType.REDEEM, assetId, t.owner, address(0), opId);
        emit Redeemed(assetId, t.owner, opId);
    }

    // ------------------------------------------------------------------ views
    function transferDigest(bytes16 assetId, address to, uint64 nonce) public view returns (bytes32) {
        return _typed(keccak256(abi.encode(TRANSFER_TYPEHASH, assetId, to, nonce)));
    }

    function redeemDigest(bytes16 assetId, uint64 nonce) public view returns (bytes32) {
        return _typed(keccak256(abi.encode(REDEEM_TYPEHASH, assetId, nonce)));
    }

    function getTicket(bytes16 assetId)
        external
        view
        returns (address owner, Status status, uint64 nonce, string memory film)
    {
        Ticket storage t = tickets[assetId];
        return (t.owner, t.status, t.nonce, t.film);
    }

    function ownerOf(bytes16 assetId) external view returns (address) {
        require(tickets[assetId].status != Status.NONE, "unknown asset");
        return tickets[assetId].owner;
    }

    function statusOf(bytes16 assetId) external view returns (Status) {
        return tickets[assetId].status;
    }

    function getHistory(bytes16 assetId) external view returns (Op[] memory) {
        return history[assetId];
    }

    function allAssets() external view returns (bytes16[] memory) {
        return ids;
    }

    // --------------------------------------------------------------- internal
    /// Wspólne reguły dla TRANSFER i REDEEM. Kolejność sprawdzeń daje czytelny powód odrzucenia.
    function _authorize(bytes16 assetId, uint64 nonce, bytes32 opId, bytes calldata signature)
        private
        returns (Ticket storage t)
    {
        t = tickets[assetId];
        require(t.status != Status.NONE, "unknown asset");
        require(signature.length > 0, "missing signature");
        require(!executed[opId], "operation already executed (replay)");
        require(t.status == Status.ACTIVE, "asset already redeemed");

        address signer = _recover(opId, signature);
        require(signer == t.owner, "signature is not from the current owner");
        require(nonce == t.nonce, "stale nonce");

        executed[opId] = true;
        t.nonce += 1;
    }

    function _log(OpType opType, bytes16 assetId, address from, address to, bytes32 opId) private {
        history[assetId].push(
            Op(opType, assetId, from, to, opId, uint64(block.number), uint64(block.timestamp))
        );
    }

    function _typed(bytes32 structHash) private view returns (bytes32) {
        return keccak256(abi.encodePacked("\x19\x01", DOMAIN_SEPARATOR, structHash));
    }

    function _recover(bytes32 digest, bytes calldata sig) private pure returns (address signer) {
        require(sig.length == 65, "malformed signature");
        bytes32 r = bytes32(sig[0:32]);
        bytes32 s = bytes32(sig[32:64]);
        uint8 v = uint8(sig[64]);
        if (v < 27) v += 27;
        // odrzucenie podpisów "malleable" (EIP-2)
        require(
            uint256(s) <= 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0, "invalid signature"
        );
        require(v == 27 || v == 28, "invalid signature");
        signer = ecrecover(digest, v, r, s);
        require(signer != address(0), "invalid signature");
    }
}
