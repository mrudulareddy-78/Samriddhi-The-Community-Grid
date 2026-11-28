import { api, auth } from '../api.js';
import { ago, empty, esc, fmtDate, loading, showFormError, toast } from '../ui.js';

export default async function notifications(el) {
  el.innerHTML = loading();
  const r = await api('/notifications');
  el.innerHTML = `<div class="page-head"><div><h1>Notifications</h1><p>${r.unread} unread · updates on incidents you reported, manage or are assigned to.</p></div>
    <button class="btn" id="all">Mark all as read</button></div>
  <div class="card">${r.data.map((n) => `<div class="dropdown-like" style="padding:.75rem 1rem;border-bottom:1px solid var(--line);display:flex;gap:.8rem;cursor:pointer;${n.is_read ? '' : 'background:#f0fbf9'}" data-id="${n.id}" data-inc="${n.incident_id || ''}">
    <span>${n.level === 'danger' ? '🔴' : n.level === 'warning' ? '🟠' : '🔵'}</span><div style="flex:1"><div>${esc(n.message)}</div><div class="tiny muted">${n.ref ? esc(n.ref) + ' · ' : ''}${fmtDate(n.created_at)} · ${ago(n.created_at)}</div></div>
    ${n.is_read ? '' : '<span class="badge b-teal">new</span>'}</div>`).join('') || empty('No notifications yet', '🔔')}</div>`;
  el.querySelector('#all').onclick = async () => { await api('/notifications/read', { method: 'POST', body: {} }); toast('All marked as read', 'ok'); notifications(el); };
  el.querySelectorAll('[data-id]').forEach((d) => d.onclick = async () => {
    await api('/notifications/read', { method: 'POST', body: { ids: [d.dataset.id] } }).catch(() => {});
    if (d.dataset.inc) location.hash = `#/incidents/${d.dataset.inc}`; else notifications(el);
  });
}

export async function profile(el) {
  const u = (await api('/auth/me')).data;
  el.innerHTML = `<div class="page-head"><div><h1>My profile</h1></div></div><div class="cols cols-2"><div class="card"><div class="card-b"><dl class="kv">
    <dt>Name</dt><dd>${esc(u.name)}</dd><dt>Email</dt><dd>${esc(u.email)}</dd><dt>Role</dt><dd>${esc(u.role)}</dd>
    ${u.community ? `<dt>Community</dt><dd>${esc(u.community.name)}</dd>` : ''}${u.flat_no ? `<dt>Flat</dt><dd>${esc(u.flat_no)}</dd>` : ''}
    ${u.pmc ? `<dt>PMC</dt><dd>${esc(u.pmc.name)}</dd>` : ''}${u.vendor ? `<dt>Vendor</dt><dd>${esc(u.vendor.name)} (${esc(u.vendor.code)})</dd>` : ''}
    ${u.org_name ? `<dt>Organisation</dt><dd>${esc(u.org_name)}</dd>` : ''}<dt>Last login</dt><dd>${fmtDate(u.last_login_at)}</dd></dl></div></div>
  <form class="card card-b" id="pw"><h3>Change password</h3><div class="field"><label>Current password</label><input type="password" name="current_password" autocomplete="current-password"></div>
    <div class="field"><label>New password</label><input type="password" name="new_password" autocomplete="new-password"><div class="hint">8+ characters, at least one letter and one digit. Other sessions are signed out.</div></div>
    <div class="btn-row"><button class="btn btn-primary">Update password</button><button type="button" class="btn" id="lo">Sign out all devices</button></div></form></div>`;
  const f = el.querySelector('#pw');
  f.onsubmit = async (e) => {
    e.preventDefault();
    try { const r = await api('/auth/change-password', { method: 'POST', body: Object.fromEntries(new FormData(f)) }); auth.set(r.data.token); f.reset(); toast('Password changed', 'ok'); }
    catch (err) { showFormError(f, err); }
  };
  el.querySelector('#lo').onclick = async () => { await api('/auth/logout-all', { method: 'POST' }); auth.clear(); location.hash = '#/login'; };
}
