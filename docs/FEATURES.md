# Implemented features (mapped to the project specification)

Legend: ✅ implemented and tested · 🟡 implemented, partially verified (see notes) · ➖ intentionally not implemented

## 1. Platform & incidents
* ✅ Multi-community platform (4 seeded communities, 2 PMC organisations); add more via the database/seed. No redesign needed.
* ✅ 13 incident categories: water leakage, waterlogging/drainage, sewage/sanitation, lift, electrical/power, fire safety, waste, stray animals, illegal construction, parking, noise, road/infrastructure, other.
* ✅ Each incident has: unique ID (`SAM-<community>-NNNN`), title, description, category (plus originally reported category), location, evidence, severity, reported timestamp, status, assigned vendor, SLA hours/deadline, full activity history, AI result, escalation level, reopen count.
* ✅ Professional landing page, role-specific navigation, card/table views, search, filtering, sorting, pagination, notifications, loading/empty/error states, form validation, responsive layout, print styles.

## 2. Roles (backend-enforced)
* ✅ **Resident**: register, log in, community dashboard (aggregates), report with photos, AI preview, track own incidents, status/vendor/SLA, notifications, resolution evidence, reopen, history, provide requested information.
* ✅ **RWA Admin / Stamper**: verification queue, AI review, evidence verification, stamp/reject/request info, re-run AI, assign/reassign vendor, set severity and SLA, monitor overdue, manual escalation, approve or return resolution, manage community info, vendors, SLA policy, compliance records, claim references.
* ✅ **PMC**: portfolio overview, cross-community statistics, SLA league table, recurring problems, vendor performance, compliance (review), escalations across communities, audit trail (scoped).
* ✅ **Vendor**: dedicated portal, assignments sorted by deadline, accept/decline with reason, progress updates with photos, resolution evidence, SLA deadlines, completed work, computed performance.
* ✅ **Auditor**: read-only incidents, histories, evidence, assignments, SLA, escalations, compliance (can mark reviewed), insurance, full audit log, chain verification, checkpoint anchoring, ledger.
* ✅ **Insurer**: eligible incident records with evidence and history (reporter identity withheld), claim list for own organisation, claim decisions.

## 3. AI image validation
* ✅ CLIP zero-shot engine (`openai/clip-vit-base-patch32`, local CPU) with 2–4 text prompts per category, 7 "irrelevant image" prompts and hazard prompts; per-class log-sum-exp aggregation and softmax; image relevance, category suggestion, mismatch flag, severity hint, confidence. 🟡 Code path tested with a stand-in backend; real weights not run in the build environment.
* ✅ Heuristic fallback, labelled "NOT CLIP" in UI and data: keyword text classifier (title weighted, location phrases ignored), weak colour/texture cues, quality checks (low resolution, blank, too dark, overexposed). Confidence capped at 65 %.
* ✅ Both engines: duplicate/reused photo detection (SHA-256 + 64-bit dHash, Hamming ≤ 5) across all incidents; text-vs-category mismatch; severity suggestion with reasons; `needs_admin_attention` flag shown in queue and cards.
* ✅ Preview before submission (`/api/ai/analyze`); results stored with the incident; admin re-run; human makes the final decision.
* ✅ Runtime CLIP failure falls back automatically and is labelled.

## 4. Workflow
* ✅ 13 statuses: Reported, AI Validation Pending, Under Review, More Information Required, Verified, Rejected, Assigned, Accepted, In Progress, Resolved, Closed, Escalated, Reopened.
* ✅ 16 actions with role, ownership and state checks in the backend; invalid transitions → HTTP 409.
* ✅ Each transition records previous/new status, actor, timestamp, comment, evidence IDs, audit hash and (for governance events) a chain record.

## 5. Blockchain governance
* ✅ 7 Solidity contracts plus a shared `Governed` access-control base: IncidentRegistry, VendorRegistry, SLAPolicy, EscalationLog, ComplianceTracker, InsuranceClaims, AuditVault. Real logic: storage, events, access control, invariants (no double stamp, increasing checkpoints). Compiled artifacts included.
* ✅ Event mapping: stamping, assignment, resolution submission, approval, reopen, SLA policy, SLA breach, escalation, compliance, claims, vendor registration, audit checkpoints.
* ✅ Ledger page: event, contract, function, network, transaction hash, block, status, audit seq, timestamp, incident.
* ✅ Local mode clearly labelled "LOCAL CHAIN ONLY / no on-chain tx"; never shows fake hashes.
* 🟡 Polygon Amoy: deploy script and background sender implemented; verified on a local in-memory EVM, not on Amoy itself.
* ➖ MetaMask in the browser: not used. Transactions are signed by a backend service wallet, which is more reliable for a demo.

## 6. Evidence & IPFS
* ✅ Uploads for residents (report/info/reopen), vendors (progress/resolution), admins (stamp notes); ≤5 files, ≤10 MB, JPG/PNG/WEBP/GIF/PDF, content verified.
* ✅ Uploader, timestamp, kind (before/info/progress/after), SHA-256, perceptual hash, locally computed CIDv1, pin status.
* ✅ Integrity verification endpoint and UI; evidence-set hash included in stamp/resolution/approval audit payloads and contract calls.
* 🟡 Pinata pinning implemented (background worker), not exercised without a JWT.

## 7. SLA
* ✅ Configurable per-community policies (UI + API, audited), defaults 4/24/72/168 h; deadline from verification time (reset on reopen); remaining-time chips with live countdown; at-risk (<25 % left) and overdue indicators; background engine every 60 s and on demand; breach records; escalation levels 1–3; PMC notification; vendor and community SLA compliance.

## 8. Vendors
* ✅ Vendor ID, name, categories, contacts, communities, assigned/completed/pending/declined counts, average resolution time, SLA compliance %, breaches, reopen rate, acceptance rate, rating (formula documented); add/edit/deactivate; optional portal login; comparison chart and sortable table; repeated-breach alert.

## 9. Federated governance
* ✅ Community-specific admins, incidents, vendors (many-to-many), SLA policies, compliance; PMC consolidated analytics; boundaries enforced in SQL scopes and tested.

## 10. Dashboards & reports
* ✅ KPIs: total, new (7 days), pending verification, verified, assigned, in progress, resolved/closed, overdue, critical open, SLA compliance %, average resolution, rejected, AI-flagged, escalated.
* ✅ Charts (Chart.js): by category, severity, status, monthly reported vs resolved, monthly SLA compliance, vendor comparison, community comparison; heat-map on the portfolio page.
* ✅ Filters: date range, community, category, severity, status, vendor.
* ✅ CSV exports: incidents, SLA breaches, vendor performance, compliance, audit trail. PDF via the browser's print dialog (print stylesheet).

## 11. Compliance & insurance
* ✅ Compliance register (fire, electrical, lift, infrastructure, other) with open → documented → reviewed workflow, auto-filing on closure, linked incident evidence and SLA outcome, disclaimer that it does not certify compliance.
* ✅ Insurance claim references linked to incident + evidence hash, insurer review/decision, notifications.

## 12. Enterprise architecture
* ✅ Interactive ArchiMate model: 6 layers, 85 elements, 117 typed relationships, zoom/pan, layer toggles, selection highlights related elements, element panel shows the implementing file/table/endpoint; stakeholder-responsibility table; implementation roadmap (plateaus, work packages, gap, deliverable).

## 13–16. Engineering
* ✅ One Flask backend, one SPA frontend, one SQLite DB; no mandatory cloud services, accounts or API keys.
* ✅ Windows scripts: `setup.bat`, `run.bat`, `reset_demo.bat`, `run_tests.bat`, `install_ai.bat`.
* ✅ 19 tables with foreign keys, CHECK and UNIQUE constraints; persistence across restarts; dynamic statistics; seed data generated through the real workflow.
* ✅ Security: PBKDF2-SHA256 (260k iterations, salted), signed expiring tokens with server-side revocation (token version), backend RBAC on every endpoint, input validation, upload validation, signed evidence URLs, login rate limiting, CSP and other security headers, parameterised SQL throughout.
