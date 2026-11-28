---
title: "SAMRIDDHI – THE COMMUNITY GRID"
subtitle: "An AI-Assisted, Blockchain-Ready Incident Management Platform for Indian Residential Communities – Project Report"
---

# Abstract

Resident Welfare Associations (RWAs) and apartment complexes in India still manage maintenance and civic complaints through WhatsApp groups, phone calls and paper registers. Complaints get lost, nobody clearly owns them, deadlines cannot be enforced, and the records cannot be trusted by auditors or insurers. **Samriddhi – The Community Grid** is a full-stack web platform that digitises the complete incident lifecycle: residents report incidents with photographic evidence; an AI module validates the image against the chosen category; the RWA administrator verifies ("stamps") the incident; a category-matched vendor is assigned; a severity-based Service Level Agreement (SLA) deadline is monitored by a background engine that records breaches and escalates automatically; vendors submit resolution evidence; and the administrator approves closure. Every governance action is written to a SHA-256 hash-chained audit trail, and the same events can be anchored on the Polygon Amoy testnet through seven Solidity smart contracts. The system supports six stakeholder roles (resident, RWA admin, PMC portfolio manager, vendor, auditor, insurer) with federated, backend-enforced data scopes across multiple communities. It provides dashboards with live-computed KPIs and charts, vendor performance analytics, compliance and insurance registers, CSV/PDF reporting, and an interactive ArchiMate model covering all six layers. The implementation runs entirely offline on a Windows laptop (Python, Flask, SQLite and a vanilla JavaScript single-page application). CLIP inference, Polygon and IPFS pinning are optional, and the interface states truthfully whenever a fallback is in use. The repository includes 35 automated tests, all passing, two browser end-to-end tests, and a seeded demonstration dataset generated through the real workflow engine.

# 1. Introduction

Urban India has a rapidly growing number of gated communities and apartment complexes, typically governed by an elected RWA and often supported by a Property Management Company (PMC) that manages several communities. Day-to-day life in these communities depends on shared infrastructure: water supply and plumbing, drainage, sewage treatment, lifts, electrical distribution and DG sets, fire-safety equipment, waste collection, internal roads and parking. Failures in this infrastructure range from inconvenient (a broken street light) to dangerous (sparking switchboards, blocked fire exits, people trapped in lifts).

The handling of such incidents is usually informal. A resident posts a photo in a WhatsApp group, a committee member forwards it to a vendor, and progress is tracked, if at all, in someone's memory or a register. This project designs and implements a platform that brings accountability, transparency and verifiability to that process without requiring expensive infrastructure or technical expertise from the community.

# 2. Problem Statement

1. **No single source of truth.** Complaints are scattered across chat groups, calls and registers; duplicates and lost complaints are common.
2. **No accountability for deadlines.** There are no agreed resolution times, no measurement of vendor performance and no systematic escalation.
3. **Unverifiable evidence.** Photos are not linked to incidents in a tamper-evident way; anyone can edit a register after the fact; insurers and auditors cannot rely on the records.
4. **No validation of submissions.** Irrelevant, mismatched or re-used photos waste committee time.
5. **No multi-community oversight.** A PMC managing several communities cannot compare performance or detect recurring infrastructure problems.
6. **Compliance documentation is fragmented.** Fire, electrical and lift safety records are not linked to incidents and their resolution evidence.

# 3. Project Objectives

* O1 – Digitise the complete incident lifecycle with backend-enforced states and role-specific actions.
* O2 – Provide AI-assisted image validation and category/severity suggestions without a custom training dataset, keeping a human in control.
* O3 – Enforce SLAs with automatic deadline calculation, breach detection and multi-level escalation.
* O4 – Make governance records tamper-evident (local hash chain) and optionally publicly anchored (Polygon Amoy smart contracts).
* O5 – Manage evidence with content hashes / IPFS-style content identifiers, before-and-after records and integrity verification.
* O6 – Support federated governance across multiple communities and PMCs.
* O7 – Provide analytics computed from real records: KPIs, charts, vendor performance, recurring issues.
* O8 – Support compliance and insurance stakeholders with organised, verifiable documentation.
* O9 – Model the enterprise architecture across all six ArchiMate layers, consistent with the implementation.
* O10 – Run easily on a normal Windows laptop with no mandatory accounts or paid services.

# 4. Existing System and Its Limitations

| Existing practice | Limitation |
|---|---|
| WhatsApp groups | No ownership or status; messages scroll away; no structured data; privacy issues |
| Paper complaint registers | Editable, illegible, not searchable; no analytics |
| Phone calls to facility manager | No record; depends on individuals |
| Spreadsheets maintained by committee | Manual, inconsistent, no evidence linkage, no access control |
| Generic ticketing tools | Not designed for RWA roles, community federation, SLA escalation to PMCs, or evidence integrity; usually paid and cloud-hosted |

# 5. Proposed System

Samriddhi is a role-based web platform with:

* a **resident portal** for reporting with photos, AI preview, tracking, notifications and reopening;
* an **RWA operations console** with a verification queue, stamping, vendor dispatch, SLA monitoring, compliance and claims;
* a **vendor portal** for accepting work, progress updates and resolution evidence;
* a **PMC portfolio view** comparing communities, vendors and recurring problems;
* **auditor and insurer** read-only views with integrity verification;
* an **AI validation module** (CLIP zero-shot with an honest fallback);
* an **SLA engine** with automatic escalation;
* a **hash-chained audit trail** with optional **Polygon Amoy** anchoring through seven smart contracts;
* **evidence management** with SHA-256, CIDv1 and optional Pinata pinning;
* an **interactive ArchiMate model** of the system.

# 6. System Architecture

## 6.1 Logical architecture

```
 Browser (SPA: role dashboards, forms, charts, ArchiMate viewer)
        │  HTTPS-ready REST/JSON + multipart uploads, Bearer token
        ▼
 Flask REST API  ── routes/core.py · routes/incidents.py · routes/governance.py
        │
        ├── auth.py ............ password hashing, signed tokens, role scopes (federation)
        ├── workflow.py ........ incident state machine (16 actions) ──┐
        ├── ai/classifier.py ... CLIP zero-shot | heuristic fallback   │ every transition:
        ├── sla.py ............. deadline engine, breaches, escalation │  history row
        ├── evidence.py ........ validation, SHA-256, CID, pHash        │  + audit.append()
        ├── audit.py ........... SHA-256 hash chain + verifier  ◄──────┘  + chain.record()
        ├── blockchain.py ...... queue → web3 worker → 7 contracts (optional)
        ├── analytics.py ....... KPIs, trends, vendor ratings, hotspots
        └── records.py ......... compliance, claims, vendors, checkpoints
        │
        ▼
 SQLite (data/samriddhi.db, WAL)      Local files (data/uploads)
        │ optional                            │ optional
        ▼                                     ▼
 Polygon Amoy (7 Solidity contracts)   Pinata / IPFS
```

Background threads run the SLA engine (every 60 s), the blockchain sender (when enabled) and the IPFS pinner (when enabled). A global write lock serialises write workflows so that the audit hash chain stays strictly sequential.

## 6.2 Deployment architecture

The default deployment is a single Windows laptop: Python 3.10+ runs the Flask server on `localhost:5000`; the SQLite file and evidence files live under `data/`; the browser loads the SPA from the same server (Chart.js is vendored, so no CDN is needed). Optional nodes are a CPU PyTorch runtime for CLIP, the Polygon Amoy RPC endpoint and the Pinata API, all switched on through `.env` without code changes.

## 6.3 Technology selection

Python/Flask was chosen for a small dependency footprint (only Flask and Pillow are required) and easy Windows installation. SQLite gives a persistent, zero-administration single database. A vanilla ES-module SPA avoids a Node build chain. CLIP (HuggingFace transformers) enables zero-shot classification without labelled data. Solidity contracts were compiled with solc 0.8.24, and their ABIs and bytecode ship with the project, so no blockchain toolchain is needed to run or deploy.

# 7. Stakeholder Analysis

| Stakeholder | Interests | Responsibilities in Samriddhi | Access |
|---|---|---|---|
| Resident | Quick, visible resolution; voice when unsatisfied | Report with evidence, provide information, verify fixes, reopen | Own incidents; community aggregates |
| RWA Admin (Stamper) | Efficient triage, vendor accountability, compliance | Verify/stamp, reject, request info, assign, set SLA policy, approve, escalate, compliance, claims | Own community |
| PMC / Portfolio Manager | Consistent service across communities; early warning | Monitor portfolio SLA, vendor performance, recurring issues, escalations; review compliance | Communities of own PMC |
| Vendor / Resolver | Clear work orders, fair performance measurement | Accept/decline, update progress, upload resolution evidence within SLA | Incidents assigned to the vendor |
| Auditor | Trustworthy, complete records | Verify audit chain and evidence, review compliance, anchor checkpoints | Read-only, all communities |
| Insurer | Verified evidence for claims | Review eligible records, decide on claim references | Read-only eligible records, own claims |

# 8. Functional Requirements

| ID | Requirement | Implementation |
|---|---|---|
| FR1 | Users register (residents) and log in; roles determine navigation and permissions | `routes/core.py`, `auth.py` |
| FR2 | Residents report incidents with title, category, location, description, severity (optional), up to 5 files | `POST /api/incidents` |
| FR3 | AI validates images, suggests category and severity, flags mismatch, irrelevant or duplicate images; preview before submission | `ai/classifier.py`, `/api/ai/analyze` |
| FR4 | RWA admin verifies (stamps), rejects or requests information; sets final category, severity and SLA | workflow actions |
| FR5 | Admin assigns category-matched vendors; vendor accepts or declines with reason | `assign`, `accept`, `decline` |
| FR6 | Vendor posts progress and submits mandatory resolution evidence | `progress`, `resolve` |
| FR7 | Admin approves (closes) or returns resolution; resident or admin can reopen | `approve`, `reject_resolution`, `reopen` |
| FR8 | SLA deadlines from per-community policy; breach detection; escalation L1–L3; manual escalation | `sla.py` |
| FR9 | Every important transition recorded with previous/new status, actor, time, comment, evidence and audit hash | `workflow.record_step` |
| FR10 | Tamper-evident audit trail with verification; optional blockchain anchoring and ledger view | `audit.py`, `blockchain.py` |
| FR11 | Evidence stored with uploader, time, kind, SHA-256, CID; integrity verification | `evidence.py` |
| FR12 | Vendor management with computed performance statistics | `analytics.vendor_performance` |
| FR13 | Dashboards with KPIs, charts and filters; PMC portfolio; recurring problems | `analytics.py` |
| FR14 | Compliance register and insurance claim references | `records.py` |
| FR15 | CSV exports and printable reports | `/api/reports/*.csv`, print CSS |
| FR16 | ArchiMate architecture section | `frontend/js/pages/architecture.js` |

# 9. Non-Functional Requirements

| Category | Requirement | How it is met |
|---|---|---|
| Usability | Enterprise-grade, consistent, responsive UI | Design system in `app.css`, role navigation, card/table views, toasts, modals, empty/error states |
| Security | No plain-text passwords; backend authorisation; secure uploads | PBKDF2-SHA256 (260,000 iterations, salt); signed expiring tokens with revocation; SQL scopes; magic-byte and Pillow validation; signed evidence URLs; CSP/security headers; rate-limited login; parameterised SQL |
| Integrity | Detect any modification of governance records | SHA-256 hash chain, full and per-entry verification, checkpoint anchoring |
| Honesty | Never present fallbacks as real AI or blockchain | Engine/network labels in data and UI; no fake hashes or metrics |
| Portability | Run on Windows without extra accounts | Python + 2 packages; `.bat` scripts; pathlib; UTF-8 I/O |
| Maintainability | Modular code; one backend, one frontend, one DB | Separate modules per concern; documented API |
| Performance | Responsive on a laptop | Seeding ~5 s; heuristic AI ~5–10 ms per image; indexed queries |
| Extensibility | Add communities, vendors, chains, AI models | Data-driven communities; `.env` switches; contract addresses from a deployment file |

# 10. Module Descriptions

**Authentication & RBAC (`auth.py`, `routes/core.py`).** Passwords are hashed with Werkzeug's PBKDF2-SHA256. Login returns an `itsdangerous`-signed token containing the user ID and a token version; changing the password or "sign out all devices" increments the version and invalidates old tokens. `incident_scope()` returns an SQL predicate per role. It is used by every list, detail, action, export and analytics query, so federation is enforced in the backend.

**Workflow engine (`workflow.py`).** An `ACTIONS` table defines, for each of the 16 actions, the allowed source statuses and a permission predicate (e.g. "admin of this incident's community", "vendor with a *pending* assignment on this incident"). `perform_action()` checks permission (403) and state (409) before calling the handler. `record_step()` atomically updates the incident, appends an audit entry, writes the history row linked to the audit entry, adds a chain record for governance events and sends notifications.

**AI validation (`ai/classifier.py`).** See §11.

**SLA engine (`sla.py`).** Deadlines start at stamping (or reopen/first assignment), using the community's policy for the incident's severity. The engine selects SLA-active incidents whose deadline has passed. On first detection it writes an `sla_breaches` row, logs `SLA_BREACHED` (SLAPolicy.recordBreach) and escalates to level 1. It then raises the level by one for each further full SLA period overdue, up to level 3. Level ≥ 2 and manual escalations notify the PMC. The UI shows on-track / at-risk (< 25 % of the SLA left) / overdue chips with a live countdown.

**Evidence store (`evidence.py`).** See §13.

**Audit chain (`audit.py`) and chain connector (`blockchain.py`).** See §12.

**Analytics (`analytics.py`).** All statistics are computed at request time from the stored records. Definitions: *SLA compliance* = incidents resolved on or before the deadline ÷ (incidents resolved with a deadline + SLA-active incidents already past the deadline). *Average resolution* = mean(resolved_at − created_at). *Vendor rating* = 5 × (0.60 × SLA compliance + 0.25 × (1 − reopen rate) + 0.15 × acceptance rate). Recurring problems are category + location combinations reported at least twice in 180 days.

**Records (`records.py`).** Compliance records (open → documented → reviewed) are auto-filed on closure of fire, electrical, lift and significant infrastructure incidents. Insurance claim references store the SHA-256 of the incident's evidence set and allow the named insurer to record a decision. Vendor registration/updates and audit checkpoints are also handled here, each audited and mapped to its contract.

**Frontend (`frontend/`).** A hash-routed single-page application with 17 page modules, shared components (AI panel, lifecycle progress), Chart.js charts, a reusable sortable table, file picker with previews, modals and a notification dropdown.

# 11. AI Implementation

**Goal.** Validate that an uploaded photo plausibly shows the selected type of problem, suggest the best category and a severity, and flag suspicious submissions, without collecting a labelled dataset.

**CLIP zero-shot engine.** The model `openai/clip-vit-base-patch32` is loaded locally through HuggingFace `transformers` (CPU). At load time the text encoder embeds:

* 2–4 descriptive prompts per incident category (e.g. "a photo of water leaking from a pipe", "a photo of sewage overflowing from a manhole", "a photo of an elevator with an out of order sign"; 40 category prompts in total),
* 7 "irrelevant image" prompts (selfie, screenshot, food, meme, blank image, document, landscape),
* hazard prompts ("fire with flames and smoke", "sparks from electrical wires", "severe flood", "collapsed structure") and "minor" prompts.

For each image the normalised image embedding is compared with all prompt embeddings (scaled cosine similarity = CLIP logits). Prompt logits are aggregated per class with log-sum-exp, and a softmax over the 13 categories plus "irrelevant" gives probabilities. The engine reports P(irrelevant), the best-matching prompt, the top categories, a combined score (75 % image, 25 % description keywords), relevance, an image-vs-selected mismatch flag (selected category outside the top 3 and below 12 %), and hazard-based severity adjustment.

**Heuristic fallback (clearly labelled "NOT CLIP").** When torch, transformers or the weights are unavailable (or inference fails), the system uses: a keyword classifier over title (weighted ×2) and description that ignores location phrases such as "near the lift lobby"; weak colour/texture statistics (fractions of blue, brown, red, grey, dark pixels and edge density), weighted at only 15 %; and image-quality checks. Confidence is capped at 0.65 and the reason for the fallback is shown.

**Checks common to both engines.** Duplicate/reused-photo detection against all stored evidence (exact SHA-256 or 64-bit difference-hash within Hamming distance 5); text-vs-category mismatch; low resolution, blank, too dark or overexposed images; keyword-based severity estimation (e.g. "spark", "smoke", "trapped" → critical) with stated reasons.

**Human control.** The result is shown to the resident (preview and after submission) and to the admin in the queue, card badges, detail page and stamping dialog. The admin chooses the final category and severity, and the audit payload records whether the AI suggestion was overridden.

**Verification status.** The CLIP code path was tested with a numerical stand-in backend (`tests/test_clip_logic.py`). Real CLIP weights could not be downloaded in the build environment, so **no CLIP accuracy is claimed**. The seeded demo data was generated in fallback mode and is labelled `heuristic-fallback`.

# 12. Blockchain Implementation

**Local tamper-evident chain.** Each audit entry stores `seq`, action, entity, incident, community, actor, canonical JSON payload, timestamp, `prev_hash` and `hash = SHA-256(prev_hash ‖ canonical_json(entry))`. `verify_chain()` recomputes every hash and reports the first broken sequence number, distinguishing modified content, broken links and gaps (deletion or reordering). Auditors can verify the whole chain or a single entry, and anchor a checkpoint (the head hash at sequence N).

**Smart contracts (Solidity 0.8.24).** All inherit `Governed` (owner + authorised writers):

| Contract | Key functions | Samriddhi events |
|---|---|---|
| IncidentRegistry | `stampIncident`, `recordLifecycleEvent`, `getIncident`, `isStamped` | stamping; resolution submitted; resolution approved; reopened |
| VendorRegistry | `registerVendor`, `setVendorActive`, `recordAssignment` | vendor registration and status; assignment with SLA deadline |
| SLAPolicy | `setPolicy`, `getPolicy`, `recordBreach` | SLA policy changes; SLA breaches |
| EscalationLog | `logEscalation`, `getEscalation` | automatic/manual escalations |
| ComplianceTracker | `recordCompliance`, `getRecord` | compliance records and reviews (document hash) |
| InsuranceClaims | `registerClaim`, `updateClaimStatus` | claim references with evidence hash |
| AuditVault | `anchorCheckpoint`, `verifyCheckpoint`, `recordGovernanceAction` | audit-chain checkpoints |

Only identifiers and hashes go on-chain; no personal data is stored there. Each call carries the hash of the corresponding local audit entry, which links on-chain and off-chain records.

**Integration.** `chain.record()` inserts a `chain_records` row inside the same database transaction as the audit entry. In **local mode** (default) the row has network `local-hash-chain`, status `local-only` and **no transaction hash**, and the UI shows "LOCAL CHAIN ONLY". In **blockchain mode** (web3 installed, RPC URL, private key and deployment file present) the row is `queued`. A background worker builds, signs and sends the transaction (EIP-1559 fees), waits for the receipt, and stores the real transaction hash, block number and status (`confirmed`/`failed` with the revert reason). `scripts/deploy_contracts.py` deploys all seven contracts to Amoy and writes the addresses.

**Verification.** The contracts compile without errors. `tests/test_blockchain_evm.py` deploys them to an in-memory EVM (py-evm) and verifies mined workflow transactions, on-chain state linked to local audit hashes, access control, revert handling, and checkpoint anchoring with `verifyCheckpoint()`. Polygon Amoy itself was not contacted during development, so no Amoy transaction hashes are reported.

# 13. IPFS and Evidence Management

Uploads are limited to 5 files of up to 10 MB (JPG, PNG, WEBP, GIF, PDF). Each file is verified by extension, magic bytes (PDF) or full Pillow decoding (images), with a decompression-bomb guard. Files are stored under random names in `data/uploads`. For each file the system records uploader, role, timestamp, kind (report/before, info, progress, resolution/after), MIME type, size, SHA-256, a perceptual hash (images) and a **CIDv1** (raw codec, sha2-256 multihash, base32). A unit test confirms this CID matches the published IPFS CID for "hello world". It equals the IPFS CID for files ≤ 256 KiB added with raw leaves; for larger files it is a CID-formatted content hash. If `PINATA_JWT` is configured, a background worker pins the file and stores the CID returned by Pinata separately, together with a gateway link. Files are served only through short-lived, user-bound signed URLs after an authorisation check. The *Verify* action recomputes the SHA-256 and CID from disk and lists the audit entries that reference the hash. The SHA-256 of the incident's whole evidence set is included in stamping, resolution, approval and claim records (and the corresponding contract calls).

# 14. Database Design

SQLite with foreign keys enabled, WAL journalling, CHECK and UNIQUE constraints, and indexes on the main access paths. 19 tables:

| Table | Purpose / key columns |
|---|---|
| `roles` | the six roles (name, label, description) |
| `pmc_orgs` | PMC organisations |
| `communities` | code, name, city, address, blocks, units, `pmc_id` |
| `users` | name, unique email, PBKDF2 hash, role (FK), community / PMC / vendor links (CHECK constraints per role), token_version |
| `vendors`, `vendor_communities` | vendor master data; many-to-many with communities |
| `sla_policies` | (community, severity) → hours, UNIQUE, audited |
| `incidents` | ref, community, reporter, title, description, category, reported_category, location, severity, status, AI fields, vendor, SLA fields, escalation level, verification/resolution/closure timestamps, reopen count |
| `incident_history` | action, from/to status, actor, comment, evidence ids, `audit_id`, time |
| `evidence` | incident, uploader, kind, file metadata, sha256, phash, local_cid, ipfs_cid, ipfs_status |
| `vendor_assignments` | incident, vendor, assigned_by, status (pending/accepted/declined/completed/superseded), reason, timestamps |
| `sla_breaches` | incident, vendor, severity, deadline, detected_at, status at breach (UNIQUE incident+deadline) |
| `escalations` | incident, level, reason, trigger (sla_engine/manual), actor |
| `audit_log` | seq (UNIQUE), action, entity, actor, canonical payload, prev_hash, hash |
| `chain_records` | audit_id, contract, function, args, network, address, tx_hash, block, status, error |
| `compliance_records` | community, incident, type, title, status, due date, review data |
| `insurance_claims` | claim_ref, incident, insurer, policy, amount, status, notes |
| `notifications` | user, incident, message, level, read flag |
| `settings` | key/value (e.g. seed timestamp) |

**Seed data.** The seed replays scripted actions through the real workflow functions in chronological order with a simulated clock, running the real SLA engine every two simulated hours. It produces 112 incidents across 4 communities over ~6 months, about 1,150 audit entries, around 200 evidence files (synthetic, labelled images), and roughly 25–30 SLA breaches with their escalations. It also includes the story incidents used in the demonstration: complete closed lifecycle, verification queue items with AI flags, an overdue auto-escalated incident, a rejected incident, a more-information request, a reopened incident, a vendor decline and reassignment, and a manual escalation.

# 15. ArchiMate Architecture

The *Architecture* section of the application renders an interactive ArchiMate 3 model (85 elements, 117 typed relationships) in which each element names the file, table or endpoint that realises it:

* **Motivation** – stakeholders (6), drivers (WhatsApp complaints, no SLA accountability, low trust in records), goals (transparent lifecycle, resolution within SLA, tamper-evident governance, federated oversight), principles (human-in-the-loop AI, local-first, honest provenance labels), requirements (RBAC, evidence integrity, automated escalation, computed analytics).
* **Strategy** – capabilities (intake & AI validation, verification, dispatch, SLA monitoring, evidence, governance & audit, compliance & insurance, portfolio analytics), the Report → Verify → Resolve → Assure value stream, resources (CLIP model, vendor network).
* **Business** – processes (report, AI validation, verify & stamp, assign, execute & update, submit resolution, approve & close, reopen, SLA escalation, audit verification, claim processing), business services, business objects (incident, evidence, SLA policy, claim/compliance record).
* **Application** – components (SPA, REST API, Auth & RBAC, Workflow Engine, AI Validation, SLA Engine, Evidence Store, Audit Hash-Chain, Chain Connector, Analytics), application services, data objects (key tables).
* **Technology** – Windows laptop node, Python/Flask, SQLite, local file storage, PyTorch/Transformers, browser, Polygon Amoy with the 7 contracts, Pinata/IPFS.
* **Implementation & Migration** – work packages WP1–WP5, plateaus (Baseline: WhatsApp → Plateau 1: local-mode Samriddhi (this release) → Plateau 2: anchored & pinned → Target: multi-PMC production), gap and deliverable.

Users can toggle layers, zoom and pan, and click an element to highlight its relationships. The page also lists stakeholder responsibilities derived from the model's assignment relationships, and the implementation roadmap.

![ArchiMate model (all six layers)](screenshots/resident_architecture.jpg)

# 16. Implementation Details

* **Backend:** Python 3.10+, Flask 3.1; ~4,350 lines across 18 Python modules; three blueprints plus app routes with 51 endpoints (see `docs/API.md`). Uniform JSON error handling (`ApiError`), 413 handling, security headers.
* **Concurrency:** a process-wide re-entrant write lock around write workflows plus SQLite busy timeouts keeps the audit sequence gap-free; background workers use their own connections.
* **Frontend:** ~1,700 lines of ES modules, no build step; Chart.js 4 vendored; CSS design system with print styles.
* **Contracts:** ~400 lines of Solidity; `blockchain/compile.js` (solc-js 0.8.24, optimizer, `paris` EVM target) produces the bundled artifacts.
* **Windows delivery:** `setup.bat` (venv + dependencies + `.env`), `run.bat`, `reset_demo.bat`, `run_tests.bat`, `install_ai.bat`; `run.py` creates and seeds the database on first launch and opens the browser.

# 17. Testing

Testing combined automated unit/integration tests, smart-contract tests on a local EVM, browser end-to-end tests and manual checks. Full details are in `docs/TESTING.md`; raw output is in `docs/test_results.txt`.

| Suite | Count | Result |
|---|---|---|
| Authentication, password storage, RBAC and federation | 12 | 12 passed |
| Smart contracts on in-memory EVM (deploy, mined workflow tx, revert handling, checkpoint verification) | 4 | 4 passed |
| CLIP code path with stand-in backend | 3 | 3 passed |
| SLA, audit tamper/deletion detection, CID vector, AI fallback, analytics, vendor stats, CSV, compliance/claims | 11 | 11 passed |
| Workflow lifecycle, rejection/more-info, vendor decline, upload validation, evidence access/integrity | 5 | 5 passed |
| **Total (pytest)** | **35** | **35 passed, 0 failed** |
| Browser E2E lifecycle through real forms (Playwright) | 1 | passed |
| Browser smoke test, 6 roles, 39 pages + detail pages | 1 | 0 JavaScript errors |

Not tested: real CLIP weights, live Polygon Amoy, live Pinata, execution of the `.bat` files on Windows, and load/performance. These are listed openly in the limitations section.

# 18. Results and Screenshots

The application delivers every stage of the specified workflow, and the demonstration scenarios run from the seeded data. The figures below are from the seeded dataset at the time the screenshots were taken. They describe the demo data, not real-world performance.

![Landing page](screenshots/00_landing.jpg)

![Login with demo accounts](screenshots/00_login.jpg)

![Resident: report form with AI validation preview (labelled heuristic fallback)](screenshots/e2e_01_resident_ai_preview.jpg)

![RWA admin: verification queue](screenshots/e2e_03_admin_queue.jpg)

![RWA admin: stamping dialog – AI suggestion shown, human decides](screenshots/e2e_04_admin_stamp_modal.jpg)

![Vendor portal with computed performance](screenshots/e2e_06_vendor_portal.jpg)

![Closed incident with complete timeline, evidence and audit hashes](screenshots/e2e_08_admin_closed_timeline.jpg)

![RWA operations dashboard](screenshots/rwa_admin_dashboard.jpg)

![SLA & escalations](screenshots/rwa_admin_sla.jpg)

![PMC portfolio overview](screenshots/pmc_portfolio.jpg)

![Vendor performance comparison](screenshots/pmc_vendors.jpg)

![Auditor: audit chain verification](screenshots/e2e_09_auditor_verified.jpg)

![Blockchain ledger in local mode – no fake transaction hashes](screenshots/rwa_admin_ledger.jpg)

![Compliance register](screenshots/auditor_compliance.jpg)

![Insurer claims desk](screenshots/insurer_insurance.jpg)

# 19. Limitations

* Real CLIP inference, Polygon Amoy and Pinata were not exercised in the build environment. They are implemented and switch on through configuration; the transaction path was verified on a local EVM and the CLIP logic with a stand-in backend. No AI accuracy figures are claimed.
* The heuristic fallback is not computer vision; its suggestion relies mainly on the description text.
* Single service wallet; no per-user MetaMask signing. Events recorded offline are not back-filled on-chain.
* Flask development server; production would need a WSGI server, HTTPS and a managed database.
* In-app notifications only; PDF via the browser's print dialog; calendar-hour SLAs; admin/staff accounts provisioned through seed/database.
* The compliance module tracks evidence and does not certify regulatory compliance.
* The Windows batch files could not be executed in the Linux build environment.

The complete list is in `docs/LIMITATIONS.md`.

# 20. Future Enhancements

1. Evaluate CLIP on a small labelled set of real community photos and report accuracy; fine-tune prompts; try larger CLIP variants or on-device models.
2. Per-user wallet signatures (MetaMask/WalletConnect) for stamping and approvals; batch anchoring of Merkle roots to cut gas costs; deployment to Polygon PoS mainnet or another L2.
3. Mobile app / PWA with camera capture, GPS tagging and offline queueing; WhatsApp/SMS/e-mail notifications.
4. Business-hours SLA calendars, vendor contracts with penalty clauses, and preventive-maintenance scheduling (AMC calendars) linked to compliance due dates.
5. Admin console for staff provisioning, multi-language UI (Hindi, Kannada, Marathi, Telugu), accessibility audit.
6. Production hardening: PostgreSQL, WSGI server, HTTPS, object storage, centralised logging, automated backups.
7. Export of the ArchiMate model in the Open Group exchange format for use in Archi.

# 21. Conclusion

Samriddhi shows that an RWA can replace informal complaint handling with an accountable, verifiable and intelligent process on commodity hardware, with no subscriptions. The backend-enforced state machine, per-community SLA policies with automatic escalation, computed vendor accountability and federated PMC oversight address the core management problems. The SHA-256 audit chain, content-addressed evidence and seven smart contracts address trust for auditors and insurers. Zero-shot CLIP validation reduces triage effort without a training dataset, and a human makes the final decision. Throughout, the system labels its own provenance: AI fallback versus real model, local chain versus blockchain, evidence tracking versus compliance certification. That transparency is the property the platform is meant to bring to community governance.

# Appendix A – How to run

See `README.md`: install Python 3.10+ (Add to PATH) → `setup.bat` → `run.bat` → <http://localhost:5000>, password `Demo@123` for all demo accounts.

# Appendix B – Repository map

See README §7 and `docs/API.md`.
