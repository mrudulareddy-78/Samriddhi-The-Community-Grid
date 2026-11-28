// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./Governed.sol";

/// @title IncidentRegistry – records incident stamping (RWA verification) and lifecycle events.
/// @dev Only hashes and short identifiers are stored on-chain; no personal data.
contract IncidentRegistry is Governed {
    struct IncidentRecord {
        string ref;
        string communityCode;
        string severity;
        bytes32 evidenceHash;   // SHA-256 of the evidence set at stamping time
        bytes32 lastAuditHash;  // hash of the latest linked local audit entry
        string lastEvent;
        uint64 stampedAt;
        uint64 updatedAt;
        uint32 eventCount;
    }

    mapping(bytes32 => IncidentRecord) private records;
    bytes32[] public incidentKeys;

    event IncidentStamped(bytes32 indexed key, string ref, string communityCode, string severity,
                          bytes32 evidenceHash, bytes32 auditHash, uint64 timestamp);
    event LifecycleEvent(bytes32 indexed key, string ref, string eventType, bytes32 dataHash,
                         bytes32 auditHash, uint64 timestamp);

    function stampIncident(string calldata ref, string calldata communityCode, string calldata severity,
                           bytes32 evidenceHash, bytes32 auditHash) external onlyWriter {
        require(bytes(ref).length > 0, "IncidentRegistry: empty ref");
        bytes32 key = _key(ref);
        IncidentRecord storage r = records[key];
        require(r.stampedAt == 0, "IncidentRegistry: incident already stamped");
        incidentKeys.push(key);
        r.ref = ref;
        r.communityCode = communityCode;
        r.severity = severity;
        r.evidenceHash = evidenceHash;
        r.lastAuditHash = auditHash;
        r.lastEvent = "STAMPED";
        r.stampedAt = uint64(block.timestamp);
        r.updatedAt = uint64(block.timestamp);
        r.eventCount = 1;
        emit IncidentStamped(key, ref, communityCode, severity, evidenceHash, auditHash, uint64(block.timestamp));
    }

    function recordLifecycleEvent(string calldata ref, string calldata eventType, bytes32 dataHash,
                                  bytes32 auditHash) external onlyWriter {
        bytes32 key = _key(ref);
        IncidentRecord storage r = records[key];
        require(r.stampedAt != 0, "IncidentRegistry: incident not stamped");
        r.lastEvent = eventType;
        r.lastAuditHash = auditHash;
        r.updatedAt = uint64(block.timestamp);
        r.eventCount += 1;
        emit LifecycleEvent(key, ref, eventType, dataHash, auditHash, uint64(block.timestamp));
    }

    function getIncident(string calldata ref) external view returns (IncidentRecord memory) {
        return records[_key(ref)];
    }

    function isStamped(string calldata ref) external view returns (bool) {
        return records[_key(ref)].stampedAt != 0;
    }

    function incidentCount() external view returns (uint256) {
        return incidentKeys.length;
    }
}
