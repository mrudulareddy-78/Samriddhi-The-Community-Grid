import { api, auth } from '../api.js';
import { empty, esc, fmtDate, loading, modal, toast } from '../ui.js';

export default async function communities(el) {
  const u = auth.user;
  if (['rwa_admin', 'resident'].includes(u.role)) { location.hash = `#/communities/${u.community_id}`; return; }
  el.innerHTML = loading();
  const list = (await api('/communities')).data;
  el.innerHTML = `<div class="page-head"><div><h1>Communities</h1><p>${u.role === 'pmc' ? 'Communities managed by your PMC organisation.' : 'Communities visible to your role.'} The data model supports adding further communities without redesign.</p></div></div>
  <div class="inc-grid">${list.map((c) => `<div class="card card-b click" data-href="#/communities/${c.id}" style="cursor:pointer">
    <div class="mono tiny muted">${esc(c.code)} · ${esc(c.pmc_name || 'no PMC')}</div><h3>${esc(c.name)}</h3><div class="small muted">${esc(c.address || c.city)}</div>
    <div class="kpis" style="grid-template-columns:repeat(3,1fr);margin:.8rem 0 0">${[['Incidents', c.incidents], ['Open', c.open_incidents], ['Vendors', c.vendors]].map(([l, v]) => `<div><div class="tiny muted">${l}</div><b style="font-size:1.2rem">${v}</b></div>`).join('')}</div></div>`).join('') || empty('No communities')}</div>`;
  el.querySelectorAll('[data-href]').forEach((x) => x.onclick = () => { location.hash = x.dataset.href; });
}

export async function detail(el, { id }) {
  const u = auth.user;
  el.innerHTML = loading();
  const c = (await api(`/communities/${id}`)).data;
  const canEdit = u.role === 'rwa_admin' && u.community_id === c.id;
  el.innerHTML = `<div class="page-head"><div><h1>${esc(c.name)}</h1><p>${esc(c.code)} · ${esc(c.city)} · managed by ${esc(c.pmc_name || '—')}</p></div>
    <div class="btn-row"><a class="btn" href="#/dashboard?community_id=${c.id}">▦ Dashboard</a><a class="btn" href="#/incidents?community_id=${c.id}">☰ Incidents</a>${canEdit ? '<button class="btn btn-primary" id="edit">Edit details</button>' : ''}</div></div>
  <div class="cols cols-2"><div class="card"><div class="card-h"><h3>Community information</h3></div><div class="card-b"><dl class="kv">
    <dt>Address</dt><dd>${esc(c.address || '—')}</dd><dt>Blocks / towers</dt><dd>${esc(c.blocks || '—')}</dd><dt>Units</dt><dd>${c.units}</dd>
    <dt>RWA contact</dt><dd>${esc(c.contact_email || '—')}</dd><dt>RWA admins</dt><dd>${c.admins.map((a) => `${esc(a.name)} <span class="tiny muted">${esc(a.email)}</span>`).join('<br>') || '—'}</dd>
    <dt>Onboarded</dt><dd>${fmtDate(c.created_at, false)}</dd></dl></div></div>
  <div class="card"><div class="card-h"><h3>SLA policy (community-specific)</h3><a class="small" href="#/sla">Manage →</a></div><div class="card-b"><table class="tbl"><tbody>
    ${['critical', 'high', 'medium', 'low'].map((s) => { const p = c.sla_policies.find((x) => x.severity === s); return `<tr><td style="text-transform:capitalize"><b>${s}</b></td><td>${p ? p.hours + ' hours' : 'default'}</td></tr>`; }).join('')}</tbody></table></div></div></div>
  ${c.residents ? `<div class="card" style="margin-top:1rem"><div class="card-h"><h3>Registered residents (${c.residents.length})</h3></div><div class="table-wrap"><table class="tbl"><thead><tr><th>Flat</th><th>Name</th><th>Email</th><th>Phone</th><th>Registered</th></tr></thead><tbody>
    ${c.residents.map((r) => `<tr><td class="mono">${esc(r.flat_no)}</td><td>${esc(r.name)}</td><td class="small">${esc(r.email)}</td><td class="small">${esc(r.phone || '')}</td><td class="small">${fmtDate(r.created_at, false)}</td></tr>`).join('')}</tbody></table></div></div>` : ''}`;
  el.querySelector('#edit')?.addEventListener('click', () => modal({ title: 'Edit community', body: ['name', 'address', 'blocks', 'units', 'contact_email'].map((k) =>
    `<div class="field"><label>${k.replace('_', ' ')}</label><input type="${k === 'units' ? 'number' : 'text'}" name="${k}" value="${esc(c[k] ?? '')}"></div>`).join(''),
    actions: [{ label: 'Cancel', value: null }, { label: 'Save', cls: 'btn-primary', onClick: async (m) => {
      const body = Object.fromEntries([...m.querySelectorAll('input')].map((i) => [i.name, i.value]));
      await api(`/communities/${id}`, { method: 'PUT', body }); toast('Community updated', 'ok'); detail(el, { id });
    } }] }));
}
