// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./Governed.sol";

/// @title ComplianceTracker – hashes of compliance records (fire, electrical, lift, infrastructure).
/// @notice Records evidence that documentation exists and was reviewed. It does NOT certify
///         legal or regulatory compliance.
contract ComplianceTracker is Governed {
    struct Record {
        string communityCode;
        string recordType;
        string status;       // open | documented | reviewed
        bytes32 documentHash;
        uint64 updatedAt;
        uint32 revisions;
    }

    mapping(uint256 => Record) private records;
    uint256 public recordCount;

    event ComplianceRecorded(uint256 indexed recordId, string communityCode, string recordType, string status,
                             bytes32 documentHash, bytes32 auditHash, uint64 timestamp);

    function recordCompliance(uint256 recordId, string calldata communityCode, string calldata recordType,
                              string calldata status, bytes32 documentHash, bytes32 auditHash) external onlyWriter {
        Record storage r = records[recordId];
        if (r.revisions == 0) recordCount += 1;
        r.communityCode = communityCode;
        r.recordType = recordType;
        r.status = status;
        r.documentHash = documentHash;
        r.updatedAt = uint64(block.timestamp);
        r.revisions += 1;
        emit ComplianceRecorded(recordId, communityCode, recordType, status, documentHash, auditHash,
                                uint64(block.timestamp));
    }

    function getRecord(uint256 recordId) external view returns (Record memory) {
        return records[recordId];
    }
}
