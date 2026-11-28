import { api, auth, download } from '../api.js';
import { esc, fmtDate, hrs, loading, pct } from '../ui.js';

const REPORTS = [
  ['incidents', 'Incident register', 'All incidents you can access with lifecycle timestamps, vendor, SLA and AI fields.', ['resident', 'rwa_admin', 'pmc', 'auditor', 'insurer', 'vendor']],
  ['sla', 'SLA breach report', 'Every recorded SLA breach with deadline, detection time, vendor and escalation level.', ['rwa_admin', 'pmc', 'auditor', 'vendor', 'insurer']],
  ['vendors', 'Vendor performance', 'Computed vendor statistics: assignments, resolution time, SLA %, breaches, rating.', ['rwa_admin', 'pmc', 'auditor', 'vendor']],
  ['compliance', 'Compliance register', 'Compliance records with linked incidents and review status.', ['rwa_admin', 'pmc', 'auditor', 'insurer']],
  ['audit', 'Audit trail', 'Full hash-chained audit log with prev-hash/hash pairs and anchoring status.', ['rwa_admin', 'pmc', 'auditor']],
];

export default async function reports(el) {
  const u = auth.user;
  el.innerHTML = loading();
  const d = (await api('/analytics/dashboard')).data;
  const k = d.kpis;
  el.innerHTML = `<div class="page-head no-print"><div><h1>Reports & exports</h1><p>Download CSV files (open in Excel) or print the summary below to PDF using your browser's “Save as PDF”.</p></div>
    <button class="btn btn-primary" id="print">🖨 Print summary / Save as PDF</button></div>
  <div class="cols cols-3 no-print" style="margin-bottom:1.2rem">${REPORTS.filter((r) => r[3].includes(u.role)).map(([key, t, desc]) => `<div class="card card-b"><h3>${t}</h3><p class="small muted">${desc}</p><button class="btn" data-r="${key}">⇩ Download CSV</button></div>`).join('')}</div>
  <div class="card"><div class="card-b">
    <h2>Samriddhi – incident & SLA summary</h2><p class="small muted">Scope: ${esc(u.community?.name || u.pmc?.name || u.vendor?.name || u.org_name || 'all communities')} · generated ${fmtDate(d.generated_at)} by ${esc(u.name)}</p>
    <table class="tbl" style="max-width:720px"><tbody>${[['Total incidents', k.total], ['Pending verification', k.pending_verification], ['In progress', k.in_progress], ['Resolved / closed', k.resolved],
      ['Rejected', k.rejected], ['Overdue now', k.overdue], ['Escalated now', k.escalated], ['Critical open', k.critical_open],
      ['SLA compliance', `${pct(k.sla_compliance_pct)} (${k.sla_met}/${k.sla_evaluated})`], ['Average resolution time', hrs(k.avg_resolution_hours)]].map(([a, b]) => `<tr><td>${a}</td><td><b>${b}</b></td></tr>`).join('')}</tbody></table>
    <h3 style="margin-top:1rem">By category</h3><table class="tbl" style="max-width:720px"><tbody>${d.by_category.map((c) => `<tr><td>${esc(c.label)}</td><td class="right">${c.count}</td></tr>`).join('')}</tbody></table>
    ${d.communities.length > 1 ? `<h3 style="margin-top:1rem">By community</h3><table class="tbl"><thead><tr><th>Community</th><th>Total</th><th>Open</th><th>Overdue</th><th>SLA %</th><th>Avg resolution</th></tr></thead><tbody>${d.communities.map((c) => `<tr><td>${esc(c.name)}</td><td>${c.total}</td><td>${c.open}</td><td>${c.overdue}</td><td>${pct(c.sla_compliance_pct)}</td><td>${hrs(c.avg_resolution_hours)}</td></tr>`).join('')}</tbody></table>` : ''}
    ${d.vendors.length ? `<h3 style="margin-top:1rem">Vendors</h3><table class="tbl"><thead><tr><th>Vendor</th><th>Assigned</th><th>Completed</th><th>SLA %</th><th>Breaches</th><th>Rating</th></tr></thead><tbody>${d.vendors.map((v) => `<tr><td>${esc(v.name)}</td><td>${v.assigned}</td><td>${v.completed}</td><td>${pct(v.sla_compliance_pct)}</td><td>${v.sla_breaches}</td><td>${v.rating ?? '—'}</td></tr>`).join('')}</tbody></table>` : ''}
    <p class="tiny muted" style="margin-top:1rem">Definitions: ${esc(d.definitions.sla_compliance)}. ${esc(d.definitions.vendor_rating)}. Figures are computed from stored records at the time of generation.</p>
  </div></div>`;
  el.querySelector('#print').onclick = () => window.print();
  el.querySelectorAll('[data-r]').forEach((b) => b.onclick = () => download(`/reports/${b.dataset.r}.csv`));
}
