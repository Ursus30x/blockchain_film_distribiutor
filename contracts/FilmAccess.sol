// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title FilmAccess - jednorazowe bilety dostępu do filmów.
/// @notice Każdy bilet (aktywo) ma uuid, właściciela i status ACTIVE/REDEEMED.
contract FilmAccess {
    enum Status { NONE, ACTIVE, REDEEMED }

    struct Ticket {
        address owner;
        Status status;
        uint64 nonce;
        string film;
    }

    address public immutable issuer;

    mapping(bytes16 => Ticket) private tickets;
    bytes16[] private ids;

    event Issued(bytes16 indexed assetId, address indexed to, string film);
    event Transferred(bytes16 indexed assetId, address indexed from, address indexed to);
    event Redeemed(bytes16 indexed assetId, address indexed owner);

    constructor() {
        issuer = msg.sender;
    }

    // ------------------------------------------------------------------ ISSUE
    function issue(bytes16 assetId, address to, string calldata film) external {
        require(msg.sender == issuer, "only issuer can issue");
        require(assetId != bytes16(0), "empty asset id");
        require(to != address(0), "zero owner");
        require(tickets[assetId].status == Status.NONE, "asset id already exists");

        tickets[assetId] = Ticket(to, Status.ACTIVE, 0, film);
        ids.push(assetId);
        emit Issued(assetId, to, film);
    }

    // --------------------------------------------------------------- TRANSFER
    function transfer(bytes16 assetId, address to) external {
        Ticket storage t = tickets[assetId];
        require(t.status != Status.NONE, "unknown asset");
        require(t.status == Status.ACTIVE, "asset already redeemed");
        require(msg.sender == t.owner, "only owner can transfer");
        require(to != address(0), "zero recipient");

        address from = t.owner;
        t.owner = to;
        t.nonce += 1;
        emit Transferred(assetId, from, to);
    }

    // ----------------------------------------------------------------- REDEEM
    function redeem(bytes16 assetId) external {
        Ticket storage t = tickets[assetId];
        require(t.status != Status.NONE, "unknown asset");
        require(t.status == Status.ACTIVE, "asset already redeemed");
        require(msg.sender == t.owner, "only owner can redeem");

        t.status = Status.REDEEMED;
        t.nonce += 1;
        emit Redeemed(assetId, t.owner);
    }

    // ------------------------------------------------------------------ views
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

    function allAssets() external view returns (bytes16[] memory) {
        return ids;
    }
}