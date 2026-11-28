import { api, auth, download } from '../api.js';
import { META, PALETTE, catLabel, chart, empty, esc, fmtDate, hrs, loading, modal, pct, sortableTable, statusBadge, toast } from '../ui.js';

const ratingCell = (v) => v.rating === null ? '<span class="muted">—</span>' : `<b>${v.rating}</b><span class="tiny muted">/5</span>`;

export default async function vendors(el) {
  const u = auth.user;
  el.innerHTML = loading();
  const list = (await api('/vendors')).data;
  const breachers = list.filter((v) => v.repeated_breaches);
  el.innerHTML = `<div class="page-head"><div><h1>${u.role === 'rwa_admin' ? 'Vendor management' : 'Vendor performance'}</h1>
    <p>All statistics are computed from assignment, incident and SLA-breach records. Click a column to sort and a row for details.</p></div>
    <div class="btn-row"><button class="btn" id="csv">⇩ CSV</button>${u.role === 'rwa_admin' ? '<button class="btn btn-accent" id="add">＋ Add vendor</button>' : ''}</div></div>
  ${breachers.length ? `<div class="alert alert-warn"><b>Repeated SLA breaches:</b> ${breachers.map((v) => `${esc(v.name)} (${v.sla_breaches})`).join(', ')}</div>` : ''}
  <div class="cols cols-2" style="margin-bottom:1rem">
    <div class="card"><div class="card-h"><h3>SLA compliance vs breaches</h3></div><div class="card-b"><div class="chart-box"><canvas id="c1"></canvas></div></div></div>
    <div class="card"><div class="card-h"><h3>Average resolution time (hours)</h3></div><div class="card-b"><div class="chart-box"><canvas id="c2"></canvas></div></div></div></div>
  <div class="card" id="tbl"></div>`;
  sortableTable(el.querySelector('#tbl'), list, [
    { key: 'name', label: 'Vendor', render: (v) => `<b>${esc(v.name)}</b>${v.active ? '' : ' <span class="badge b-gray">inactive</span>'}<div class="tiny muted mono">${esc(v.code)} · ${v.communities.map((c) => c.code).join(', ')}</div>` },
    { key: 'categories', label: 'Services', nosort: true, render: (v) => `<span class="small">${v.categories.map(catLabel).map(esc).join(', ')}</span>` },
    { key: 'assigned', label: 'Assigned', cls: 'right' }, { key: 'completed', label: 'Completed', cls: 'right' }, { key: 'pending', label: 'Pending', cls: 'right' },
    { key: 'avg_resolution_hours', label: 'Avg resolution', cls: 'right', render: (v) => hrs(v.avg_resolution_hours) },
    { key: 'sla_compliance_pct', label: 'SLA %', cls: 'right', render: (v) => `<b style="color:${v.sla_compliance_pct >= 80 ? 'var(--green)' : v.sla_compliance_pct >= 60 ? 'var(--amber)' : 'var(--red)'}">${pct(v.sla_compliance_pct)}</b>` },
    { key: 'sla_breaches', label: 'Breaches', cls: 'right', render: (v) => v.sla_breaches ? `<span class="badge ${v.repeated_breaches ? 'b-red' : 'b-amber'}">${v.sla_breaches}</span>` : '0' },
    { key: 'reopen_rate_pct', label: 'Reopen %', cls: 'right', render: (v) => pct(v.reopen_rate_pct) },
    { key: 'rating', label: 'Rating', cls: 'right', render: ratingCell },
  ], { onRow: (v) => { location.hash = `#/vendors/${v.vendor_id}`; }, initial: { key: 'rating', dir: -1 } });
  const act = list.filter((v) => v.assigned);
  const names = act.map((v) => v.name.split(' ').slice(0, 2).join(' '));
  chart(el.querySelector('#c1'), { type: 'bar', data: { labels: names, datasets: [
    { label: 'SLA compliance %', data: act.map((v) => v.sla_compliance_pct), backgroundColor: PALETTE[0] },
    { label: 'Breaches', data: act.map((v) => v.sla_breaches), backgroundColor: PALETTE[3], yAxisID: 'y1' }] },
    options: { scales: { y: { min: 0, max: 100 }, y1: { position: 'right', grid: { drawOnChartArea: false }, beginAtZero: true } } } });
  chart(el.querySelector('#c2'), { type: 'bar', data: { labels: names, datasets: [{ label: 'Avg hours', data: act.map((v) => v.avg_resolution_hours), backgroundColor: PALETTE[2] }] },
    options: { indexAxis: 'y', plugins: { legend: { display: false } } } });
  el.querySelector('#csv').onclick = () => download('/reports/vendors.csv');
  el.querySelector('#add')?.addEventListener('click', addVendor);
}

async function addVendor() {
  const body = `<div class="field"><label>Vendor / company name *</label><input type="text" name="name"></div>
    <div class="field"><label>Service categories *</label><div class="grid-2">${META.categories.map((c) => `<label class="check small"><input type="checkbox" name="categories" value="${c.key}"> ${esc(c.label)}</label>`).join('')}</div></div>
    <div class="grid-2"><div class="field"><label>Contact person</label><input type="text" name="contact_name"></div><div class="field"><label>Phone</label><input type="text" name="phone"></div></div>
    <div class="field"><label>Email</label><input type="email" name="email"></div>
    <div class="field"><label>Create vendor portal login – password (optional)</label><input type="password" name="login_password" autocomplete="new-password"><div class="hint">If set, the vendor can log in with the email above.</div></div>`;
  await modal({ title: 'Add vendor to your community', body, wide: true, actions: [{ label: 'Cancel', value: null }, { label: 'Add vendor', cls: 'btn-primary', onClick: async (m) => {
    const data = { categories: [...m.querySelectorAll('[name=categories]:checked')].map((x) => x.value) };
    ['name', 'contact_name', 'phone', 'email', 'login_password'].forEach((k) => { data[k] = m.querySelector(`[name=${k}]`).value; });
    const r = await api('/vendors', { method: 'POST', body: data });
    toast(`Vendor ${r.data.code} registered`, 'ok'); location.reload();
  } }] });
}

export async function detail(el, { id }) {
  const u = auth.user;
  el.innerHTML = loading();
  const v = (await api(`/vendors/${id}`)).data;
  el.innerHTML = `<div class="small" style="margin-bottom:.6rem"><a href="#/vendors">← Vendors</a></div>
  <div class="page-head"><div><h1>${esc(v.name)} ${v.active ? '' : '<span class="badge b-gray">inactive</span>'}</h1><p>${esc(v.code)} · ${esc(v.contact_name || '')} ${esc(v.phone || '')} ${esc(v.email || '')}</p></div>
    ${u.role === 'rwa_admin' ? `<div class="btn-row"><button class="btn" id="edit">Edit</button><button class="btn ${v.active ? 'btn-danger' : 'btn-primary'}" id="toggle">${v.active ? 'Deactivate' : 'Activate'}</button></div>` : ''}</div>
  <div class="kpis">${[['Assigned', v.assigned], ['Completed', v.completed], ['Pending', v.pending], ['Declined', v.declined], ['Avg resolution', hrs(v.avg_resolution_hours)],
    ['SLA compliance', pct(v.sla_compliance_pct)], ['SLA breaches', v.sla_breaches], ['Reopen rate', pct(v.reopen_rate_pct)], ['Acceptance', pct(v.acceptance_rate_pct)], ['Rating', v.rating ?? '—']]
    .map(([l, x]) => `<div class="kpi"><div class="lbl">${l}</div><div class="val">${x}</div></div>`).join('')}</div>
  <div class="card"><div class="card-h"><h3>Services & communities</h3></div><div class="card-b small">${v.categories.map((c) => `<span class="badge b-teal">${esc(catLabel(c))}</span>`).join(' ')}
    <div style="margin-top:.5rem">${v.communities.map((c) => `<span class="badge b-gray">${esc(c.name)}</span>`).join(' ')}</div></div></div>
  <div class="card"><div class="card-h"><h3>Assignment history (${v.assignments.length})</h3></div><div class="table-wrap"><table class="tbl"><thead><tr><th>Incident</th><th>Community</th><th>Severity</th><th>Assignment</th><th>Assigned</th><th>Completed</th><th>Deadline</th><th>Incident status</th></tr></thead><tbody>
    ${v.assignments.map((a) => `<tr class="click" data-href="#/incidents/${a.incident_id}"><td><span class="mono">${esc(a.ref)}</span><div class="small">${esc(a.title)}</div></td><td>${esc(a.community_code)}</td><td>${esc(a.severity)}</td>
      <td><span class="badge ${a.status === 'declined' ? 'b-red' : a.status === 'completed' ? 'b-green' : 'b-blue'}">${esc(a.status)}</span>${a.reason ? `<div class="tiny muted">${esc(a.reason)}</div>` : ''}</td>
      <td class="small">${fmtDate(a.assigned_at)}</td><td class="small">${fmtDate(a.completed_at)}</td><td class="small">${fmtDate(a.sla_deadline)}${a.completed_at && a.sla_deadline ? (a.completed_at <= a.sla_deadline ? ' ✔' : ' <span style="color:var(--red)">✖</span>') : ''}</td><td>${statusBadge(a.inc_status)}</td></tr>`).join('') || `<tr><td colspan="8">${empty('No assignments yet')}</td></tr>`}</tbody></table></div></div>
  <div class="card"><div class="card-h"><h3>SLA breaches (${v.breaches.length})</h3></div><div class="table-wrap"><table class="tbl"><tbody>
    ${v.breaches.map((b) => `<tr class="click" data-href="#/incidents/${b.incident_id}"><td class="mono">${esc(b.ref)}</td><td>${esc(b.title)}</td><td>${esc(b.severity)}</td><td class="small">deadline ${fmtDate(b.deadline)}</td><td class="small">detected ${fmtDate(b.detected_at)}</td></tr>`).join('') || `<tr><td>${empty('No breaches recorded', '✔')}</td></tr>`}</tbody></table></div></div>`;
  el.querySelectorAll('[data-href]').forEach((x) => x.onclick = () => { location.hash = x.dataset.href; });
  el.querySelector('#toggle')?.addEventListener('click', async () => {
    try { await api(`/vendors/${id}`, { method: 'PUT', body: { active: !v.active } }); toast('Vendor updated', 'ok'); detail(el, { id }); } catch (e) { toast(e.message, 'err'); }
  });
  el.querySelector('#edit')?.addEventListener('click', () => modal({ title: 'Edit vendor', wide: true,
    body: `<div class="field"><label>Name</label><input type="text" name="name" value="${esc(v.name)}"></div>
      <div class="field"><label>Service categories</label><div class="grid-2">${META.categories.map((c) => `<label class="check small"><input type="checkbox" name="categories" value="${c.key}" ${v.categories.includes(c.key) ? 'checked' : ''}> ${esc(c.label)}</label>`).join('')}</div></div>
      <div class="grid-3"><div class="field"><label>Contact</label><input type="text" name="contact_name" value="${esc(v.contact_name || '')}"></div><div class="field"><label>Phone</label><input type="text" name="phone" value="${esc(v.phone || '')}"></div><div class="field"><label>Email</label><input type="text" name="email" value="${esc(v.email || '')}"></div></div>`,
    actions: [{ label: 'Cancel', value: null }, { label: 'Save', cls: 'btn-primary', onClick: async (m) => {
      const data = { categories: [...m.querySelectorAll('[name=categories]:checked')].map((x) => x.value) };
      ['name', 'contact_name', 'phone', 'email'].forEach((k) => { data[k] = m.querySelector(`[name=${k}]`).value; });
      await api(`/vendors/${id}`, { method: 'PUT', body: data }); toast('Saved', 'ok'); detail(el, { id });
    } }] }));
}
