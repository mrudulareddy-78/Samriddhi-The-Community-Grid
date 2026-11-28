// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./Governed.sol";

/// @title VendorRegistry – vendor registration and incident assignment records.
contract VendorRegistry is Governed {
    struct Vendor {
        string code;
        string categories;
        bool active;
        uint64 registeredAt;
        uint32 assignments;
    }

    mapping(bytes32 => Vendor) private vendors;
    bytes32[] public vendorKeys;

    event VendorRegistered(bytes32 indexed key, string code, string categories, uint64 timestamp);
    event VendorStatusChanged(bytes32 indexed key, string code, bool active, uint64 timestamp);
    event VendorAssigned(bytes32 indexed vendorKey, string vendorCode, string incidentRef,
                         uint64 slaDeadline, bytes32 auditHash, uint64 timestamp);

    function registerVendor(string calldata code, string calldata categories) external onlyWriter {
        bytes32 key = _key(code);
        Vendor storage v = vendors[key];
        if (v.registeredAt == 0) {
            vendorKeys.push(key);
            v.code = code;
            v.registeredAt = uint64(block.timestamp);
        }
        v.categories = categories;
        v.active = true;
        emit VendorRegistered(key, code, categories, uint64(block.timestamp));
    }

    function setVendorActive(string calldata code, bool active) external onlyWriter {
        bytes32 key = _key(code);
        require(vendors[key].registeredAt != 0, "VendorRegistry: unknown vendor");
        vendors[key].active = active;
        emit VendorStatusChanged(key, code, active, uint64(block.timestamp));
    }

    /// @notice Records an assignment. Unknown vendors are registered implicitly so that an
    ///         assignment record is never lost; their categories can be set later.
    function recordAssignment(string calldata incidentRef, string calldata vendorCode, uint64 slaDeadline,
                              bytes32 auditHash) external onlyWriter {
        bytes32 key = _key(vendorCode);
        Vendor storage v = vendors[key];
        if (v.registeredAt == 0) {
            vendorKeys.push(key);
            v.code = vendorCode;
            v.active = true;
            v.registeredAt = uint64(block.timestamp);
            emit VendorRegistered(key, vendorCode, "", uint64(block.timestamp));
        }
        require(v.active, "VendorRegistry: vendor inactive");
        v.assignments += 1;
        emit VendorAssigned(key, vendorCode, incidentRef, slaDeadline, auditHash, uint64(block.timestamp));
    }

    function getVendor(string calldata code) external view returns (Vendor memory) {
        return vendors[_key(code)];
    }

    function vendorCount() external view returns (uint256) {
        return vendorKeys.length;
    }
}
