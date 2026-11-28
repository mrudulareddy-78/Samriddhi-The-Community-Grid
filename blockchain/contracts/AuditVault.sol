// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./Governed.sol";

/// @title AuditVault – anchors checkpoints (head hashes) of Samriddhi's local SHA-256 audit chain,
///        plus generic governance actions.
/// @notice Anchoring the head hash at sequence N commits to every local audit entry 1..N:
///         any later modification of those entries changes the recomputed head hash.
contract AuditVault is Governed {
    struct Checkpoint {
        uint256 seq;
        bytes32 headHash;
        uint64 timestamp;
    }

    Checkpoint[] private checkpoints;
    mapping(uint256 => bytes32) public headHashAtSeq;

    event CheckpointAnchored(uint256 indexed index, uint256 seq, bytes32 headHash, uint64 timestamp);
    event GovernanceAction(string action, string entityRef, bytes32 auditHash, uint64 timestamp);

    function anchorCheckpoint(uint256 seq, bytes32 headHash) external onlyWriter {
        if (checkpoints.length > 0) {
            require(seq > checkpoints[checkpoints.length - 1].seq, "AuditVault: seq must increase");
        }
        checkpoints.push(Checkpoint(seq, headHash, uint64(block.timestamp)));
        headHashAtSeq[seq] = headHash;
        emit CheckpointAnchored(checkpoints.length - 1, seq, headHash, uint64(block.timestamp));
    }

    function recordGovernanceAction(string calldata action, string calldata entityRef, bytes32 auditHash)
        external onlyWriter {
        emit GovernanceAction(action, entityRef, auditHash, uint64(block.timestamp));
    }

    function verifyCheckpoint(uint256 seq, bytes32 headHash) external view returns (bool) {
        return headHashAtSeq[seq] != bytes32(0) && headHashAtSeq[seq] == headHash;
    }

    function checkpointCount() external view returns (uint256) {
        return checkpoints.length;
    }

    function latestCheckpoint() external view returns (Checkpoint memory) {
        require(checkpoints.length > 0, "AuditVault: no checkpoints");
        return checkpoints[checkpoints.length - 1];
    }
}
