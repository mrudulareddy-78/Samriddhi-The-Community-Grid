// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./Governed.sol";

/// @title EscalationLog – append-only log of incident escalations (automatic or manual).
contract EscalationLog is Governed {
    struct Escalation {
        string incidentRef;
        uint8 level;
        string trigger;      // "sla_engine" | "manual"
        bytes32 reasonHash;
        bytes32 auditHash;
        uint64 timestamp;
    }

    Escalation[] private escalations;
    mapping(bytes32 => uint8) public highestLevel;

    event Escalated(uint256 indexed index, string incidentRef, uint8 level, string trigger,
                    bytes32 reasonHash, bytes32 auditHash, uint64 timestamp);

    function logEscalation(string calldata incidentRef, uint8 level, string calldata trigger,
                           bytes32 reasonHash, bytes32 auditHash) external onlyWriter {
        require(level >= 1 && level <= 5, "EscalationLog: invalid level");
        escalations.push(Escalation(incidentRef, level, trigger, reasonHash, auditHash, uint64(block.timestamp)));
        bytes32 k = _key(incidentRef);
        if (level > highestLevel[k]) highestLevel[k] = level;
        emit Escalated(escalations.length - 1, incidentRef, level, trigger, reasonHash, auditHash,
                       uint64(block.timestamp));
    }

    function escalationCount() external view returns (uint256) {
        return escalations.length;
    }

    function getEscalation(uint256 index) external view returns (Escalation memory) {
        return escalations[index];
    }
}
