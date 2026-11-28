# SAMRIDDHI – THE COMMUNITY GRID

**AI-assisted, blockchain-ready incident management for Indian residential communities (RWAs, apartment complexes, PMC portfolios).**

Samriddhi replaces WhatsApp complaint threads and paper registers with a complete digital lifecycle:
**resident report → AI image validation → RWA verification ("stamping") → vendor assignment → SLA monitoring & automatic escalation → resolution evidence → approval → tamper-evident audit**, with dashboards for residents, RWA admins, PMCs, vendors, auditors and insurers.

It runs **fully offline on a normal Windows laptop**: one Python backend, one SQLite database, one browser frontend. There are **no accounts, API keys or paid services** to set up. CLIP (local AI), Polygon Amoy (blockchain) and Pinata (IPFS) are optional add-ons, and the UI always labels whether each one is really in use.

---

## 1. Quick start on Windows (about 3 minutes)

### Step 1 – Install Python (once)
1. Download **Python 3.10 or newer** (3.12 recommended) from <https://www.python.org/downloads/>.
2. In the installer, **tick "Add python.exe to PATH"**, then click *Install Now*.

### Step 2 – Set up the project (once)
1. Extract the ZIP, e.g. to `C:\Projects\samriddhi`.
2. Double-click **`setup.bat`**. It creates a private virtual environment (`.venv`) and installs Flask and Pillow (~15 MB).

### Step 3 – Run
1. Double-click **`run.bat`**.
2. Your browser opens **<http://localhost:5000>**. If it doesn't, open that address yourself.
3. On first start the database is created and filled with demo data (about 5 seconds).
4. To stop the server, press **Ctrl + C** in the black window (or close it).

### Same thing from the VS Code terminal
Open the folder in VS Code → *Terminal → New Terminal* (PowerShell) and run:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py
```

(Calling `.venv\Scripts\python.exe` directly avoids PowerShell's script-execution policy. If you prefer activating, run `.venv\Scripts\Activate.ps1`, then `python run.py`.)

Useful options:

| Command | Purpose |
|---|---|
| `.venv\Scripts\python.exe run.py --port 8000` | use another port if 5000 is busy |
| `.venv\Scripts\python.exe run.py --reset` (or `reset_demo.bat`) | wipe the data and recreate the demo dataset |
| `.venv\Scripts\python.exe run.py --no-browser` | don't open the browser automatically |
| `run_tests.bat` | install pytest and run the automated tests |

---

## 2. Demo login credentials

All demo accounts use the password **`Demo@123`**. The login page lists them; click any row to sign in.

| Role | Email | Who |
|---|---|---|
| Resident | `ananya.resident@samriddhi.demo` | Ananya Rao, Green Meadows A-302 |
| Resident | `vikram.resident@samriddhi.demo` / `lakshmi.resident@samriddhi.demo` | other Green Meadows residents |
| Resident | `rahul.resident@samriddhi.demo` | Rahul Menon, Lakeview Heights |
| RWA Admin | `admin.greenmeadows@samriddhi.demo` | Suresh Iyer, Green Meadows |
| RWA Admin | `admin.lakeview@samriddhi.demo` | Kavita Shah, Lakeview Heights |
| PMC Manager | `pmc@samriddhi.demo` | Samriddhi Estate Services (GM, LV, SE) |
| PMC Manager | `pmc.urbannest@samriddhi.demo` | UrbanNest (Palm Grove only, shows federation boundary) |
| Vendor | `aquafix@samriddhi.demo` | AquaFix Plumbing |
| Vendor | `liftcare@samriddhi.demo` | LiftCare Elevators (has an overdue, escalated job) |
| Vendor | `voltsafe@samriddhi.demo` | VoltSafe Electricals |
| Auditor | `auditor@samriddhi.demo` | Meera Krishnan (read-only) |
| Insurer | `insurer@samriddhi.demo` | Shield General Insurance claims desk |

Other vendor logins: `greenbin@`, `buildright@`, `securenest@`, `deccanfire@`, `hydrocare@`, `sparkpower@` (all `…@samriddhi.demo`).

---

## 3. Ten-minute demo script

The seed data contains ready-made examples for every scenario. A step-by-step viva script is in **[docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)**. In short:

1. **Resident (Ananya)** → *Report Incident* → fill in a water-leak complaint, attach `sample_images/water_leakage_sample.jpg` (or a real phone photo) → **Run AI validation preview** → **Submit**.
2. **RWA admin (Suresh)** → *Verification Queue* (shows the new incident plus two **AI-flagged** examples: a reused photo and a category mismatch) → open the incident → **Verify & Stamp**. The SLA deadline is generated from the community policy.
3. **Assign Vendor** → AquaFix (✔ = serves this category).
4. **Vendor (AquaFix)** → *My Assignments* → **Accept** → **Post Progress Update** → **Submit Resolution** with an after-photo.
5. **Admin** → **Approve Resolution & Close**. The timeline shows every transition with its audit hash.
6. **Auditor** → *Audit Trail* → **Verify entire chain** ✔. Optional tamper demo: `python scripts\tamper_demo.py tamper`, verify again (fails at the edited entry), then `… restore`.
7. Also seeded: an **overdue + auto-escalated** lift incident (SAM-GM-0038), a **rejected** incident, a **"more info required"** incident, a **reopened** pothole, a vendor **decline → reassignment** (Lakeview), a **manual escalation**, compliance records and insurance claims.
8. **PMC** → *Portfolio Overview* (community SLA league table, recurring hotspots, category × community heat-map). Then *Vendor Performance*.
9. **Architecture** (any role, also visible without login) → interactive ArchiMate model of all six layers.

---

## 4. What is implemented

| Area | Highlights |
|---|---|
| Roles & security | 6 roles, PBKDF2-SHA256 password hashing, signed bearer tokens, backend authorisation on every endpoint, per-role data scopes, login rate-limiting, signed short-lived evidence URLs, upload validation (type, magic bytes, Pillow verification, size), security headers/CSP |
| Incident lifecycle | 13 statuses, 16 backend-enforced actions (`backend/workflow.py`); every transition writes history + audit hash + optional chain record + notifications |
| AI validation | CLIP ViT-B/32 zero-shot (prompts for 13 categories + "irrelevant image" + hazard prompts) **or** a clearly labelled heuristic fallback (keyword analysis + colour statistics + quality checks). Both engines detect duplicate/reused images (SHA-256 + perceptual hash) and flag mismatches; the AI also suggests severity. Preview before submission; the human decides |
| SLA & escalation | Per-community policy (defaults 4 h / 24 h / 72 h / 168 h), live countdowns, background engine every 60 s, breach records, escalation levels 1–3, PMC notified at level ≥ 2, manual escalation |
| Vendors | Community-linked vendors, category matching, accept/decline with reasons, computed stats (avg resolution, SLA %, breaches, reopen rate, acceptance, rating 0–5), repeated-breach detection |
| Federated governance | 4 communities under 2 PMCs; RWA admins manage only their community; PMCs see only their portfolio |
| Audit & blockchain | SHA-256 hash-chained audit log with full-chain/entry verification and tamper detection; 7 Solidity contracts (compiled ABIs included); optional Polygon Amoy worker; checkpoint anchoring in AuditVault; "LOCAL CHAIN ONLY" labels whenever no blockchain is configured |
| Evidence / IPFS | Local storage, SHA-256, locally computed CIDv1, optional Pinata pinning, before/progress/after grouping, integrity re-verification |
| Analytics & reports | 11 KPIs, 7 interactive charts, filters (date, community, category, severity, status, vendor), PMC portfolio page, recurring-issue detection, 5 CSV exports, printable PDF summaries |
| Compliance & insurance | Compliance register (fire, electrical, lift, infrastructure), auto-filed on closure of safety incidents, auditor/PMC review; insurance claim references with evidence hash and insurer decisions. Tracks evidence only; **does not certify compliance** |
| Enterprise architecture | Interactive, zoomable ArchiMate model (85 elements, 117 relationships across Motivation, Strategy, Business, Application, Technology, Implementation & Migration), stakeholder table and roadmap |

The complete list is in **[docs/FEATURES.md](docs/FEATURES.md)**; known limitations are in **[docs/LIMITATIONS.md](docs/LIMITATIONS.md)**.

---

## 5. Optional integrations

All three are off by default. The core app never needs them.

### 5.1 Real CLIP image classification (local, free)
```powershell
install_ai.bat
```
or manually: `.venv\Scripts\python.exe -m pip install -r requirements-ai.txt`, then `.venv\Scripts\python.exe scripts\download_clip.py`.
This downloads PyTorch (CPU) and the `openai/clip-vit-base-patch32` weights (about 600 MB, once). After a restart, results show **"CLIP zero-shot (real model inference)"** and the top bar shows **AI: CLIP loaded**. Without it, results are labelled **"Heuristic fallback – NOT CLIP"**. Use `AI_MODE=heuristic` in `.env` to force the fallback.

### 5.2 Polygon Amoy testnet
1. `.venv\Scripts\python.exe -m pip install -r requirements-blockchain.txt`
2. Create a **test-only** wallet (e.g. MetaMask → new account → export private key) and get free Amoy POL from a Polygon faucet.
3. In `.env` set `POLYGON_RPC_URL=https://rpc-amoy.polygon.technology` (or an Alchemy/Infura Amoy URL) and `POLYGON_PRIVATE_KEY=0x…`.
4. `.venv\Scripts\python.exe scripts\deploy_contracts.py` deploys the 7 contracts and writes `blockchain/deployments/amoy.json`.
5. Restart. The console says `Blockchain: blockchain – Connected to polygon-amoy`. New governance events are queued and sent by a background worker, and the **Blockchain Ledger** page shows real transaction hashes with PolygonScan links.

Events created before you enabled the chain stay labelled *local-only*. Lifecycle events for incidents that were stamped while offline will fail on-chain (the contract requires a prior stamp), and the ledger shows them as *failed* with the revert reason.

### 5.3 Pinata (IPFS pinning)
Set `PINATA_JWT=…` in `.env` and restart. New evidence is pinned in the background, and its Pinata CID and gateway link appear next to the locally computed CID.

---

## 6. Technology choices

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.10+, Flask 3 | one small dependency, easy on Windows, readable |
| Database | SQLite (WAL mode), `data/samriddhi.db` | single file, persistent, nothing to install |
| Frontend | Vanilla ES-module SPA + Chart.js (vendored) | no Node/npm build step; served by Flask |
| AI | HuggingFace `transformers` CLIP (optional) | local zero-shot, no labelled dataset or paid API |
| Blockchain | Solidity 0.8.24 (compiled with solc-js), `web3.py` (optional) | standard EVM tooling; ABIs and bytecode shipped |
| Evidence | Local files + SHA-256 + CIDv1, Pinata optional | offline-first, content-addressed |

---

## 7. Project structure

```
samriddhi/
├─ run.py                     start the app (auto-creates & seeds DB)
├─ setup.bat / run.bat / reset_demo.bat / run_tests.bat / install_ai.bat
├─ requirements*.txt          core / ai / blockchain / dev
├─ .env.example               optional configuration
├─ backend/
│  ├─ app.py                  Flask factory, error handling, background workers
│  ├─ config.py  db.py  schema.sql  constants.py  utils.py
│  ├─ auth.py                 hashing, tokens, role scopes (federation)
│  ├─ workflow.py             incident state machine (all transitions)
│  ├─ sla.py                  SLA engine, breach + escalation
│  ├─ audit.py                SHA-256 hash chain + verification
│  ├─ blockchain.py           Polygon/EVM connector, queue worker, deploy helper
│  ├─ evidence.py             upload validation, SHA-256, CID, pHash, Pinata
│  ├─ analytics.py            KPIs, trends, vendor performance, recurring issues
│  ├─ records.py              compliance, insurance claims, vendors, checkpoints
│  ├─ ai/classifier.py        CLIP engine + heuristic fallback
│  ├─ routes/                 core.py, incidents.py, governance.py (REST API)
│  └─ seed.py                 demo data generated through the real workflow
├─ frontend/                  index.html, css/app.css, js/app.js, js/pages/*.js, vendor/chart.umd.min.js
├─ blockchain/contracts/*.sol 7 contracts + Governed base; artifacts/*.json (ABI + bytecode); compile.js
├─ scripts/                   deploy_contracts.py, download_clip.py, tamper_demo.py
├─ sample_images/             synthetic test images for uploads
├─ tests/                     pytest suites + tests/ui (Playwright browser tests)
└─ docs/                      API, testing, features, limitations, demo script, project report, screenshots
```

---

## 8. Tests

```powershell
run_tests.bat
```
or `.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` followed by `.venv\Scripts\python.exe -m pytest -v`.
35 automated tests cover authentication, RBAC/federation, the full lifecycle and invalid transitions, uploads, SLA breach and escalation, audit-chain tamper and deletion detection, the CID test vector, AI fallback logic and the CLIP code path, analytics correctness, CSV exports, compliance/claims, and the smart contracts on an in-memory EVM (skipped if `web3[tester]` is not installed). Results and scope are in **[docs/TESTING.md](docs/TESTING.md)**.

---

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `'py' is not recognized` / `Python was not found` | Reinstall Python with **Add to PATH** ticked, then open a new terminal. |
| `Address already in use` / port 5000 busy | `run.bat --port 8000`, then open <http://localhost:8000> |
| PowerShell: "running scripts is disabled" | Use `.venv\Scripts\python.exe …` directly (as shown above) or run from `cmd`. |
| Pages look stale after an update | Hard-refresh the browser (Ctrl + F5). |
| Want a clean demo again | `reset_demo.bat` (deletes `data\` and re-seeds). |
| AI badge says "heuristic-fallback" | Expected without CLIP; see §5.1. |
| Ledger shows "LOCAL CHAIN ONLY" | Expected without Polygon configuration; see §5.2. |

---

## 10. Documentation

* [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) – viva/demo walkthrough
* [docs/API.md](docs/API.md) – REST API reference
* [docs/TESTING.md](docs/TESTING.md) and [docs/test_results.txt](docs/test_results.txt) – test cases and recorded results
* [docs/FEATURES.md](docs/FEATURES.md) – detailed implemented features
* [docs/LIMITATIONS.md](docs/LIMITATIONS.md) – limitations and partially implemented items
* [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) (also `PROJECT_REPORT.docx`) – final project report
* [docs/screenshots/](docs/screenshots) – screenshots of every role's pages
