// Samriddhi SPA – router, auth state and application shell.
import { api, auth } from './api.js';
import { $, destroyCharts, esc, errorBox, loading, setMeta, toast, ago, META } from './ui.js';

const routes = [];
const route = (pattern, loader, opts = {}) => routes.push({ re: new RegExp('^' + pattern.replace(/:(\w+)/g, '(?<$1>[^/]+)') + '$'), loader, ...opts });

route('/', () => import('./pages/landing.js'), { public: true, bare: true });
route('/login', () => import('./pages/auth.js'), { public: true, bare: true, fn: 'login' });
route('/register', () => import('./pages/auth.js'), { public: true, bare: true, fn: 'register' });
route('/dashboard', () => import('./pages/dashboard.js'), { title: 'Dashboard' });
route('/incidents', () => import('./pages/incidents.js'), { title: 'Incidents' });
route('/queue', () => import('./pages/incidents.js'), { title: 'Verification Queue', fn: 'queue' });
route('/incidents/new', () => import('./pages/report.js'), { title: 'Report an Incident', roles: ['resident'] });
route('/incidents/:id', () => import('./pages/incident-detail.js'), { title: 'Incident' });
route('/vendor', () => import('./pages/vendor-portal.js'), { title: 'Vendor Portal', roles: ['vendor'] });
route('/vendors', () => import('./pages/vendors.js'), { title: 'Vendors', roles: ['rwa_admin', 'pmc', 'auditor'] });
route('/vendors/:id', () => import('./pages/vendors.js'), { title: 'Vendor', fn: 'detail' });
route('/sla', () => import('./pages/sla.js'), { title: 'SLA & Escalations', roles: ['rwa_admin', 'pmc', 'auditor', 'vendor'] });
route('/portfolio', () => import('./pages/portfolio.js'), { title: 'Portfolio Overview', roles: ['pmc', 'auditor'] });
route('/communities', () => import('./pages/communities.js'), { title: 'Communities' });
route('/communities/:id', () => import('./pages/communities.js'), { title: 'Community', fn: 'detail' });
route('/compliance', () => import('./pages/compliance.js'), { title: 'Compliance', roles: ['rwa_admin', 'pmc', 'auditor', 'insurer'] });
route('/insurance', () => import('./pages/insurance.js'), { title: 'Insurance Claims', roles: ['rwa_admin', 'pmc', 'auditor', 'insurer'] });
route('/audit', () => import('./pages/audit.js'), { title: 'Audit Trail', roles: ['auditor', 'rwa_admin', 'pmc'] });
route('/ledger', () => import('./pages/audit.js'), { title: 'Blockchain Ledger', roles: ['auditor', 'rwa_admin', 'pmc'], fn: 'ledger' });
route('/architecture', () => import('./pages/architecture.js'), { title: 'Enterprise Architecture (ArchiMate)', publicOk: true });
route('/reports', () => import('./pages/reports.js'), { title: 'Reports & Exports' });
route('/notifications', () => import('./pages/notifications.js'), { title: 'Notifications' });
route('/profile', () => import('./pages/notifications.js'), { title: 'My Profile', fn: 'profile' });

const NAV = {
  resident: [['Overview', [['dashboard', '▦', 'Community Dashboard'], ['incidents/new', '＋', 'Report Incident'], ['incidents', '☰', 'My Incidents'], ['notifications', '🔔', 'Notifications']]]],
  rwa_admin: [['Operations', [['dashboard', '▦', 'Dashboard'], ['queue', '✔', 'Verification Queue', 'queue'], ['incidents', '☰', 'All Incidents'], ['sla', '⏱', 'SLA & Escalations', 'overdue']]],
              ['Management', [['vendors', '⚒', 'Vendors'], ['communities', '⌂', 'Community'], ['compliance', '§', 'Compliance'], ['insurance', '⛨', 'Insurance Claims']]],
              ['Governance', [['audit', '⛓', 'Audit Trail'], ['ledger', '⧉', 'Blockchain Ledger'], ['reports', '⇩', 'Reports']]]],
  pmc: [['Portfolio', [['portfolio', '◩', 'Portfolio Overview'], ['dashboard', '▦', 'Analytics'], ['incidents', '☰', 'Incidents'], ['sla', '⏱', 'SLA & Escalations', 'overdue']]],
        ['Oversight', [['vendors', '⚒', 'Vendor Performance'], ['communities', '⌂', 'Communities'], ['compliance', '§', 'Compliance'], ['insurance', '⛨', 'Claims']]],
        ['Governance', [['audit', '⛓', 'Audit Trail'], ['ledger', '⧉', 'Blockchain Ledger'], ['reports', '⇩', 'Reports']]]],
  vendor: [['Work', [['vendor', '⚒', 'My Assignments'], ['incidents', '☰', 'Incident History'], ['sla', '⏱', 'SLA Deadlines'], ['notifications', '🔔', 'Notifications']]]],
  auditor: [['Assurance', [['audit', '⛓', 'Audit Trail & Integrity'], ['ledger', '⧉', 'Blockchain Ledger'], ['incidents', '☰', 'Incident Records'], ['compliance', '§', 'Compliance']]],
            ['Analysis', [['dashboard', '▦', 'Analytics'], ['portfolio', '◩', 'Portfolio'], ['sla', '⏱', 'SLA & Escalations'], ['vendors', '⚒', 'Vendors'], ['insurance', '⛨', 'Insurance'], ['reports', '⇩', 'Reports']]]],
  insurer: [['Claims', [['insurance', '⛨', 'Claims & Eligible Records'], ['incidents', '☰', 'Verified Incidents'], ['compliance', '§', 'Compliance Records'], ['reports', '⇩', 'Reports']]]],
};
const HOME = { resident: 'dashboard', rwa_admin: 'dashboard', pmc: 'portfolio', vendor: 'vendor', auditor: 'audit', insurer: 'insurance' };
const ROLE_LABEL = { resident: 'Resident', rwa_admin: 'RWA Admin', pmc: 'PMC Manager', vendor: 'Vendor', auditor: 'Auditor', insurer: 'Insurer' };

export const app = { refreshUser, navigate: (h) => { location.hash = h; }, home: () => '#/' + HOME[auth.user?.role || 'resident'] };
let chainStatus = null, aiStatus = null, counters = {};

async function refreshUser() {
  if (!auth.token) { auth.user = null; return null; }
  try { auth.user = (await api('/auth/me')).data; } catch { auth.user = null; }
  return auth.user;
}

async function loadCounters() {
  const u = auth.user; counters = {};
  try {
    if (u.role === 'rwa_admin') counters.queue = (await api('/incidents', { query: { queue: 'verification', page_size: 1 } })).total;
    if (['rwa_admin', 'pmc'].includes(u.role)) counters.overdue = (await api('/incidents', { query: { sla: 'overdue', page_size: 1 } })).total;
  } catch { /* non-fatal */ }
}

function shell(r) {
  const u = auth.user;
  const ctx = u.community ? `${u.community.name}<br><span class="tiny">${esc(u.community.city)}</span>`
    : u.pmc ? `${u.pmc.name}` : u.vendor ? `${u.vendor.name}<br><span class="tiny">${esc(u.vendor.code)}</span>` : esc(u.org_name || '');
  const current = location.hash.slice(2).split('?')[0];
  const nav = (NAV[u.role] || []).map(([grp, items]) => `<li class="grp">${esc(grp)}</li>` + items.map(([path, ico, label, cnt]) =>
    `<li><a href="#/${path}" class="${current === path || (path !== 'incidents' && current.startsWith(path + '/')) || (path === 'incidents' && current.startsWith('incidents/') && current !== 'incidents/new') ? 'active' : ''}">
      <span class="ico">${ico}</span>${esc(label)}${cnt && counters[cnt] ? `<span class="count">${counters[cnt]}</span>` : ''}</a></li>`).join('')).join('')
    + `<li class="grp">Platform</li><li><a href="#/architecture" class="${current === 'architecture' ? 'active' : ''}"><span class="ico">◈</span>Architecture</a></li>`;
  const chainBadge = chainStatus ? (chainStatus.mode === 'blockchain'
    ? `<span class="mode-badge on" title="${esc(chainStatus.reason)}">⛓ ${esc(chainStatus.network)}</span>`
    : `<span class="mode-badge" title="${esc(chainStatus.reason)}">⛓ Local hash-chain audit (no blockchain)</span>`) : '';
  const aiBadge = aiStatus ? (aiStatus.clip_loaded ? '<span class="mode-badge ai-clip">AI: CLIP loaded</span>'
    : `<span class="mode-badge ai-fb" title="${esc(aiStatus.clip_error || aiStatus.clip_status || '')}">AI: ${esc(aiStatus.active_engine)}</span>`) : '';
  return `<div class="shell">
    <aside class="sidebar" id="sidebar">
      <a class="brand" href="${app.home()}"><span class="brand-mark">S</span><span>SAMRIDDHI<small>THE COMMUNITY GRID</small></span></a>
      <div class="side-ctx"><span class="role-chip">${ROLE_LABEL[u.role]}</span><b style="margin-top:.35rem">${ctx}</b></div>
      <ul class="nav">${nav}</ul>
      <div class="side-foot">Data stored locally in SQLite.<br>Prototype for RWA incident governance.</div>
    </aside>
    <div class="main">
      <header class="topbar">
        <button class="icon-btn menu-btn" id="menuBtn" aria-label="menu">☰</button>
        <div class="title">${esc(r.title || '')}</div><div class="spacer"></div>${aiBadge}${chainBadge}
        <button class="icon-btn" id="bell" aria-label="notifications">🔔${u.unread_notifications ? `<span class="dot">${u.unread_notifications}</span>` : ''}</button>
        <button class="user-btn" id="userBtn"><span class="avatar">${esc(u.name.split(' ').map((x) => x[0]).slice(0, 2).join(''))}</span>
          <span class="small" style="text-align:left;line-height:1.1"><b>${esc(u.name.length > 22 ? u.name.slice(0, 22) + '…' : u.name)}</b><br><span class="muted">${ROLE_LABEL[u.role]}</span></span></button>
      </header>
      <div id="dd"></div>
      <main class="content" id="page">${loading()}</main>
    </div></div>`;
}

function bindShell() {
  $('#menuBtn').onclick = () => $('#sidebar').classList.toggle('open');
  const dd = $('#dd');
  $('#userBtn').onclick = () => {
    dd.innerHTML = dd.innerHTML ? '' : `<div class="dropdown" style="width:240px">
      <div class="item" data-go="#/profile">👤 My profile</div><div class="item" data-go="#/architecture">◈ Architecture</div>
      <div class="item" data-go="logout">⎋ Log out</div></div>`;
  };
  $('#bell').onclick = async () => {
    if (dd.innerHTML) { dd.innerHTML = ''; return; }
    dd.innerHTML = `<div class="dropdown">${loading()}</div>`;
    try {
      const r = await api('/notifications');
      dd.innerHTML = `<div class="dropdown"><div class="item" style="display:flex;justify-content:space-between;cursor:default"><b>Notifications</b>
        <a href="#/notifications">View all</a></div>${r.data.slice(0, 12).map((n) => `<div class="item ${n.is_read ? '' : 'unread'}" data-go="${n.incident_id ? '#/incidents/' + n.incident_id : '#/notifications'}" data-nid="${n.id}">
        ${n.level === 'danger' ? '🔴' : n.level === 'warning' ? '🟠' : '🔵'} ${esc(n.message)}<div class="tiny muted">${ago(n.created_at)}</div></div>`).join('') || '<div class="item">No notifications</div>'}</div>`;
    } catch (e) { dd.innerHTML = `<div class="dropdown">${errorBox(e)}</div>`; }
  };
  dd.onclick = async (e) => {
    const it = e.target.closest('[data-go]'); if (!it) return;
    if (it.dataset.go === 'logout') { auth.clear(); auth.user = null; dd.innerHTML = ''; toast('Logged out'); location.hash = '#/login'; return; }
    if (it.dataset.nid) api('/notifications/read', { method: 'POST', body: { ids: [it.dataset.nid] } }).catch(() => {});
    dd.innerHTML = ''; location.hash = it.dataset.go;
  };
}

let renderSeq = 0;
async function render() {
  const seq = ++renderSeq;
  destroyCharts();
  const path = (location.hash.slice(1) || '/').split('?')[0];
  const query = Object.fromEntries(new URLSearchParams(location.hash.split('?')[1] || ''));
  const r = routes.find((x) => x.re.test(path));
  const root = $('#app');
  if (!r) { location.hash = auth.token ? app.home() : '#/'; return; }
  const params = { ...(path.match(r.re).groups || {}), query };
  if (!META.categories.length) { try { setMeta((await api('/meta')).data); } catch (e) { root.innerHTML = errorBox(e); return; } }
  if (!r.public) {
    if (!auth.user) await refreshUser();
    if (!auth.user) {
      if (r.publicOk) { /* architecture is viewable without login */ } else { location.hash = '#/login'; return; }
    }
  }
  if (r.roles && auth.user && !r.roles.includes(auth.user.role)) { toast('That page is not available for your role', 'err'); location.hash = app.home(); return; }
  const mod = await r.loader();
  if (seq !== renderSeq) return;
  const fn = mod[r.fn || 'default'];
  if (r.bare || !auth.user) {
    root.innerHTML = r.bare ? '' : `<div style="padding:1rem 1.4rem;background:#fff;border-bottom:1px solid var(--line)"><a href="#/">← Samriddhi home</a> · <a href="#/login">Log in</a></div><main class="content" id="page"></main>`;
    await fn(r.bare ? root : $('#page'), params);
    return;
  }
  await Promise.all([
    chainStatus ? null : api('/chain/status').then((x) => { chainStatus = x.data; }).catch(() => {}),
    aiStatus ? null : api('/ai/status').then((x) => { aiStatus = x.data; }).catch(() => {}),
    loadCounters()]);
  if (seq !== renderSeq) return;
  root.innerHTML = shell(r);
  bindShell();
  window.scrollTo(0, 0);
  try { await fn($('#page'), params); }
  catch (e) { console.error(e); $('#page').innerHTML = errorBox(e); }
}

export function rerenderShellBadges() { aiStatus = null; chainStatus = null; }
document.addEventListener('click', (e) => { const dd = $('#dd'); if (dd && !e.target.closest('#dd,#bell,#userBtn')) dd.innerHTML = ''; });
window.addEventListener('hashchange', render);
render();
