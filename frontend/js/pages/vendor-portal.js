import { api, auth } from '../api.js';
import { incidentCard } from './incidents.js';
import { empty, esc, fmtDate, hrs, loading, pct, statusBadge } from '../ui.js';

export default async function vendorPortal(el) {
  el.innerHTML = loading();
  const [me, active, done] = await Promise.all([
    api('/vendor/me'),
    api('/incidents', { query: { status: 'ASSIGNED,ACCEPTED,IN_PROGRESS,ESCALATED', sort: 'deadline', page_size: 50 } }),
    api('/incidents', { query: { status: 'RESOLVED,CLOSED', sort: 'updated', page_size: 10 } })]);
  const v = me.data;
  const mineActive = active.data.filter((i) => i.assigned_vendor_id === auth.user.vendor_id);
  const pending = mineActive.filter((i) => i.status === 'ASSIGNED' || (i.status === 'ESCALATED' && !i.vendor_name));
  el.innerHTML = `<div class="page-head"><div><h1>${esc(v.name)}</h1><p>${esc(v.code)} · ${v.categories.map(esc).join(', ')} · serves ${v.communities.map((c) => esc(c.name)).join(', ')}</p></div></div>
  <div class="kpis">
    <div class="kpi info"><div class="lbl">Active assignments</div><div class="val">${mineActive.length}</div><div class="sub">${pending.length} awaiting your response</div></div>
    <div class="kpi good"><div class="lbl">Completed (approved)</div><div class="val">${v.completed}</div><div class="sub">${v.resolved_awaiting_approval} awaiting RWA approval</div></div>
    <div class="kpi ${v.sla_compliance_pct >= 80 ? 'good' : 'warn'}"><div class="lbl">SLA compliance</div><div class="val">${pct(v.sla_compliance_pct)}</div><div class="sub">${v.sla_met}/${v.sla_evaluated} within deadline</div></div>
    <div class="kpi"><div class="lbl">Avg resolution</div><div class="val">${hrs(v.avg_resolution_hours)}</div><div class="sub">assignment → resolution</div></div>
    <div class="kpi ${v.sla_breaches ? 'bad' : ''}"><div class="lbl">SLA breaches</div><div class="val">${v.sla_breaches}</div><div class="sub">${v.overdue_open} currently overdue</div></div>
    <div class="kpi vio"><div class="lbl">Performance rating</div><div class="val">${v.rating ?? '—'}<span class="small muted"> / 5</span></div><div class="sub">acceptance ${pct(v.acceptance_rate_pct)} · reopen ${pct(v.reopen_rate_pct)}</div></div>
  </div>
  <h2>Active work <span class="small muted">sorted by SLA deadline</span></h2>
  ${mineActive.length ? `<div class="inc-grid">${mineActive.map(incidentCard).join('')}</div>` : `<div class="card">${empty('No active assignments. New assignments appear here and in your notifications.', '✔')}</div>`}
  <div class="card" style="margin-top:1.2rem"><div class="card-h"><h3>Recently completed</h3><a class="small" href="#/incidents">Full history →</a></div>
    <div class="table-wrap"><table class="tbl"><thead><tr><th>Ref</th><th>Incident</th><th>Status</th><th>Resolved</th><th>SLA</th></tr></thead><tbody>
    ${done.data.map((i) => `<tr class="click" data-href="#/incidents/${i.id}"><td class="mono">${esc(i.ref)}</td><td>${esc(i.title)}<div class="tiny muted">${esc(i.community_code)} · ${esc(i.location)}</div></td>
      <td>${statusBadge(i.status)}</td><td class="small">${fmtDate(i.resolved_at)}</td><td>${i.sla.state === 'met' ? '<span class="sla-chip sla-met">met</span>' : i.sla.state === 'missed' ? '<span class="sla-chip sla-missed">missed</span>' : '—'}</td></tr>`).join('') || '<tr><td colspan="5">' + empty('Nothing completed yet') + '</td></tr>'}</tbody></table></div></div>`;
  el.querySelectorAll('[data-href]').forEach((x) => x.onclick = () => { location.hash = x.dataset.href; });
}
