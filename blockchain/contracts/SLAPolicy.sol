// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./Governed.sol";

/// @title SLAPolicy – community SLA policies (hours per severity) and SLA breach records.
contract SLAPolicy is Governed {
    // keccak(communityCode) => keccak(severity) => hours
    mapping(bytes32 => mapping(bytes32 => uint32)) private policyHours;
    mapping(bytes32 => uint32) public breachCountByCommunity;
    uint256 public totalBreaches;

    event PolicySet(string communityCode, string severity, uint32 hoursAllowed, bytes32 auditHash, uint64 timestamp);
    event SLABreached(string incidentRef, string communityCode, string severity, uint64 deadline,
                      bytes32 auditHash, uint64 timestamp);

    function setPolicy(string calldata communityCode, string calldata severity, uint32 hoursAllowed,
                       bytes32 auditHash) external onlyWriter {
        require(hoursAllowed > 0, "SLAPolicy: hours must be > 0");
        policyHours[_key(communityCode)][_key(severity)] = hoursAllowed;
        emit PolicySet(communityCode, severity, hoursAllowed, auditHash, uint64(block.timestamp));
    }

    function getPolicy(string calldata communityCode, string calldata severity) external view returns (uint32) {
        return policyHours[_key(communityCode)][_key(severity)];
    }

    function recordBreach(string calldata incidentRef, string calldata communityCode, string calldata severity,
                          uint64 deadline, bytes32 auditHash) external onlyWriter {
        breachCountByCommunity[_key(communityCode)] += 1;
        totalBreaches += 1;
        emit SLABreached(incidentRef, communityCode, severity, deadline, auditHash, uint64(block.timestamp));
    }

    function breachesFor(string calldata communityCode) external view returns (uint32) {
        return breachCountByCommunity[_key(communityCode)];
    }
}
