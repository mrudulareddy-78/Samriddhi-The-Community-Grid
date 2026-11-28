# Samriddhi smart contracts

* `contracts/` – Solidity 0.8.24 sources: `Governed` (access-control base), `IncidentRegistry`, `VendorRegistry`,
  `SLAPolicy`, `EscalationLog`, `ComplianceTracker`, `InsuranceClaims`, `AuditVault`.
* `artifacts/` – compiled ABI + bytecode (solc 0.8.24, optimizer 200 runs, EVM `paris`). These are what the
  Python backend uses, so **Node.js is not required**.
* `compile.js` – optional recompilation: `npm install solc@0.8.24` then `node compile.js`.
* Deployment: see README §5.2 (`python scripts/deploy_contracts.py`).
