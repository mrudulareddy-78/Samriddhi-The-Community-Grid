// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./Governed.sol";

/// @title InsuranceClaims – references linking insurance claims to verified incidents and evidence.
contract InsuranceClaims is Governed {
    struct Claim {
        string claimRef;
        string incidentRef;
        bytes32 evidenceHash;
        string status;   // submitted | under_review | approved | rejected
        uint64 createdAt;
        uint64 updatedAt;
    }

    mapping(bytes32 => Claim) private claims;
    uint256 public claimCount;

    event ClaimRegistered(bytes32 indexed key, string claimRef, string incidentRef, bytes32 evidenceHash,
                          bytes32 auditHash, uint64 timestamp);
    event ClaimStatusUpdated(bytes32 indexed key, string claimRef, string status, bytes32 auditHash, uint64 timestamp);

    function registerClaim(string calldata claimRef, string calldata incidentRef, bytes32 evidenceHash,
                           bytes32 auditHash) external onlyWriter {
        bytes32 key = _key(claimRef);
        require(claims[key].createdAt == 0, "InsuranceClaims: claim exists");
        claims[key] = Claim(claimRef, incidentRef, evidenceHash, "submitted", uint64(block.timestamp),
                            uint64(block.timestamp));
        claimCount += 1;
        emit ClaimRegistered(key, claimRef, incidentRef, evidenceHash, auditHash, uint64(block.timestamp));
    }

    function updateClaimStatus(string calldata claimRef, string calldata status, bytes32 auditHash)
        external onlyWriter {
        bytes32 key = _key(claimRef);
        require(claims[key].createdAt != 0, "InsuranceClaims: unknown claim");
        claims[key].status = status;
        claims[key].updatedAt = uint64(block.timestamp);
        emit ClaimStatusUpdated(key, claimRef, status, auditHash, uint64(block.timestamp));
    }

    function getClaim(string calldata claimRef) external view returns (Claim memory) {
        return claims[_key(claimRef)];
    }
}
