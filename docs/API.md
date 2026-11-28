# Samriddhi REST API

Base URL: `http://localhost:5000/api` · JSON in/out (multipart for uploads) · Auth: `Authorization: Bearer <token>` from `/auth/login`.
Every response has `{"ok": true, "data": …}` or `{"ok": false, "error": "...", "details": {...}}` with a proper HTTP status
(400 bad request, 401 unauthenticated, 403 forbidden, 404 not found, 409 invalid state transition, 413 too large, 422 validation, 429 rate-limited).

Roles: `resident`, `rwa_admin`, `pmc`, `vendor`, `auditor`, `insurer`. "Scoped" = results limited to what the role may see
(resident: own incidents; RWA admin: own community; PMC: communities of its PMC; vendor: incidents ever assigned to it;
auditor: all; insurer: resolved/closed incidents in insurable categories plus incidents with claims).

## Auth & users
| Method | Path | Roles | Notes |
|---|---|---|---|
| POST | `/auth/login` | public | body `{email, password}` → `{token, user}`. Rate-limited after 8 failures / 5 min. |
| POST | `/auth/register` | public | residents only: `{name, email, password, flat_no, phone?, community_id}` |
| GET | `/auth/me` | any | current user + community/PMC/vendor + unread count |
| POST | `/auth/change-password` | any | `{current_password, new_password}` → new token; old tokens invalidated |
| POST | `/auth/logout-all` | any | invalidates all tokens of the user |
| GET | `/auth/demo-accounts` | public | demo credentials (only when `DEMO_MODE=true`) |
| GET | `/meta` | public | categories, statuses, severities, roles, default SLA hours |
| GET | `/health` | public | service, chain mode, AI engine |

## Incidents & evidence
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/incidents` | any (scoped) | query: `q, status (comma list), category, severity, community_id, vendor_id, date_from, date_to, flagged=1, queue=verification, escalated=1, sla=overdue, sort (newest/oldest/updated/severity/deadline), page, page_size` |
| POST | `/incidents` | resident | multipart: `title, description, category, location, severity?, files[] (≤5, jpg/png/webp/gif/pdf, ≤10 MB)`. Runs AI validation, returns full detail. |
| GET | `/incidents/{id}` | any (scoped) | detail: history (with audit hash + chain record), evidence (signed URLs), assignments, escalations, breaches, claims, `ai_result`, `sla` state, `actions` available to caller, `eligible_vendors` |
| POST | `/incidents/{id}/actions/{action}` | depends | multipart/JSON. See table below. Returns updated detail. |
| GET | `/evidence/{id}/file?t=…` | signed link | image inline / PDF download. Token expires after 1 h and is bound to the user. |
| GET | `/evidence/{id}/verify` | scoped | recomputes SHA-256 and CID from stored bytes; lists audit entries referencing the hash |
| POST | `/ai/analyze` | resident, rwa_admin | multipart (same fields as report). Preview only – nothing stored. |
| GET | `/ai/status` | any | configured mode, CLIP loaded?, error |
| POST | `/ai/warmup` | rwa_admin, auditor | try to load CLIP now |

### Workflow actions (enforced in `backend/workflow.py`)
| Action | Who | Allowed from status | Required fields → new status |
|---|---|---|---|
| `stamp` | RWA admin of the community | Reported, AI Validation Pending, Under Review | `severity?, category?, sla_hours?, comment?, files?` → **Verified**, SLA deadline set |
| `request_info` | RWA admin | review states | `comment` → **More Information Required** |
| `provide_info` | reporting resident | More Information Required | `comment, files?` → **Under Review** (AI re-run if photos) |
| `reject` | RWA admin | review states, More Info | `comment` (reason) → **Rejected** |
| `rerun_ai` | RWA admin | review states | – (AI result refreshed) |
| `assign` | RWA admin | Verified, Reopened, Escalated, Assigned (reassign) | `vendor_id, override_category?, comment?` → **Assigned** |
| `accept` | assigned vendor (pending) | Assigned, Escalated | `comment?` → **Accepted** |
| `decline` | assigned vendor (pending) | Assigned, Escalated | `comment` → **Verified** (needs reassignment) |
| `progress` | assigned vendor (accepted) | Accepted, In Progress, Escalated | `comment, files?` → **In Progress** |
| `resolve` | assigned vendor (accepted) | Accepted, In Progress, Escalated | `comment, files (≥1 required)` → **Resolved** |
| `approve` | RWA admin | Resolved | `comment?` → **Closed** (+ auto compliance record for safety categories) |
| `reject_resolution` | RWA admin | Resolved | `comment` → **In Progress** |
| `reopen` | reporting resident or RWA admin | Resolved, Closed | `comment, files?` → **Reopened** (SLA restarts) |
| `escalate` | RWA admin | Verified … Escalated (SLA-active) | `comment` → **Escalated** (level +1) |
| `set_severity` | RWA admin | SLA-active | `severity, comment?` (deadline recalculated) |
| `comment` | resident, RWA admin, vendor, PMC with access | any non-terminal | `comment, files?` |

## Vendors, SLA, analytics
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/vendors` | rwa_admin, pmc, auditor, vendor | computed performance per vendor (scoped) |
| GET | `/vendors/{id}` | same | + assignment history, breaches |
| POST | `/vendors` | rwa_admin | `{name, categories[], contact_name?, phone?, email?, login_password?}` – links vendor to admin's community |
| PUT | `/vendors/{id}` | rwa_admin (vendor serves their community) | `name, categories, contact_name, phone, email, active` |
| GET | `/vendor/me` | vendor | own performance + assignments |
| GET | `/sla/policies?community_id=` | scoped | hours per severity (+defaults, last change) |
| PUT | `/sla/policies` | rwa_admin | `{policies: {critical: 4, high: 24, …}}` for own community |
| POST | `/sla/check` | rwa_admin, pmc, auditor | run the SLA engine now → counts |
| GET | `/sla/overview` | rwa_admin, pmc, auditor, vendor | active deadlines with state, breaches, escalations |
| GET | `/analytics/dashboard` | any (residents: community aggregates) | filters: `date_from, date_to, community_id, category, severity, status, vendor_id` → KPIs, by_category/severity/status, monthly trend, SLA trend, communities, vendors, definitions |
| GET | `/analytics/recurring?days=180` | rwa_admin, pmc, auditor | recurring category+location hotspots, category × community matrix |

## Communities, notifications
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/communities/public` | public | id, name, city (registration form) |
| GET | `/communities` | any (scoped) | with incident/open/resident/vendor counts |
| GET | `/communities/{id}` | scoped | details, admins, SLA policies, residents (admin/PMC/auditor) |
| PUT | `/communities/{id}` | that community's rwa_admin | `name, address, blocks, units, contact_email` |
| GET | `/notifications` | any | latest 100 + unread count |
| POST | `/notifications/read` | any | `{ids: [...]}` or `{}` for all |

## Compliance & insurance
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/compliance` | rwa_admin, pmc, auditor, insurer | `record_type?, status?` → records + per-type summary + disclaimer |
| POST | `/compliance` | rwa_admin | `{record_type, title, description?, status (open/documented), due_date?, incident_id?}` |
| POST | `/compliance/{id}/status` | rwa_admin → documented; auditor/pmc → reviewed | `{status, note?}` |
| GET | `/insurance/eligible` | rwa_admin, insurer, auditor, pmc | resolved/closed incidents in insurable categories |
| GET | `/insurance/claims` | same (insurer: own organisation only) | |
| POST | `/insurance/claims` | rwa_admin | `{incident_id, insurer_name, policy_number?, amount_claimed?, notes?}` |
| POST | `/insurance/claims/{id}/status` | named insurer | `{status: under_review/approved/rejected, notes?}` |

## Audit, blockchain, reports
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/audit/log` | auditor (all), rwa_admin/pmc (scoped) | `incident_id?, action?, q?, page, page_size` |
| GET | `/audit/verify` | auditor, rwa_admin, pmc | recompute entire chain → `valid, entries_checked, head_hash, broken_at_seq, problem, last_checkpoint` (+ on-chain `verifyCheckpoint` when enabled) |
| GET | `/audit/entries/{id}/verify` | same | per-entry content/link check + payload |
| POST | `/audit/anchor` | auditor, rwa_admin | verify chain, then record a checkpoint (AuditVault.anchorCheckpoint) |
| GET | `/chain/status` | any | mode (local/blockchain), network, account, contract addresses, reason |
| GET | `/chain/records` | auditor, rwa_admin, pmc | event → contract.function, network, tx hash, block, status |
| POST | `/chain/retry` | auditor, rwa_admin | re-queue failed records (blockchain mode only) |
| GET | `/reports/{incidents,sla,vendors,compliance,audit}.csv` | role-dependent | UTF-8 CSV (Excel-friendly BOM); incidents accepts dashboard filters |

### Example (PowerShell)
```powershell
$t = (Invoke-RestMethod -Method Post http://localhost:5000/api/auth/login -ContentType 'application/json' `
      -Body '{"email":"auditor@samriddhi.demo","password":"Demo@123"}').data.token
Invoke-RestMethod http://localhost:5000/api/audit/verify -Headers @{Authorization="Bearer $t"}
```
