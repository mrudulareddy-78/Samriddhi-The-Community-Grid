// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title Governed – shared owner / authorised-writer access control for Samriddhi contracts.
/// @notice The Samriddhi backend wallet is the owner and default writer. Additional writers
///         (e.g. a second RWA node or an insurer's signer) can be authorised by the owner.
abstract contract Governed {
    address public owner;
    mapping(address => bool) public writers;

    event WriterUpdated(address indexed account, bool allowed);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    modifier onlyOwner() {
        require(msg.sender == owner, "Governed: caller is not the owner");
        _;
    }

    modifier onlyWriter() {
        require(writers[msg.sender], "Governed: caller is not an authorised writer");
        _;
    }

    constructor() {
        owner = msg.sender;
        writers[msg.sender] = true;
        emit OwnershipTransferred(address(0), msg.sender);
        emit WriterUpdated(msg.sender, true);
    }

    function setWriter(address account, bool allowed) external onlyOwner {
        require(account != address(0), "Governed: zero address");
        writers[account] = allowed;
        emit WriterUpdated(account, allowed);
    }

    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "Governed: zero address");
        emit OwnershipTransferred(owner, newOwner);
        writers[newOwner] = true;
        owner = newOwner;
    }

    function _key(string calldata s) internal pure returns (bytes32) {
        return keccak256(bytes(s));
    }
}
