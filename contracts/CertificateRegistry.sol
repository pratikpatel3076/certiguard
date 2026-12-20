// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title CertiGuard certificate registry
/// @notice Stores SHA-256 fingerprints of certificates. Only approved issuers
///         can register or revoke; anyone can verify. No personal data is
///         stored on chain, only the 32-byte hash.
contract CertificateRegistry {
    struct Record {
        address issuer;
        uint64 issuedAt;   // block timestamp; 0 means "not registered"
        bool revoked;
    }

    address public owner;
    mapping(address => bool) public issuers;
    mapping(bytes32 => Record) private records;

    event IssuerAdded(address indexed issuer);
    event IssuerRemoved(address indexed issuer);
    event CertificateStored(bytes32 indexed certHash, address indexed issuer, uint64 issuedAt);
    event CertificateRevoked(bytes32 indexed certHash, address indexed by);

    modifier onlyOwner() {
        require(msg.sender == owner, "Not the owner");
        _;
    }

    modifier onlyIssuer() {
        require(issuers[msg.sender], "Not an approved issuer");
        _;
    }

    constructor() {
        owner = msg.sender;
        issuers[msg.sender] = true;
        emit IssuerAdded(msg.sender);
    }

    function addIssuer(address issuer) external onlyOwner {
        issuers[issuer] = true;
        emit IssuerAdded(issuer);
    }

    function removeIssuer(address issuer) external onlyOwner {
        issuers[issuer] = false;
        emit IssuerRemoved(issuer);
    }

    function storeCertificateHash(bytes32 certHash) external onlyIssuer {
        _store(certHash);
    }

    /// @notice Batch issuance: anchors many certificates in one transaction.
    function storeCertificateHashes(bytes32[] calldata certHashes) external onlyIssuer {
        for (uint256 i = 0; i < certHashes.length; i++) {
            _store(certHashes[i]);
        }
    }

    function _store(bytes32 certHash) private {
        require(records[certHash].issuedAt == 0, "Certificate already registered");
        uint64 nowTs = uint64(block.timestamp);
        records[certHash] = Record(msg.sender, nowTs, false);
        emit CertificateStored(certHash, msg.sender, nowTs);
    }

    function revokeCertificate(bytes32 certHash) external {
        Record storage r = records[certHash];
        require(r.issuedAt != 0, "Certificate not registered");
        require(msg.sender == r.issuer || msg.sender == owner, "Not allowed to revoke");
        r.revoked = true;
        emit CertificateRevoked(certHash, msg.sender);
    }

    /// @return true if the hash is registered and not revoked.
    function verifyCertificateHash(bytes32 certHash) external view returns (bool) {
        Record storage r = records[certHash];
        return r.issuedAt != 0 && !r.revoked;
    }

    function getCertificate(bytes32 certHash)
        external
        view
        returns (address issuer, uint64 issuedAt, bool revoked)
    {
        Record storage r = records[certHash];
        return (r.issuer, r.issuedAt, r.revoked);
    }
}
