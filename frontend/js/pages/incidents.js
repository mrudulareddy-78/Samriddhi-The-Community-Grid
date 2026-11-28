import { api, auth, download } from '../api.js';
import { META, ago, catLabel, empty, errorBox, esc, loading, options, sevBadge, slaChip, statusBadge } from '../ui.js';

export function incidentCard(i) {
  return `<div class="inc-card" data-href="#/incidents/${i.id}">
    <div class="thumb" style="${i.thumb_url ? `background-image:url('${esc(i.thumb_url)}')` : ''}">
      <div class="ovl">${statusBadge(i.status)} ${sevBadge(i.severity)} ${i.ai_flagged ? '<span class="badge b-amber" title="AI flagged for attention">⚑ AI flag</span>' : ''}
      ${i.escalation_level ? `<span class="badge b-red">Escalation L${i.escalation_level}</span>` : ''}</div>
      ${i.thumb_url ? '' : '<div style="display:grid;place-items:center;height:100%;color:var(--muted)" class="small">No photo</div>'}</div>
    <div class="body"><div class="ref">${esc(i.ref)} · ${esc(i.community_code)}</div><div class="ttl">${esc(i.title)}</div>
      <div class="meta"><span>📍 ${esc(i.location)}</span><span>🏷 ${esc(i.category_label)}</span></div>
      <div class="meta"><span>🕑 ${ago(i.created_at)}</span>${i.vendor_name ? `<span>⚒ ${esc(i.vendor_name)}</span>` : ''}${i.reporter_name ? `<span>👤 ${esc(i.reporter_name)}</span>` : ''}</div></div>
    <div class="foot">${slaChip(i.sla)}<span class="tiny muted">${i.evidence_count} evidence file${i.evidence_count === 1 ? '' : 's'}</span></div></div>`;
}

export function incidentRow(i) {
  return `<tr class="click" data-href="#/incidents/${i.id}"><td class="mono nowrap">${esc(i.ref)}</td><td><b>${esc(i.title)}</b>
    <div class="tiny muted">${esc(i.location)} · ${esc(i.community_code)}</div></td><td>${esc(i.category_label)}${i.ai_flagged ? ' <span class="badge b-amber">⚑</span>' : ''}</td>
    <td>${sevBadge(i.severity)}</td><td>${statusBadge(i.status)}${i.escalation_level ? ` <span class="badge b-red">L${i.escalation_level}</span>` : ''}</td>
    <td>${slaChip(i.sla)}</td><td class="small">${esc(i.vendor_name || '—')}</td><td class="small nowrap">${ago(i.created_at)}</td></tr>`;
}

export const incidentTable = (items) => `<div class="card"><div class="table-wrap"><table class="tbl"><thead><tr><th>Ref</th><th>Incident</th><th>Category</th>
  <th>Severity</th><th>Status</th><th>SLA</th><th>Vendor</th><th>Reported</th></tr></thead><tbody>${items.map(incidentRow).join('')}</tbody></table></div></div>`;

export function queue(el, params) { return list(el, params, true); }
export default function incidents(el, params) { return list(el, params, false); }

async function list(el, { query }, isQueue) {
  const u = auth.user;
  const st = { page: 1, sort: isQueue ? 'oldest' : 'newest', view: localStorage.getItem('samriddhi.view') || 'cards', ...query };
  if (isQueue) st.queue = 'verification';
  let comms = [], vendors = [];
  try { comms = (await api('/communities')).data; } catch { /* */ }
  if (['rwa_admin', 'pmc', 'auditor'].includes(u.role)) { try { vendors = (await api('/vendors')).data; } catch { /* */ } }
  const heading = isQueue ? 'Verification queue' : u.role === 'resident' ? 'My incidents' : u.role === 'vendor' ? 'Incidents assigned to my company' : u.role === 'insurer' ? 'Verified incidents eligible for insurance review' : 'Incidents';
  const sub = isQueue ? 'Incidents awaiting RWA stamping. Review the AI suggestion and evidence, then verify, request info or reject.'
    : u.role === 'resident' ? 'Track every complaint you have raised.' : 'Search, filter and open any incident you are authorised to see.';
  el.innerHTML = `<div class="page-head"><div><h1>${heading}</h1><p>${sub}</p></div><div class="btn-row">
    ${u.role === 'resident' ? '<a class="btn btn-accent" href="#/incidents/new">＋ Report incident</a>' : ''}
    ${u.role !== 'resident' ? '<button class="btn" id="csv">⇩ CSV</button>' : ''}
    <span class="view-toggle btn-row"><button class="btn btn-sm ${st.view === 'cards' ? 'on' : ''}" data-v="cards">▦ Cards</button><button class="btn btn-sm ${st.view === 'table' ? 'on' : ''}" data-v="table">☰ Table</button></span></div></div>
  <form class="filters" id="f">
    <div class="field grow"><label>Search</label><input type="text" name="q" placeholder="Ref, title, description, location…" value="${esc(st.q || '')}"></div>
    ${isQueue ? '' : `<div class="field"><label>Status</label><select name="status">${options(META.statuses, st.status, { blank: 'Any status' })}</select></div>`}
    <div class="field"><label>Category</label><select name="category">${options(META.categories, st.category, { blank: 'All' })}</select></div>
    <div class="field"><label>Severity</label><select name="severity">${options(META.severities.map((s) => [s, s]), st.severity, { blank: 'Any' })}</select></div>
    ${comms.length > 1 ? `<div class="field"><label>Community</label><select name="community_id">${options(comms.map((c) => [c.id, c.code + ' – ' + c.name]), st.community_id, { blank: 'All' })}</select></div>` : ''}
    ${vendors.length ? `<div class="field"><label>Vendor</label><select name="vendor_id">${options(vendors.map((v) => [v.vendor_id, v.name]), st.vendor_id, { blank: 'All' })}</select></div>` : ''}
    <div class="field"><label>Quick filter</label><select name="quick">${options([['', '—'], ['flagged', 'AI flagged'], ['overdue', 'SLA overdue'], ['escalated', 'Escalated (any level)']], st.flagged ? 'flagged' : st.sla === 'overdue' ? 'overdue' : st.escalated ? 'escalated' : '')}</select></div>
    <div class="field"><label>Sort</label><select name="sort">${options([['newest', 'Newest first'], ['oldest', 'Oldest first'], ['updated', 'Recently updated'], ['severity', 'Severity'], ['deadline', 'SLA deadline']], st.sort)}</select></div>
    <div class="btn-row"><button class="btn btn-primary">Apply</button></div></form>
  <div id="res">${loading()}</div>`;

  const f = el.querySelector('#f');
  const draw = async () => {
    const res = el.querySelector('#res');
    res.innerHTML = loading();
    const q = { ...st }; delete q.view;
    let r;
    try { r = await api('/incidents', { query: { ...q, page_size: 24 } }); } catch (e) { res.innerHTML = errorBox(e); return; }
    const pages = Math.max(1, Math.ceil(r.total / r.page_size));
    res.innerHTML = `<p class="small muted">${r.total} incident${r.total === 1 ? '' : 's'} found</p>
      ${r.data.length ? (st.view === 'cards' ? `<div class="inc-grid">${r.data.map(incidentCard).join('')}</div>` : incidentTable(r.data))
        : `<div class="card">${empty(isQueue ? 'The verification queue is empty – nothing waiting for review.' : 'No incidents match your filters.', isQueue ? '✔' : '∅')}</div>`}
      ${pages > 1 ? `<div class="btn-row" style="justify-content:center;margin-top:1rem"><button class="btn btn-sm" data-p="${r.page - 1}" ${r.page <= 1 ? 'disabled' : ''}>← Prev</button>
        <span class="small">Page ${r.page} of ${pages}</span><button class="btn btn-sm" data-p="${r.page + 1}" ${r.page >= pages ? 'disabled' : ''}>Next →</button></div>` : ''}`;
    res.querySelectorAll('[data-href]').forEach((x) => x.onclick = () => { location.hash = x.dataset.href; });
    res.querySelectorAll('[data-p]').forEach((b) => b.onclick = () => { st.page = +b.dataset.p; draw(); window.scrollTo(0, 0); });
  };
  f.onsubmit = (e) => {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(f));
    ['q', 'status', 'category', 'severity', 'community_id', 'vendor_id', 'sort'].forEach((k) => { if (fd[k] !== undefined) st[k] = fd[k]; });
    delete st.flagged; delete st.sla; delete st.escalated;
    if (fd.quick === 'flagged') st.flagged = '1'; if (fd.quick === 'overdue') st.sla = 'overdue'; if (fd.quick === 'escalated') st.escalated = '1';
    st.page = 1; draw();
  };
  el.querySelectorAll('[data-v]').forEach((b) => b.onclick = () => {
    st.view = b.dataset.v; localStorage.setItem('samriddhi.view', st.view);
    el.querySelectorAll('[data-v]').forEach((x) => x.classList.toggle('on', x === b)); draw();
  });
  el.querySelector('#csv')?.addEventListener('click', () => download('/reports/incidents.csv', { category: st.category, severity: st.severity, status: st.status?.includes(',') ? '' : st.status, community_id: st.community_id, vendor_id: st.vendor_id }));
  await draw();
}
