import { api, auth } from '../api.js';
import { esc } from '../ui.js';

export default async function landing(root) {
  let comms = [];
  try { comms = (await api('/communities/public')).data; } catch { /* offline */ }
  const loggedIn = !!auth.token;
  root.innerHTML = `<div class="landing">
  <nav class="land-nav"><a class="brand" href="#/"><span class="brand-mark">S</span><span>SAMRIDDHI<small>THE COMMUNITY GRID</small></span></a>
    <div class="btn-row"><a class="btn btn-ghost" style="color:#fff" href="#/architecture">Architecture</a>
    ${loggedIn ? '<a class="btn btn-accent" href="#/dashboard">Open dashboard</a>' : '<a class="btn btn-ghost" style="color:#fff" href="#/register">Register</a><a class="btn btn-accent" href="#/login">Log in</a>'}</div></nav>
  <header class="hero"><div class="hero-grid"><div>
    <span class="pill">AI-assisted · Tamper-evident · Federated</span>
    <h1>Civic incident management for <span>Indian residential communities</span></h1>
    <p class="lead">Samriddhi replaces WhatsApp complaint threads and paper registers with an accountable digital workflow,
      from a resident's photo to a vendor's fix. Every step is SLA-tracked, evidence-hashed and written to a verifiable audit chain.</p>
    <div class="btn-row" style="margin-top:1.4rem"><a class="btn btn-accent btn-lg" href="#/login">Explore the live demo →</a>
      <a class="btn btn-lg" style="background:transparent;color:#fff;border-color:rgba(255,255,255,.35)" href="#/architecture">View ArchiMate model</a></div>
    <p class="small" style="margin-top:1rem;color:#8fb0bb">${comms.length} communities in this installation: ${comms.map((c) => esc(c.name)).join(' · ')}</p>
  </div>
  <div class="hero-card"><h3 style="color:#fff;margin-bottom:.6rem">Incident lifecycle</h3>
    ${[['Report', 'Resident submits photo, location and description'], ['AI validation', 'CLIP zero-shot check, or a clearly labelled fallback'],
       ['Stamp', 'RWA admin verifies and sets severity; SLA clock starts'], ['Assign', 'Category-matched vendor accepts or declines'],
       ['Resolve', 'Progress updates and after-photos as evidence'], ['Close & audit', 'Approval is hash-chained; optional Polygon anchoring']]
      .map(([t, d], i) => `<div class="flow-step"><span class="n">${i + 1}</span><div><b>${t}</b><div class="d">${d}</div></div></div>`).join('')}
  </div></div></header>
  <section class="section"><h2>Built for accountability, not just ticketing</h2>
    <div class="feature-grid">
    ${[['◎', 'AI image validation', 'Zero-shot CLIP classification against incident prompts flags irrelevant, mismatched or reused photos. A human always makes the final decision.'],
       ['⏱', 'SLA enforcement', 'Severity-based deadlines per community, live countdowns, automatic breach detection and multi-level escalation to the PMC.'],
       ['⛓', 'Tamper-evident audit', 'Every governance action is SHA-256 hash-chained. Seven Solidity contracts can anchor events on Polygon Amoy when configured.'],
       ['▣', 'Evidence integrity', 'Photos and PDFs are stored with SHA-256 and IPFS-style content IDs, with optional Pinata pinning and before/after records.'],
       ['⚒', 'Vendor accountability', 'Acceptance, resolution time, SLA compliance, reopen rate and rating are all computed from real assignment records.'],
       ['◩', 'Federated governance', 'Each RWA controls its own incidents, vendors and SLA policy. PMCs get consolidated, comparative oversight.']]
      .map(([i, t, d]) => `<div class="feature"><div class="ic">${i}</div><h3>${t}</h3><p>${d}</p></div>`).join('')}
    </div></section>
  <section class="section" style="padding-top:0"><h2>Six stakeholder experiences</h2>
    <div class="stake-grid">${[['Resident', 'Report, track, reopen'], ['RWA Admin', 'Verify, assign, close'], ['PMC', 'Cross-community oversight'],
      ['Vendor', 'Accept, update, resolve'], ['Auditor', 'Read-only integrity checks'], ['Insurer', 'Verified claim evidence']]
      .map(([t, d]) => `<div class="stake"><b>${t}</b>${d}</div>`).join('')}</div>
    <div class="honesty" style="margin-top:1.6rem"><b>Transparency note:</b> by default this installation runs fully offline. AI uses CLIP only when the
      optional model is installed; otherwise the UI labels results as a heuristic fallback. Governance events go to a local hash chain and are
      labelled "local", never presented as blockchain transactions, unless Polygon Amoy is configured. Compliance tracking organises evidence
      and does not certify regulatory compliance.</div>
  </section>
  <footer class="land-footer">Samriddhi – The Community Grid · Academic prototype · Runs locally with Python + SQLite</footer></div>`;
}
