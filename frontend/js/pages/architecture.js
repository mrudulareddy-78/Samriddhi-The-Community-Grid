// Interactive ArchiMate 3.x model of Samriddhi – every element maps to the actual implementation.
import { esc } from '../ui.js';

const LAYERS = [
  ['motivation', 'Motivation', '#d9d2ff'], ['strategy', 'Strategy', '#f6dfb0'], ['business', 'Business', '#ffffb5'],
  ['application', 'Application', '#b5ffff'], ['technology', 'Technology', '#c9e7b7'], ['implementation', 'Implementation & Migration', '#ffd6dc']];

// [id, layer, type, name, description, implemented-by]
const E = [
  // Motivation
  ['st_res', 'motivation', 'Stakeholder', 'Residents', 'Report problems, track progress, verify fixes, reopen if unsatisfied.', 'role "resident"'],
  ['st_rwa', 'motivation', 'Stakeholder', 'RWA Admin (Stamper)', 'Verify evidence, stamp incidents, assign vendors, approve resolutions, own SLA policy.', 'role "rwa_admin"'],
  ['st_pmc', 'motivation', 'Stakeholder', 'PMC / Portfolio Mgr', 'Oversee several communities, compare SLA performance, act on escalations.', 'role "pmc"'],
  ['st_ven', 'motivation', 'Stakeholder', 'Vendors / Resolvers', 'Accept or decline work, post progress, upload resolution evidence within SLA.', 'role "vendor"'],
  ['st_aud', 'motivation', 'Stakeholder', 'Auditors', 'Independently verify records and audit-trail integrity (read-only).', 'role "auditor"'],
  ['st_ins', 'motivation', 'Stakeholder', 'Insurers', 'Rely on verified incident evidence for claims (read-only, eligible records).', 'role "insurer"'],
  ['dr_wa', 'motivation', 'Driver', 'Informal WhatsApp complaints', 'Complaints get lost, no ownership, no timestamps, no evidence trail.', ''],
  ['dr_acc', 'motivation', 'Driver', 'No SLA accountability', 'Vendors and committees cannot be held to deadlines.', ''],
  ['dr_trust', 'motivation', 'Driver', 'Low trust in records', 'Paper registers can be edited; insurers/auditors cannot rely on them.', ''],
  ['g_trans', 'motivation', 'Goal', 'Transparent lifecycle', 'Every incident has a visible status, owner and history.', ''],
  ['g_sla', 'motivation', 'Goal', 'Resolution within SLA', 'Severity-based deadlines met and breaches escalated.', ''],
  ['g_tamper', 'motivation', 'Goal', 'Tamper-evident governance', 'Changes to records are detectable; optional public anchoring.', ''],
  ['g_fed', 'motivation', 'Goal', 'Federated oversight', 'Communities keep control; PMC sees consolidated view.', ''],
  ['p_human', 'motivation', 'Principle', 'Human-in-the-loop AI', 'AI only advises; RWA admin makes the verification decision.', 'workflow._do_stamp'],
  ['p_local', 'motivation', 'Principle', 'Local-first, optional cloud', 'Runs offline; Polygon, Pinata and CLIP are optional add-ons.', 'config.py'],
  ['p_honest', 'motivation', 'Principle', 'Honest provenance labels', 'Results are labelled CLIP vs fallback, local chain vs blockchain.', 'ui.chainBadge, components.aiPanel'],
  ['rq_rbac', 'motivation', 'Requirement', 'Role-based access', 'Each role sees only authorised data; enforced in the backend.', 'auth.incident_scope'],
  ['rq_evid', 'motivation', 'Requirement', 'Evidence integrity', 'SHA-256 + CID for every file; before/after evidence.', 'evidence.py'],
  ['rq_esc', 'motivation', 'Requirement', 'Automated escalation', 'Breaches detected and escalated without manual effort.', 'sla.check_sla'],
  ['rq_calc', 'motivation', 'Requirement', 'Computed analytics', 'No hard-coded numbers; all stats from records.', 'analytics.py'],
  // Strategy
  ['c_intake', 'strategy', 'Capability', 'Incident Intake & AI Validation', 'Capture reports with evidence and validate images automatically.', ''],
  ['c_verify', 'strategy', 'Capability', 'Verification & Stamping', 'Human verification, severity setting, SLA start.', ''],
  ['c_dispatch', 'strategy', 'Capability', 'Vendor Dispatch & Management', 'Category-matched assignment and vendor lifecycle.', ''],
  ['c_sla', 'strategy', 'Capability', 'SLA Monitoring & Escalation', 'Deadlines, countdowns, breach detection, escalation levels.', ''],
  ['c_evid', 'strategy', 'Capability', 'Evidence Management', 'Store, hash, content-address and verify evidence.', ''],
  ['c_gov', 'strategy', 'Capability', 'Governance & Audit', 'Hash-chained audit trail and blockchain anchoring.', ''],
  ['c_comp', 'strategy', 'Capability', 'Compliance & Insurance', 'Organise safety records and claim references.', ''],
  ['c_port', 'strategy', 'Capability', 'Portfolio Analytics', 'Cross-community comparison and recurring-issue detection.', ''],
  ['vs', 'strategy', 'Value Stream', 'Report → Verify → Resolve → Assure', 'End-to-end value delivered to residents and oversight bodies.', ''],
  ['rs_ai', 'strategy', 'Resource', 'Pre-trained CLIP model', 'Zero-shot classifier – no custom labelled dataset needed.', 'openai/clip-vit-base-patch32'],
  ['rs_net', 'strategy', 'Resource', 'Vendor network', 'Community-linked AMC vendors and service providers.', 'vendors, vendor_communities'],
  // Business
  ['bp_report', 'business', 'Business Process', 'Report Incident', 'Resident submits title, category, location, description and photos.', 'POST /api/incidents'],
  ['bp_ai', 'business', 'Business Process', 'AI Validation', 'Automatic image/text check; flags mismatch, irrelevant or reused images.', 'workflow.apply_ai'],
  ['bp_stamp', 'business', 'Business Process', 'Verify & Stamp', 'RWA admin confirms category/severity; SLA deadline generated.', 'action "stamp"'],
  ['bp_assign', 'business', 'Business Process', 'Assign Vendor', 'Assign category-matched vendor; reassign on decline/escalation.', 'action "assign"'],
  ['bp_exec', 'business', 'Business Process', 'Execute & Update', 'Vendor accepts, posts progress with photos.', 'actions accept/progress'],
  ['bp_resolve', 'business', 'Business Process', 'Submit Resolution', 'Vendor uploads mandatory after-evidence.', 'action "resolve"'],
  ['bp_close', 'business', 'Business Process', 'Approve & Close', 'RWA verifies resolution; compliance auto-filed for safety categories.', 'action "approve"'],
  ['bp_reopen', 'business', 'Business Process', 'Reopen', 'Resident reopens unsatisfactory work; SLA restarts.', 'action "reopen"'],
  ['bp_esc', 'business', 'Business Process', 'SLA Breach Escalation', 'Breach recorded, level 1–3 escalation, PMC notified at level ≥ 2.', 'sla.check_sla'],
  ['bp_audit', 'business', 'Business Process', 'Audit Verification', 'Auditor recomputes the chain and anchors checkpoints.', 'GET /api/audit/verify'],
  ['bp_claim', 'business', 'Business Process', 'Claim Processing', 'RWA registers claim; insurer reviews and decides.', '/api/insurance/claims'],
  ['bs_complaint', 'business', 'Business Service', 'Complaint Handling Service', 'Externally visible service for residents.', ''],
  ['bs_assure', 'business', 'Business Service', 'Assurance Service', 'Integrity and compliance evidence for auditors/insurers.', ''],
  ['bo_inc', 'business', 'Business Object', 'Incident', 'The complaint and its lifecycle.', 'table incidents'],
  ['bo_ev', 'business', 'Business Object', 'Evidence', 'Photos and documents (before / progress / after).', 'table evidence'],
  ['bo_sla', 'business', 'Business Object', 'SLA Policy', 'Hours per severity per community.', 'table sla_policies'],
  ['bo_claim', 'business', 'Business Object', 'Claim / Compliance Record', 'Insurance claim reference and compliance documentation.', 'insurance_claims, compliance_records'],
  // Application
  ['ac_spa', 'application', 'Application Component', 'Web SPA', 'Role-specific UI: dashboards, incident cards, forms, charts, this model.', 'frontend/js/*'],
  ['ac_api', 'application', 'Application Component', 'REST API', 'Flask blueprints: core, incidents, governance.', 'backend/routes/*'],
  ['ac_auth', 'application', 'Application Component', 'Auth & RBAC', 'Signed bearer tokens, PBKDF2 hashes, data scopes.', 'backend/auth.py'],
  ['ac_wf', 'application', 'Application Component', 'Workflow Engine', 'Backend-enforced state machine with 16 actions.', 'backend/workflow.py'],
  ['ac_ai', 'application', 'Application Component', 'AI Validation Module', 'CLIP zero-shot + labelled heuristic fallback.', 'backend/ai/classifier.py'],
  ['ac_sla', 'application', 'Application Component', 'SLA Engine', 'Background checker (every 60 s), breaches, escalations.', 'backend/sla.py'],
  ['ac_ev', 'application', 'Application Component', 'Evidence Store', 'Validation, SHA-256, CIDv1, pHash, optional Pinata.', 'backend/evidence.py'],
  ['ac_audit', 'application', 'Application Component', 'Audit Hash-Chain', 'Append-only SHA-256 chain + verifier.', 'backend/audit.py'],
  ['ac_chain', 'application', 'Application Component', 'Chain Connector', 'web3 queue/worker to the 7 contracts; local fallback.', 'backend/blockchain.py'],
  ['ac_an', 'application', 'Application Component', 'Analytics & Reports', 'KPIs, trends, vendor ratings, CSV exports.', 'backend/analytics.py'],
  ['as_inc', 'application', 'Application Service', 'Incident & Action API', 'List, detail, report, perform action.', '/api/incidents/*'],
  ['as_ai', 'application', 'Application Service', 'AI Analysis API', 'Preview analysis before submission.', 'POST /api/ai/analyze'],
  ['as_verify', 'application', 'Application Service', 'Integrity Verification API', 'Chain, entry and evidence verification.', '/api/audit/verify, /api/evidence/*/verify'],
  ['ad_hist', 'application', 'Data Object', 'incident_history', 'Every transition with actor, comment, audit link.', 'SQLite'],
  ['ad_audit', 'application', 'Data Object', 'audit_log', 'seq, prev_hash, hash, canonical payload.', 'SQLite'],
  ['ad_chain', 'application', 'Data Object', 'chain_records', 'Contract call, network, tx hash, status.', 'SQLite'],
  ['ad_asg', 'application', 'Data Object', 'vendor_assignments / sla_breaches / escalations', 'Basis of vendor and SLA analytics.', 'SQLite'],
  // Technology
  ['tn_pc', 'technology', 'Node', 'Windows laptop', 'Single machine hosting everything in local mode.', 'setup.bat / run.bat'],
  ['ts_py', 'technology', 'System Software', 'Python 3.10+ / Flask', 'Threaded Werkzeug server on localhost:5000.', 'run.py'],
  ['ts_db', 'technology', 'System Software', 'SQLite (WAL)', 'One primary database file, persistent across restarts.', 'data/samriddhi.db'],
  ['ta_fs', 'technology', 'Artifact', 'Local file storage', 'Evidence files with random names.', 'data/uploads/'],
  ['ts_torch', 'technology', 'System Software', 'PyTorch + Transformers', 'Optional CPU inference for CLIP.', 'requirements-ai.txt'],
  ['tn_browser', 'technology', 'Device', 'Web browser', 'Chrome / Edge running the SPA (Chart.js vendored).', 'frontend/vendor'],
  ['tn_amoy', 'technology', 'Node', 'Polygon Amoy testnet', 'Optional EVM network (chain id 80002) for anchoring.', 'scripts/deploy_contracts.py'],
  ['ta_sol', 'technology', 'Artifact', '7 Solidity contracts', 'IncidentRegistry, VendorRegistry, SLAPolicy, EscalationLog, ComplianceTracker, InsuranceClaims, AuditVault.', 'blockchain/contracts'],
  ['tn_ipfs', 'technology', 'Node', 'Pinata / IPFS', 'Optional pinning service for evidence CIDs.', 'PINATA_JWT'],
  // Implementation & migration
  ['wp1', 'implementation', 'Work Package', 'WP1 Core platform & RBAC', 'Schema, auth, roles, communities.', 'done'],
  ['wp2', 'implementation', 'Work Package', 'WP2 Workflow & SLA engine', 'State machine, SLA policies, escalation.', 'done'],
  ['wp3', 'implementation', 'Work Package', 'WP3 AI validation', 'CLIP integration + fallback, preview API.', 'done'],
  ['wp4', 'implementation', 'Work Package', 'WP4 Audit chain & contracts', 'Hash chain, 7 contracts, web3 connector.', 'done'],
  ['wp5', 'implementation', 'Work Package', 'WP5 Analytics, compliance, insurance', 'Dashboards, reports, registers.', 'done'],
  ['pl0', 'implementation', 'Plateau', 'Baseline: WhatsApp + registers', 'Current state in most RWAs.', ''],
  ['pl1', 'implementation', 'Plateau', 'Plateau 1: Local-mode Samriddhi', 'This release – offline, local hash chain, heuristic or CLIP AI.', 'current'],
  ['pl2', 'implementation', 'Plateau', 'Plateau 2: Anchored & pinned', 'Polygon Amoy contracts + Pinata enabled via .env.', 'configurable'],
  ['pl3', 'implementation', 'Plateau', 'Target: Multi-PMC production', 'Managed DB, HTTPS hosting, mobile app, mainnet/L2.', 'future'],
  ['gap', 'implementation', 'Gap', 'Gap: paper → verifiable records', 'Closed by WP2 + WP4.', ''],
  ['dl', 'implementation', 'Deliverable', 'Release ZIP + report', 'Source, seed data, tests, docs.', ''],
];

// [from, to, relation]
const R = [
  ['dr_wa', 'g_trans', 'influence'], ['dr_acc', 'g_sla', 'influence'], ['dr_trust', 'g_tamper', 'influence'], ['st_pmc', 'g_fed', 'association'],
  ['st_res', 'g_trans', 'association'], ['st_aud', 'g_tamper', 'association'], ['st_ins', 'g_tamper', 'association'], ['st_rwa', 'g_sla', 'association'], ['st_ven', 'g_sla', 'association'],
  ['g_trans', 'rq_rbac', 'realization'], ['g_sla', 'rq_esc', 'realization'], ['g_tamper', 'rq_evid', 'realization'], ['g_fed', 'rq_rbac', 'realization'], ['g_trans', 'rq_calc', 'realization'],
  ['rq_rbac', 'c_verify', 'realization'], ['rq_esc', 'c_sla', 'realization'], ['rq_evid', 'c_evid', 'realization'], ['rq_calc', 'c_port', 'realization'],
  ['p_human', 'c_verify', 'influence'], ['p_honest', 'c_gov', 'influence'], ['p_local', 'tn_pc', 'influence'],
  ['c_intake', 'bp_report', 'realization'], ['c_intake', 'bp_ai', 'realization'], ['c_verify', 'bp_stamp', 'realization'], ['c_dispatch', 'bp_assign', 'realization'],
  ['c_dispatch', 'bp_exec', 'realization'], ['c_sla', 'bp_esc', 'realization'], ['c_gov', 'bp_audit', 'realization'], ['c_comp', 'bp_claim', 'realization'], ['c_evid', 'bp_resolve', 'realization'],
  ['c_port', 'ac_an', 'realization'], ['rs_ai', 'c_intake', 'association'], ['rs_net', 'c_dispatch', 'association'], ['vs', 'c_intake', 'association'], ['vs', 'c_gov', 'association'],
  ['st_res', 'bp_report', 'assignment'], ['st_rwa', 'bp_stamp', 'assignment'], ['st_rwa', 'bp_assign', 'assignment'], ['st_rwa', 'bp_close', 'assignment'],
  ['st_ven', 'bp_exec', 'assignment'], ['st_ven', 'bp_resolve', 'assignment'], ['st_aud', 'bp_audit', 'assignment'], ['st_ins', 'bp_claim', 'assignment'], ['st_res', 'bp_reopen', 'assignment'], ['st_pmc', 'bp_esc', 'association'],
  ['bp_report', 'bp_ai', 'triggering'], ['bp_ai', 'bp_stamp', 'triggering'], ['bp_stamp', 'bp_assign', 'triggering'], ['bp_assign', 'bp_exec', 'triggering'],
  ['bp_exec', 'bp_resolve', 'triggering'], ['bp_resolve', 'bp_close', 'triggering'], ['bp_close', 'bp_reopen', 'triggering'], ['bp_esc', 'bp_assign', 'triggering'],
  ['bp_report', 'bo_inc', 'access'], ['bp_report', 'bo_ev', 'access'], ['bp_stamp', 'bo_sla', 'access'], ['bp_claim', 'bo_claim', 'access'], ['bp_resolve', 'bo_ev', 'access'],
  ['bs_complaint', 'st_res', 'serving'], ['bs_assure', 'st_aud', 'serving'], ['bs_assure', 'st_ins', 'serving'], ['bp_close', 'bs_complaint', 'realization'], ['bp_audit', 'bs_assure', 'realization'],
  ['as_inc', 'bp_report', 'serving'], ['as_inc', 'bp_stamp', 'serving'], ['as_inc', 'bp_assign', 'serving'], ['as_inc', 'bp_resolve', 'serving'], ['as_ai', 'bp_ai', 'serving'], ['as_verify', 'bp_audit', 'serving'],
  ['ac_api', 'as_inc', 'realization'], ['ac_ai', 'as_ai', 'realization'], ['ac_audit', 'as_verify', 'realization'], ['ac_spa', 'ac_api', 'flow'],
  ['ac_api', 'ac_auth', 'serving'], ['ac_api', 'ac_wf', 'serving'], ['ac_wf', 'ac_ai', 'flow'], ['ac_wf', 'ac_ev', 'flow'], ['ac_wf', 'ac_audit', 'flow'], ['ac_audit', 'ac_chain', 'flow'],
  ['ac_sla', 'ac_wf', 'flow'], ['ac_sla', 'bp_esc', 'serving'], ['ac_an', 'ad_asg', 'access'], ['ac_wf', 'ad_hist', 'access'], ['ac_audit', 'ad_audit', 'access'], ['ac_chain', 'ad_chain', 'access'], ['ac_wf', 'ad_asg', 'access'],
  ['ad_hist', 'bo_inc', 'realization'], ['ac_ev', 'bo_ev', 'realization'],
  ['ts_py', 'ac_api', 'serving'], ['ts_db', 'ad_audit', 'realization'], ['ts_db', 'ad_hist', 'realization'], ['ts_db', 'ad_chain', 'realization'], ['ta_fs', 'ac_ev', 'serving'], ['ts_torch', 'ac_ai', 'serving'],
  ['tn_browser', 'ac_spa', 'serving'], ['tn_pc', 'ts_py', 'composition'], ['tn_pc', 'ts_db', 'composition'], ['tn_pc', 'ta_fs', 'composition'], ['tn_pc', 'ts_torch', 'composition'],
  ['tn_amoy', 'ta_sol', 'assignment'], ['ta_sol', 'ac_chain', 'serving'], ['tn_ipfs', 'ac_ev', 'serving'],
  ['wp1', 'ac_auth', 'realization'], ['wp2', 'ac_wf', 'realization'], ['wp2', 'ac_sla', 'realization'], ['wp3', 'ac_ai', 'realization'], ['wp4', 'ac_audit', 'realization'], ['wp4', 'ta_sol', 'realization'], ['wp5', 'ac_an', 'realization'],
  ['pl0', 'pl1', 'triggering'], ['pl1', 'pl2', 'triggering'], ['pl2', 'pl3', 'triggering'], ['gap', 'pl0', 'association'], ['gap', 'pl1', 'association'], ['wp1', 'dl', 'realization'], ['wp5', 'dl', 'realization'], ['dl', 'pl1', 'realization'],
];

const W = 172, H = 60, GX = 18, GY = 16, LEFT = 150, PER_ROW = 8, PAD = 20;

function layout(visible) {
  const pos = {}; let y = 10; const bands = [];
  for (const [key, label, color] of LAYERS) {
    if (!visible.has(key)) continue;
    const els = E.filter((e) => e[1] === key);
    const rows = Math.ceil(els.length / PER_ROW);
    const h = rows * (H + GY) + PAD * 2 - GY;
    bands.push({ key, label, color, y, h });
    els.forEach((e, i) => { pos[e[0]] = { x: LEFT + PAD + (i % PER_ROW) * (W + GX), y: y + PAD + Math.floor(i / PER_ROW) * (H + GY) }; });
    y += h + 14;
  }
  return { pos, bands, height: y, width: LEFT + PAD * 2 + PER_ROW * (W + GX) };
}

const GLYPH = { Stakeholder: '♙', Driver: '⚙', Goal: '◎', Principle: '!', Requirement: '▭', Capability: '▦', 'Value Stream': '➤', Resource: '▤',
  'Business Process': '⇨', 'Business Service': '⬭', 'Business Object': '▤', 'Application Component': '⧉', 'Application Service': '⬭', 'Data Object': '▤',
  Node: '⬚', 'System Software': '◯', Artifact: '🗎', Device: '▭', 'Work Package': '↻', Plateau: '≡', Gap: '⊘', Deliverable: '🗎' };
const DASH = { influence: '6 4', realization: '4 3', access: '2 3', flow: '8 4', association: '', serving: '', triggering: '', assignment: '', composition: '' };

export default function architecture(el) {
  const visible = new Set(LAYERS.map((l) => l[0]));
  let showAll = false, selected = null;
  let view = { x: 0, y: 0, k: 1 };
  el.innerHTML = `<div class="page-head"><div><h1>Enterprise architecture – ArchiMate model</h1>
    <p>All six ArchiMate layers for Samriddhi as implemented. Click an element to see its relationships and the code, table or endpoint that realises it. Scroll to zoom, drag to pan.</p></div></div>
  <div class="arch-legend" id="lg">${LAYERS.map(([k, l, c]) => `<button data-l="${k}"><i style="background:${c}"></i>${l}</button>`).join('')}
    <button id="rel" style="margin-left:auto">Show all relationships</button><button id="fit">Fit</button></div>
  <div class="arch-wrap"><div class="arch-canvas" id="cv"><div class="arch-tools"><button class="btn btn-sm" id="zi">＋</button><button class="btn btn-sm" id="zo">－</button></div><svg id="svg"></svg></div>
    <div class="arch-panel card"><div class="card-b" id="panel"><h3>Element details</h3><p class="small muted">Select an element. Relationship types follow ArchiMate notation: realization (dashed, hollow arrow), serving, triggering, flow, access, assignment, influence, composition.</p>
      <p class="small"><b>${E.length}</b> elements · <b>${R.length}</b> relationships</p></div></div></div>
  <h2 style="margin-top:1.4rem">Stakeholders and responsibilities</h2>
  <div class="card"><div class="table-wrap"><table class="tbl"><thead><tr><th>Stakeholder</th><th>Responsibilities</th><th>Processes (assignment)</th><th>Access in Samriddhi</th></tr></thead><tbody>
  ${E.filter((e) => e[2] === 'Stakeholder').map((s) => `<tr><td><b>${esc(s[3])}</b></td><td class="small">${esc(s[4])}</td><td class="small">${R.filter((r) => r[0] === s[0] && r[2] === 'assignment').map((r) => esc(E.find((e) => e[0] === r[1])[3])).join(', ') || '—'}</td><td class="mono tiny">${esc(s[5])}</td></tr>`).join('')}</tbody></table></div></div>
  <h2 style="margin-top:1.4rem">Implementation & migration roadmap</h2>
  <div class="road">${['pl0', 'pl1', 'pl2', 'pl3'].map((id) => { const p = E.find((e) => e[0] === id); return `<div class="plat ${p[5] === 'current' ? 'now' : ''}"><div class="tiny muted">${p[5] ? esc(p[5].toUpperCase()) : 'BASELINE'}</div><b>${esc(p[3])}</b><p class="small">${esc(p[4])}</p></div>`; }).join('')}</div>
  <div class="card card-b" style="margin-top:.8rem"><b>Work packages delivered in Plateau 1:</b> ${E.filter((e) => e[2] === 'Work Package').map((w) => `<span class="badge b-teal" style="margin:.15rem">${esc(w[3])}</span>`).join(' ')}
    <p class="small muted" style="margin-top:.5rem">Moving to Plateau 2 needs no code change: set POLYGON_RPC_URL, POLYGON_PRIVATE_KEY and PINATA_JWT in .env, run scripts/deploy_contracts.py and restart.</p></div>`;

  const svg = el.querySelector('#svg'), cv = el.querySelector('#cv');
  const draw = () => {
    const L = layout(visible);
    const rel = R.filter(([a, b]) => L.pos[a] && L.pos[b]);
    const conn = selected ? new Set([selected, ...rel.filter((r) => r[0] === selected || r[1] === selected).flatMap((r) => [r[0], r[1]])]) : null;
    const path = (a, b) => {
      const p = L.pos[a], q = L.pos[b];
      if (Math.abs(p.y - q.y) < 5) { const y = p.y + H / 2; const x1 = p.x + (q.x > p.x ? W : 0), x2 = q.x + (q.x > p.x ? 0 : W); return `M${x1},${y} C${(x1 + x2) / 2},${y - 40} ${(x1 + x2) / 2},${y - 40} ${x2},${y}`; }
      const down = q.y > p.y; const x1 = p.x + W / 2, y1 = p.y + (down ? H : 0), x2 = q.x + W / 2, y2 = q.y + (down ? 0 : H); const my = (y1 + y2) / 2;
      return `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`;
    };
    svg.innerHTML = `<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#64748b"/></marker>
      <marker id="ahh" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#fff" stroke="#64748b"/></marker>
      <marker id="dot" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6"><circle cx="5" cy="5" r="4" fill="#64748b"/></marker></defs>
      <g id="vp" transform="translate(${view.x},${view.y}) scale(${view.k})">
      ${L.bands.map((b) => `<rect x="0" y="${b.y}" width="${L.width}" height="${b.h}" rx="10" fill="${b.color}" fill-opacity=".35" stroke="${b.color}"/>
        ${b.label.split(' & ').map((t, i, a) => `<text x="14" y="${b.y + b.h / 2 + (i - (a.length - 1) / 2) * 19}" font-size="15" font-weight="700" fill="#334155" dominant-baseline="middle">${esc(t)}${i < a.length - 1 ? ' &amp;' : ''}</text>`).join('')}`).join('')}
      ${rel.map(([a, b, t]) => { const hl = selected && (a === selected || b === selected);
        return `<path class="arel ${showAll || hl ? 'show' : ''} ${hl ? 'hl' : ''}" d="${path(a, b)}" stroke-dasharray="${DASH[t]}" marker-end="url(#${t === 'realization' ? 'ahh' : t === 'composition' || t === 'assignment' ? 'dot' : 'ah'})"><title>${esc(t)}</title></path>`; }).join('')}
      ${E.filter((e) => L.pos[e[0]]).map(([id, layer, type, name]) => { const p = L.pos[id]; const color = LAYERS.find((l) => l[0] === layer)[2];
        const words = name.split(' '); const lines = []; let cur = '';
        for (const w of words) { if ((cur + ' ' + w).trim().length > 22) { lines.push(cur.trim()); cur = w; } else cur += ' ' + w; } lines.push(cur.trim());
        return `<g class="ael ${selected === id ? 'sel' : ''} ${conn && !conn.has(id) ? 'dim' : ''}" data-id="${id}" transform="translate(${p.x},${p.y})">
          <rect class="box" width="${W}" height="${H}" rx="${/Process|Service|Value/.test(type) ? 14 : 4}" fill="${color}"/>
          <text x="${W - 8}" y="14" font-size="11" text-anchor="end" fill="#475569">${GLYPH[type] || ''}</text>
          <text x="8" y="13" font-size="8.5" fill="#64748b">${esc(type.toUpperCase())}</text>
          ${lines.slice(0, 2).map((ln, i) => `<text x="${W / 2}" y="${lines.length > 1 ? 32 + i * 14 : 39}" font-size="11.5" font-weight="600" text-anchor="middle" fill="#0f172a">${esc(ln)}</text>`).join('')}</g>`; }).join('')}
      </g>`;
    svg.setAttribute('viewBox', `0 0 ${cv.clientWidth} ${cv.clientHeight}`);
    svg.querySelectorAll('.ael').forEach((g) => g.addEventListener('click', (ev) => { ev.stopPropagation(); select(g.dataset.id); }));
    return L;
  };
  const apply = () => { const vp = svg.querySelector('#vp'); if (vp) vp.setAttribute('transform', `translate(${view.x},${view.y}) scale(${view.k})`); };
  const fit = () => { const L = layout(visible); const k = Math.min((cv.clientWidth - 70) / L.width, cv.clientHeight / L.height) * 0.98; view = { x: Math.max(4, (cv.clientWidth - 70 - L.width * k) / 2), y: 6, k }; draw(); };
  const select = (id) => {
    selected = selected === id ? null : id; draw();
    const p = el.querySelector('#panel');
    if (!selected) { p.innerHTML = '<h3>Element details</h3><p class="small muted">Select an element.</p>'; return; }
    const e = E.find((x) => x[0] === id); const lay = LAYERS.find((l) => l[0] === e[1]);
    const out = R.filter((r) => r[0] === id), inc = R.filter((r) => r[1] === id);
    const name = (x) => E.find((y) => y[0] === x)[3];
    p.innerHTML = `<div class="tiny muted"><i style="display:inline-block;width:10px;height:10px;background:${lay[2]};border:1px solid #0003;border-radius:2px"></i> ${esc(lay[1])} layer · ${esc(e[2])}</div>
      <h3 style="margin-top:.3rem">${esc(e[3])}</h3><p class="small">${esc(e[4])}</p>
      ${e[5] ? `<div class="small"><b>Realised in Samriddhi by</b><div class="mono tiny" style="background:#f1f5f9;padding:.4rem;border-radius:6px;margin-top:.2rem">${esc(e[5])}</div></div>` : ''}
      <div class="small" style="margin-top:.8rem"><b>Outgoing (${out.length})</b>${out.map((r) => `<div><span class="muted">${r[2]} →</span> <a href="#" data-sel="${r[1]}">${esc(name(r[1]))}</a></div>`).join('') || '<div class="muted">none</div>'}</div>
      <div class="small" style="margin-top:.6rem"><b>Incoming (${inc.length})</b>${inc.map((r) => `<div><a href="#" data-sel="${r[0]}">${esc(name(r[0]))}</a> <span class="muted">→ ${r[2]}</span></div>`).join('') || '<div class="muted">none</div>'}</div>`;
    p.querySelectorAll('[data-sel]').forEach((a) => a.onclick = (ev) => { ev.preventDefault(); selected = null; select(a.dataset.sel); });
  };
  el.querySelectorAll('[data-l]').forEach((b) => b.onclick = () => { const k = b.dataset.l; if (visible.has(k)) { if (visible.size > 1) visible.delete(k); } else visible.add(k); b.classList.toggle('off', !visible.has(k)); fit(); });
  el.querySelector('#rel').onclick = (e) => { showAll = !showAll; e.target.textContent = showAll ? 'Hide relationships' : 'Show all relationships'; draw(); };
  el.querySelector('#fit').onclick = fit;
  const zoom = (f, cx = cv.clientWidth / 2, cy = cv.clientHeight / 2) => { const k = Math.min(4, Math.max(0.2, view.k * f)); view.x = cx - (cx - view.x) * (k / view.k); view.y = cy - (cy - view.y) * (k / view.k); view.k = k; apply(); };
  el.querySelector('#zi').onclick = () => zoom(1.25); el.querySelector('#zo').onclick = () => zoom(0.8);
  cv.addEventListener('wheel', (e) => { e.preventDefault(); const r = cv.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1.12 : 0.89, e.clientX - r.left, e.clientY - r.top); }, { passive: false });
  let drag = null;
  cv.addEventListener('mousedown', (e) => { if (e.target.closest('.ael,.arch-tools')) return; drag = { x: e.clientX - view.x, y: e.clientY - view.y }; cv.classList.add('drag'); });
  window.addEventListener('mousemove', (e) => { if (drag) { view.x = e.clientX - drag.x; view.y = e.clientY - drag.y; apply(); } });
  window.addEventListener('mouseup', () => { drag = null; cv.classList.remove('drag'); });
  svg.addEventListener('click', () => { if (selected) select(selected); });
  requestAnimationFrame(fit);
}
