# Testing – strategy, test cases and recorded results

All results below were produced by actually running the tests. The raw output is in [test_results.txt](test_results.txt).

**Test environment:** Linux container, Python 3.13.18, Flask 3.1.3, Pillow 12.3.0, pytest 9.1.1, web3 8.0.0 with eth-tester 0.14.0b1 (py-evm), Playwright 1.63 with headless Chromium.
**Not executed in this environment:** the Windows `.bat` files (written for Windows `cmd`; their logic was reviewed but not run), real CLIP weights (HuggingFace downloads were blocked in the build sandbox), and live Polygon Amoy and Pinata calls (no network access or credentials).

## How to run
```powershell
run_tests.bat                                   # or:
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -v
```
Optional extras: `pip install "web3[tester]"` enables the 4 EVM tests (they are skipped otherwise).
Browser tests (with the server running): `pip install playwright`, `python -m playwright install chromium`, then
`python tests\ui\e2e_lifecycle.py` and `python tests\ui\smoke_all_pages.py`.

**Clean-install check:** the ZIP was extracted into a new folder with a fresh virtual environment and only `requirements-dev.txt` installed: **31 passed, 1 skipped** (the EVM contract module, which needs the optional `web3[tester]`). With `web3[tester]` installed, all **35 pass**. In the same clean install, `run.py` created and seeded the database and both browser tests passed against it.

The pytest suite uses a temporary data directory with a freshly seeded database. It never touches `data/`.

## Automated test cases (pytest) – 35 passed, 0 failed (7.1 s)

| # | Test | What it verifies | Result |
|---|---|---|---|
| 1 | `test_all_demo_accounts_login` | all 10 listed demo accounts authenticate | PASS |
| 2 | `test_wrong_password_rejected` | wrong password → 401 | PASS |
| 3 | `test_protected_routes_need_token` | 4 protected endpoints → 401 without / with forged token | PASS |
| 4 | `test_passwords_are_hashed` | every stored hash is `pbkdf2:sha256:…`, never plain text | PASS |
| 5 | `test_register_validation_and_success` | weak password / bad email → 422, success → 201, duplicate (case-insensitive) → 409 | PASS |
| 6 | `test_resident_sees_only_own` | resident list contains only own incidents | PASS |
| 7 | `test_admin_scoped_to_own_community` | GM admin sees only GM; LV incident → 403 for view and action | PASS |
| 8 | `test_pmc_federation_scope` | PMC 1 sees GM/LV/SE only; PMC 2 sees PG only | PASS |
| 9 | `test_vendor_sees_only_assigned` | vendor sees only incidents with its assignment; reporter name hidden | PASS |
| 10 | `test_insurer_sees_only_eligible` | insurer limited to eligible records | PASS |
| 11 | `test_auditor_read_only` | auditor sees all (≥100) but cannot comment / report / add vendors (403) | PASS |
| 12 | `test_role_restricted_endpoints` | audit log, vendors, SLA policy, claim decision restricted by role | PASS |
| 13 | `test_contracts_deploy_and_governed_access` | 7 contracts deploy on in-memory EVM; owner set; non-writer tx reverts | PASS |
| 14 | `test_workflow_events_are_mined` | stamp + assign → 2 queued records → mined; real receipts (status 1), 66-char tx hashes; `isStamped()` true; on-chain `lastAuditHash` equals local audit hash | PASS |
| 15 | `test_double_stamp_reverts_and_is_marked_failed` | contract rejects double stamping; record marked `failed` with revert reason | PASS |
| 16 | `test_audit_checkpoint_anchored_and_verified` | checkpoint anchored in AuditVault; `verifyCheckpoint()` returns true | PASS |
| 17 | `test_clip_path_agrees_with_selection` | CLIP code path (stand-in backend) → method `clip`, correct category | PASS |
| 18 | `test_clip_path_flags_mismatch` | CLIP path flags IMAGE_CATEGORY_MISMATCH | PASS |
| 19 | `test_clip_path_flags_irrelevant_image` | CLIP path flags IRRELEVANT_IMAGE | PASS |
| 20 | `test_sla_breach_and_escalation_levels` | no breach before deadline; breach + L1 after; L2 after another SLA period; capped at L3; one breach row; escalated incident can be reassigned | PASS |
| 21 | `test_sla_policy_update_and_permissions` | admin updates policy; invalid hours → 422; new stamp uses new hours | PASS |
| 22 | `test_audit_chain_detects_tampering` | editing an entry's payload → invalid at exactly that seq; restore → valid | PASS |
| 23 | `test_audit_chain_detects_deletion` | deleting an entry → sequence gap detected | PASS |
| 24 | `test_cid_matches_known_ipfs_vector` | `cid_v1_raw(b"hello world")` equals the published IPFS raw-leaves CID | PASS |
| 25 | `test_ai_fallback_text_classification_and_flags` | fallback labelling, NO_IMAGE, confidence cap, BLANK_IMAGE, TEXT_CATEGORY_MISMATCH, critical severity from keywords, location-phrase handling | PASS |
| 26 | `test_ai_preview_endpoint_and_duplicate_detection` | preview API works without persisting; reused image → DUPLICATE_IMAGE naming the earlier incident | PASS |
| 27 | `test_dashboard_numbers_are_computed` | KPI total = scoped incident count; status/category sums match; severity filter; PMC communities; rating bounds | PASS |
| 28 | `test_vendor_stats_match_assignments` | vendor `assigned` and `sla_breaches` equal direct SQL counts | PASS |
| 29 | `test_csv_exports` | 5 CSV reports download with rows; resident blocked from audit CSV | PASS |
| 30 | `test_compliance_and_claims` | disclaimer present; auditor reviews record; resident 403; claim created and approved by insurer; insurer sees only own org's claims | PASS |
| 31 | `test_full_lifecycle` | report → AI → stamp (72 h SLA) → assign → accept → progress → resolve (photo mandatory) → reopen → reassign → resolve → approve → invalid approve 409 → resident reopen; history/audit/chain labels; chain verifies | PASS |
| 32 | `test_reject_and_more_info` | reason required; request info → provide info (+AI refresh) → reject; reopen of rejected → 409 | PASS |
| 33 | `test_vendor_decline_returns_to_verified` | wrong-category assign → 422; decline reason required; decline → Verified, assignment `declined` | PASS |
| 34 | `test_upload_validation` | `.exe` rejected; text disguised as `.jpg` rejected; invalid fields → 422 | PASS |
| 35 | `test_evidence_access_and_integrity` | CID prefix `bafkrei`; signed URL works, forged token 403; integrity verify; other community 404 | PASS |

## Browser (end-to-end) tests – Playwright, headless Chromium

| Script | Scenario | Result |
|---|---|---|
| `tests/ui/e2e_lifecycle.py` | Through the real UI forms: resident fills the report form, uploads a photo, runs the AI preview, submits → admin views queue, stamps via modal, assigns → vendor accepts, posts progress, resolves with photo upload → admin approves → resident sees *Closed* and a *Reopen* button → auditor's chain verification shows ✔ | **PASSED**, 0 JS errors |
| `tests/ui/smoke_all_pages.py` | Logs in as all 6 roles, opens every navigation page (39 page visits) plus one incident detail per role, checks for error boxes and JavaScript/console errors, saves screenshots | **NO ERRORS** |

## Manual checks performed during development
* `python run.py` on an empty data directory → schema created, demo seeded in ≈ 5 s (112 incidents, ~1,150 audit entries), server reachable, `/api/health` OK.
* Restarting the server keeps all data (SQLite file persistence).
* `scripts/tamper_demo.py tamper` → `/api/audit/verify` reports `valid: false`, broken at the edited sequence ("stored hash does not match recomputed hash"); `restore` → valid again.
* All 7 Solidity contracts compile with solc 0.8.24 (optimizer on, EVM target `paris`) with no errors.
* Visual review of screenshots for every role (`docs/screenshots/`).

## Known gaps in testing
* Real CLIP inference was **not** run (weights could not be downloaded). The CLIP integration code is tested with a numpy stand-in that exercises Samriddhi's aggregation/flag logic, not model accuracy. **No AI accuracy figures are claimed.** Run `install_ai.bat` / `scripts/download_clip.py` to test with the real model on your machine.
* Polygon Amoy was **not** contacted. The same transaction code path was verified against a local in-memory EVM.
* Pinata upload was **not** exercised (needs a JWT).
* No load or performance testing was performed.
