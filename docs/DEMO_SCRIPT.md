# Samriddhi – demonstration script (≈ 15 minutes)

Start with a clean dataset: `reset_demo.bat` (or `python run.py --reset`). Password for every account: **Demo@123**.
Tip: open two browser windows (one normal, one Incognito/InPrivate) so you can stay logged in as two roles at once.

| # | Role / login | Do this | Point out |
|---|---|---|---|
| 0 | – | Open <http://localhost:5000> | Landing page, lifecycle, transparency note. *Architecture* is public. |
| 1 | Resident – `ananya.resident@` | **Report Incident**: title "Water leaking from pipe in C-block lobby", category *Water Leakage & Plumbing*, location, description, attach `sample_images/water_leakage_sample.jpg` (or a real photo) → **Run AI validation preview** | AI panel: engine badge (*CLIP* or *Heuristic fallback – NOT CLIP*), suggested category, confidence, severity suggestion, flags. Try picking category *Lift* to see a mismatch flag. |
| 2 | Resident | **Submit incident** | Status goes Reported → AI Validation Pending → Under Review automatically; the timeline shows audit hashes. |
| 3 | RWA admin – `admin.greenmeadows@` | **Verification Queue** | New incident plus seeded flagged cases: SAM-GM-0041 (**DUPLICATE_IMAGE**, the photo reused from SAM-GM-0034) and SAM-GM-0042 (**TEXT_CATEGORY_MISMATCH**, garbage reported as "lift"). |
| 4 | RWA admin | Open your incident → **Verify & Stamp** (keep severity *medium*) | Human-in-the-loop: the AI suggestion is shown but the admin decides. An SLA deadline is generated from the community policy (72 h for medium). Event mapped to `IncidentRegistry.stampIncident`, labelled *LOCAL CHAIN ONLY* without Polygon. |
| 5 | RWA admin | **Assign Vendor** → AquaFix (✔ serves the category) | Category matching; assigning a non-matching vendor needs an explicit override. |
| 6 | Vendor – `aquafix@` | **My Assignments** → open incident → **Accept** → **Post Progress Update** → **Submit Resolution** with `sample_images/water_leakage_fixed_sample.jpg` | Resolution evidence is mandatory. Evidence is grouped before/progress/after with SHA-256 + CID. Click **Verify** on a file to recompute its hash. |
| 7 | RWA admin | **Approve Resolution & Close** | Closed; vendor stats update. Resident can now **Reopen** if unhappy. |
| 8 | Auditor – `auditor@` | **Audit Trail → Verify entire chain** | ✔ intact, head hash, last checkpoint. Click any row for the canonical payload and per-entry verification. |
| 9 | (terminal) | `python scripts\tamper_demo.py tamper` → verify again → `python scripts\tamper_demo.py restore` | The chain breaks exactly at the edited entry. |
| 10 | Auditor | **Blockchain Ledger** | Contract mapping, honest "local mode" banner, no fake tx hashes. |
| 11 | RWA admin | **SLA & Escalations** | SAM-GM-0038 lift: overdue, SLA breached, automatic escalation to level 2. Change the SLA policy; it is recorded in the audit trail. **Run SLA check now.** |
| 12 | RWA admin | **All Incidents** → filter *Rejected* / *More Information Required* / *Reopened* | SAM-GM-0037 rejected (with reason), SAM-GM-0040 waiting for resident info, SAM-GM-0036 reopened pothole. |
| 13 | Vendor – `liftcare@` | **My Assignments** | Overdue escalated job; SLA 54.5 %, 4 breaches, rating computed from records. |
| 14 | PMC – `pmc@` | **Portfolio Overview** | SLA league table for GM/LV/SE, recurring hotspots, category × community heat-map, escalated incidents across communities (incl. LV fire exit, manually escalated). PG is not visible (other PMC). |
| 15 | PMC | **Vendor Performance** | Sortable comparison; repeated-breach alert. |
| 16 | RWA admin | **Dashboard** | KPIs + 7 charts; apply filters (category, severity, date); export CSV. |
| 17 | RWA admin / auditor | **Compliance** | Disclaimer (tracks evidence, does not certify). Auto-filed records for closed safety incidents; auditor **Mark reviewed**. **Print / PDF**. |
| 18 | Insurer – `insurer@` | **Claims** | CLM-…: under review (GM water damage) and approved (LV flooding). Update status. Eligible records show evidence counts; reporter identity is withheld. |
| 19 | Any | **Architecture** | Six ArchiMate layers; click e.g. *Workflow Engine* to see its relationships and the file that implements it. Roadmap: Plateau 1 (this release) → Plateau 2 (Amoy + Pinata via .env). |

### Suggested viva talking points
* **Why a local hash chain *and* contracts?** It works offline and costs nothing; anchoring checkpoints on Polygon makes the local chain publicly verifiable when configured.
* **How do you avoid "fake AI"?** Every result names its engine; the fallback is labelled NOT CLIP, its confidence is capped at 65 %, and the admin always decides.
* **How is federation enforced?** In SQL scopes on the backend (`auth.incident_scope`), not in the UI; tested in `tests/test_auth_rbac.py`.
