import { api, auth, download } from '../api.js';
import { empty, esc, fmtDate, loading, options, slaChip, statusBadge, toast } from '../ui.js';

export default async function sla(el) {
  const u = auth.user;
  el.innerHTML = loading();
  const comms = (await api('/communities')).data;
  let cid = u.community_id || comms[0]?.id;
  const draw = async () => {
    const [ov, pol] = await Promise.all([api('/sla/overview'), cid ? api('/sla/policies', { query: { community_id: cid } }) : { data: [] }]);
    const o = ov.data, s = o.summary;
    const canEdit = u.role === 'rwa_admin' && cid === u.community_id;
    el.innerHTML = `<div class="page-head"><div><h1>SLA management & escalations</h1><p>Deadlines come from each community's policy. The SLA engine checks every minute, records breaches and escalates automatically (level +1 per extra SLA period, max 3; level ≥ 2 notifies the PMC).</p></div>
      <div class="btn-row">${u.role !== 'vendor' ? '<button class="btn" id="csv">⇩ Breaches CSV</button><button class="btn btn-primary" id="run">▶ Run SLA check now</button>' : ''}</div></div>
    <div class="kpis"><div class="kpi info"><div class="lbl">Active with deadline</div><div class="val">${s.active}</div></div>
      <div class="kpi good"><div class="lbl">On track</div><div class="val">${s.on_track}</div></div><div class="kpi warn"><div class="lbl">At risk (&lt;25% left)</div><div class="val">${s.at_risk}</div></div>
      <div class="kpi bad"><div class="lbl">Overdue</div><div class="val">${s.overdue}</div></div><div class="kpi"><div class="lbl">Breach records</div><div class="val">${s.breaches_total}</div></div>
      <div class="kpi vio"><div class="lbl">Escalations</div><div class="val">${s.escalations_total}</div></div></div>
    <div class="cols cols-main"><div>
      <div class="card"><div class="card-h"><h3>Live deadlines</h3><span class="tiny muted">sorted by deadline</span></div><div class="table-wrap"><table class="tbl"><thead><tr><th>Incident</th><th>Status</th><th>Severity</th><th>Vendor</th><th>Deadline</th><th>Remaining</th></tr></thead><tbody>
      ${o.active.map((a) => `<tr class="click" data-href="#/incidents/${a.id}"><td><span class="mono">${esc(a.ref)}</span><div class="small">${esc(a.title)}</div></td><td>${statusBadge(a.status)}${a.escalation_level ? ` <span class="badge b-red">L${a.escalation_level}</span>` : ''}</td>
        <td>${esc(a.severity)} · ${a.sla_hours}h</td><td class="small">${esc(a.vendor_name || '—')}</td><td class="small nowrap">${fmtDate(a.sla_deadline)}</td><td>${slaChip(a.sla)}</td></tr>`).join('') || `<tr><td colspan="6">${empty('No active incidents with an SLA', '✔')}</td></tr>`}</tbody></table></div></div>
      <div class="card"><div class="card-h"><h3>Escalation history</h3></div><div class="table-wrap"><table class="tbl"><thead><tr><th>When</th><th>Incident</th><th>Level</th><th>Trigger</th><th>Reason</th></tr></thead><tbody>
      ${o.escalations.slice(0, 60).map((x) => `<tr class="click" data-href="#/incidents/${x.incident_id}"><td class="small nowrap">${fmtDate(x.created_at)}</td><td class="mono">${esc(x.ref)}</td><td><span class="badge b-red">L${x.level}</span></td>
        <td>${x.trigger === 'sla_engine' ? '<span class="badge b-violet">automatic</span>' : `<span class="badge b-amber">manual</span><div class="tiny muted">${esc(x.actor_name || '')}</div>`}</td><td class="small">${esc(x.reason)}</td></tr>`).join('') || `<tr><td colspan="5">${empty('No escalations')}</td></tr>`}</tbody></table></div></div>
    </div><div>
      <div class="card"><div class="card-h"><h3>SLA policy</h3>${comms.length > 1 ? `<select id="cs" style="width:auto">${options(comms.map((c) => [c.id, c.code + ' – ' + c.name]), cid)}</select>` : ''}</div><div class="card-b">
        <form id="pf"><table class="tbl"><thead><tr><th>Severity</th><th>Hours</th><th>Default</th></tr></thead><tbody>
        ${pol.data.map((p) => `<tr><td style="text-transform:capitalize"><b>${p.severity}</b></td><td>${canEdit ? `<input type="number" min="1" max="2160" name="${p.severity}" value="${p.hours}" style="width:90px">` : `<b>${p.hours}</b> h`}</td><td class="small muted">${p.default_hours} h</td></tr>`).join('')}</tbody></table>
        ${canEdit ? '<button class="btn btn-primary" style="margin-top:.7rem">Save policy</button><p class="tiny muted">Changes apply to incidents stamped from now on and are recorded in the audit trail (SLAPolicy contract when blockchain is enabled).</p>'
          : '<p class="tiny muted" style="margin-top:.6rem">Only this community\'s RWA admin can change its policy (federated governance).</p>'}</form>
        ${pol.data[0]?.updated_at ? `<p class="tiny muted">Last updated ${fmtDate(pol.data.find((p) => p.updated_at)?.updated_at)} ${pol.data.find((p) => p.updated_by_name)?.updated_by_name ? 'by ' + esc(pol.data.find((p) => p.updated_by_name).updated_by_name) : ''}</p>` : ''}</div></div>
      <div class="card"><div class="card-h"><h3>Recent SLA breaches</h3></div><div class="card-b small">${o.breaches.slice(0, 15).map((b) => `<div style="padding:.35rem 0;border-bottom:1px solid var(--line)"><a href="#/incidents/${b.incident_id}" class="mono">${esc(b.ref)}</a> · ${esc(b.severity)} · ${esc(b.vendor_name || 'no vendor')}<div class="tiny muted">deadline ${fmtDate(b.deadline)} · detected ${fmtDate(b.detected_at)}</div></div>`).join('') || empty('No breaches', '✔')}</div></div>
    </div></div>`;
    el.querySelectorAll('[data-href]').forEach((x) => x.onclick = () => { location.hash = x.dataset.href; });
    el.querySelector('#cs')?.addEventListener('change', (e) => { cid = +e.target.value; draw(); });
    el.querySelector('#csv')?.addEventListener('click', () => download('/reports/sla.csv'));
    el.querySelector('#run')?.addEventListener('click', async () => {
      try { const r = (await api('/sla/check', { method: 'POST' })).data; toast(`SLA check: ${r.overdue_incidents} overdue, ${r.new_breaches} new breaches, ${r.new_escalations} new escalations`, 'ok'); draw(); }
      catch (e) { toast(e.message, 'err'); }
    });
    const pf = el.querySelector('#pf');
    if (canEdit) pf.onsubmit = async (e) => {
      e.preventDefault();
      try { const r = await api('/sla/policies', { method: 'PUT', body: { policies: Object.fromEntries(new FormData(pf)) } });
        toast(r.data.changed.length ? `Updated ${r.data.changed.length} severity level(s)` : 'No changes', 'ok'); draw(); }
      catch (err) { toast(err.message, 'err'); }
    };
  };
  await draw();
}
