import { api, auth, download } from '../api.js';
import { META, PALETTE, catLabel, chart, empty, errorBox, esc, hrs, loading, options, pct, sevBadge, slaChip, statusBadge, ago } from '../ui.js';

export function filterBar(state, { communities = [], vendors = [], showStatus = true } = {}) {
  return `<form class="filters" id="filters">
    <div class="field"><label>From</label><input type="date" name="date_from" value="${esc(state.date_from || '')}"></div>
    <div class="field"><label>To</label><input type="date" name="date_to" value="${esc(state.date_to || '')}"></div>
    ${communities.length > 1 ? `<div class="field"><label>Community</label><select name="community_id">${options(communities.map((c) => [c.id, c.name]), state.community_id, { blank: 'All communities' })}</select></div>` : ''}
    <div class="field"><label>Category</label><select name="category">${options(META.categories, state.category, { blank: 'All categories' })}</select></div>
    <div class="field"><label>Severity</label><select name="severity">${options(META.severities.map((s) => [s, s[0].toUpperCase() + s.slice(1)]), state.severity, { blank: 'Any' })}</select></div>
    ${showStatus ? `<div class="field"><label>Status</label><select name="status">${options(META.statuses, state.status, { blank: 'Any status' })}</select></div>` : ''}
    ${vendors.length ? `<div class="field"><label>Vendor</label><select name="vendor_id">${options(vendors.map((v) => [v.vendor_id, v.name]), state.vendor_id, { blank: 'All vendors' })}</select></div>` : ''}
    <div class="btn-row"><button class="btn btn-primary">Apply</button><button type="button" class="btn" id="resetF">Reset</button></div>
  </form>`;
}

export default async function dashboard(el, { query }) {
  const u = auth.user;
  const state = { ...query };
  el.innerHTML = loading('Computing analytics from incident records…');
  let comms = [], vendors = [];
  try {
    comms = (await api('/communities')).data;
    if (u.role !== 'resident') vendors = (await api('/vendors')).data;
  } catch { /* role may not allow */ }

  const draw = async () => {
    el.querySelector('#dash')?.replaceChildren();
    let d;
    try { d = (await api('/analytics/dashboard', { query: state })).data; } catch (e) { el.querySelector('#dash').innerHTML = errorBox(e); return; }
    const k = d.kpis;
    const title = u.role === 'resident' ? `${esc(u.community?.name)} – community overview` : u.role === 'pmc' ? 'Portfolio analytics' : u.role === 'rwa_admin' ? `${esc(u.community?.name)} – operations dashboard` : 'Analytics';
    const link = (q) => `#/incidents?${new URLSearchParams(q)}`;
    const kpi = (lbl, val, sub, cls = '', href = '') => `<div class="kpi ${cls} ${href && u.role !== 'resident' ? 'click' : ''}" ${href && u.role !== 'resident' ? `data-href="${href}"` : ''}><div class="lbl">${lbl}</div><div class="val">${val}</div><div class="sub">${sub || '&nbsp;'}</div></div>`;
    let mine = '';
    if (u.role === 'resident') {
      const my = await api('/incidents', { query: { page_size: 5, sort: 'updated' } });
      mine = `<div class="card" style="margin-bottom:1rem"><div class="card-h"><h3>My recent incidents</h3><div class="btn-row"><a class="btn btn-sm" href="#/incidents">All my incidents</a><a class="btn btn-sm btn-accent" href="#/incidents/new">＋ Report incident</a></div></div>
        <div class="table-wrap"><table class="tbl"><tbody>${my.data.map((i) => `<tr class="click" data-href="#/incidents/${i.id}"><td class="mono">${esc(i.ref)}</td><td><b>${esc(i.title)}</b><div class="tiny muted">${esc(i.category_label)} · ${ago(i.created_at)}</div></td><td>${statusBadge(i.status)}</td><td>${slaChip(i.sla)}</td></tr>`).join('') || `<tr><td>${empty('You have not reported any incidents yet.')}</td></tr>`}</tbody></table></div></div>`;
    }
    el.querySelector('#dash').innerHTML = `
      ${mine}
      <div class="page-head" style="margin-bottom:.6rem"><div><h2>${title}</h2><p class="small">Computed live from ${k.total} incident records · generated ${new Date(d.generated_at).toLocaleTimeString('en-IN')}</p></div>
        ${u.role !== 'resident' ? '<button class="btn btn-sm" id="exp">⇩ Export filtered incidents (CSV)</button>' : ''}</div>
      <div class="kpis">
        ${kpi('Total incidents', k.total, `${k.new_last_7_days} new in last 7 days`, 'info', link({}))}
        ${kpi('Pending verification', k.pending_verification, `${k.ai_flagged_open} AI-flagged`, k.pending_verification ? 'warn' : '', u.role === 'rwa_admin' ? '#/queue' : link({ status: 'UNDER_REVIEW' }))}
        ${kpi('Verified', k.verified, 'awaiting assignment', '', link({ status: 'VERIFIED' }))}
        ${kpi('Assigned', k.assigned, 'assigned / accepted', '', link({ status: 'ASSIGNED,ACCEPTED' }))}
        ${kpi('In progress', k.in_progress, `${k.reopened} reopened`, 'vio', link({ status: 'IN_PROGRESS' }))}
        ${kpi('Resolved / closed', k.resolved, `${k.awaiting_approval} awaiting approval`, 'good', link({ status: 'RESOLVED,CLOSED' }))}
        ${kpi('Overdue (SLA)', k.overdue, `${k.escalated} escalated`, k.overdue ? 'bad' : 'good', link({ sla: 'overdue' }))}
        ${kpi('Critical open', k.critical_open, 'severity = critical', k.critical_open ? 'bad' : '', link({ severity: 'critical' }))}
        ${kpi('SLA compliance', pct(k.sla_compliance_pct), `${k.sla_met}/${k.sla_evaluated} within deadline`, k.sla_compliance_pct >= 80 ? 'good' : 'warn')}
        ${kpi('Avg resolution', hrs(k.avg_resolution_hours), 'report → resolved')}
        ${kpi('Rejected', k.rejected, 'not valid / out of scope')}
      </div>
      <div class="cols cols-2">
        <div class="card"><div class="card-h"><h3>Incidents by category</h3></div><div class="card-b"><div class="chart-box"><canvas id="cCat"></canvas></div></div></div>
        <div class="card"><div class="card-h"><h3>Monthly trend</h3><span class="tiny muted">reported vs resolved</span></div><div class="card-b"><div class="chart-box"><canvas id="cTrend"></canvas></div></div></div>
        <div class="card"><div class="card-h"><h3>By severity</h3></div><div class="card-b"><div class="chart-box"><canvas id="cSev"></canvas></div></div></div>
        <div class="card"><div class="card-h"><h3>By status</h3></div><div class="card-b"><div class="chart-box"><canvas id="cStatus"></canvas></div></div></div>
        <div class="card"><div class="card-h"><h3>SLA compliance trend</h3><span class="tiny muted">% of incidents resolved within deadline, by month resolved</span></div><div class="card-b"><div class="chart-box"><canvas id="cSla"></canvas></div></div></div>
        ${d.vendors.length ? `<div class="card"><div class="card-h"><h3>Vendor performance</h3><a class="small" href="#/vendors">Details →</a></div><div class="card-b"><div class="chart-box"><canvas id="cVendor"></canvas></div></div></div>` : ''}
        ${d.communities.length > 1 ? `<div class="card" style="grid-column:1/-1"><div class="card-h"><h3>Community comparison</h3></div><div class="card-b"><div class="chart-box"><canvas id="cComm"></canvas></div></div></div>` : ''}
      </div>
      <p class="tiny muted" style="margin-top:1rem"><b>Definitions.</b> SLA compliance: ${esc(d.definitions.sla_compliance)}. Average resolution: ${esc(d.definitions.avg_resolution)}. Vendor rating: ${esc(d.definitions.vendor_rating)}.</p>`;

    el.querySelectorAll('[data-href]').forEach((x) => x.onclick = () => { location.hash = x.dataset.href; });
    el.querySelector('#exp')?.addEventListener('click', () => download('/reports/incidents.csv', state));
    const top = d.by_category.slice(0, 12);
    chart(el.querySelector('#cCat'), { type: 'bar', data: { labels: top.map((x) => x.label), datasets: [{ label: 'Incidents', data: top.map((x) => x.count), backgroundColor: PALETTE[0] }] },
      options: { indexAxis: 'y', plugins: { legend: { display: false } }, onClick: (_e, a) => a.length && u.role !== 'resident' && (location.hash = link({ category: top[a[0].index].key })) } });
    chart(el.querySelector('#cTrend'), { type: 'line', data: { labels: d.monthly.map((m) => m.month), datasets: [
      { label: 'Reported', data: d.monthly.map((m) => m.reported), borderColor: PALETTE[2], backgroundColor: 'rgba(37,99,235,.12)', fill: true, tension: .3 },
      { label: 'Resolved', data: d.monthly.map((m) => m.resolved), borderColor: PALETTE[0], backgroundColor: 'rgba(15,118,110,.12)', fill: true, tension: .3 }] } });
    const sevCol = { critical: '#7f1d1d', high: '#dc2626', medium: '#f59e0b', low: '#15803d' };
    chart(el.querySelector('#cSev'), { type: 'doughnut', data: { labels: d.by_severity.map((x) => x.label), datasets: [{ data: d.by_severity.map((x) => x.count), backgroundColor: d.by_severity.map((x) => sevCol[x.key]) }] }, options: { cutout: '58%' } });
    chart(el.querySelector('#cStatus'), { type: 'bar', data: { labels: d.by_status.map((x) => x.label), datasets: [{ label: 'Incidents', data: d.by_status.map((x) => x.count), backgroundColor: d.by_status.map((_x, i) => PALETTE[i % PALETTE.length]) }] }, options: { plugins: { legend: { display: false } } } });
    chart(el.querySelector('#cSla'), { type: 'line', data: { labels: d.monthly.map((m) => m.month), datasets: [{ label: 'SLA compliance %', data: d.monthly.map((m) => m.sla_compliance_pct), borderColor: PALETTE[1], backgroundColor: 'rgba(245,158,11,.15)', fill: true, spanGaps: true, tension: .3 }] },
      options: { scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + '%' } } } } });
    if (d.vendors.length) {
      const vs = d.vendors.filter((v) => v.assigned);
      chart(el.querySelector('#cVendor'), { type: 'bar', data: { labels: vs.map((v) => v.name.split(' ').slice(0, 2).join(' ')), datasets: [
        { label: 'SLA compliance %', data: vs.map((v) => v.sla_compliance_pct), backgroundColor: PALETTE[0], yAxisID: 'y' },
        { label: 'Rating (0–5)', data: vs.map((v) => v.rating), backgroundColor: PALETTE[1], yAxisID: 'y1' }] },
        options: { scales: { y: { min: 0, max: 100, position: 'left' }, y1: { min: 0, max: 5, position: 'right', grid: { drawOnChartArea: false } } } } });
    }
    if (d.communities.length > 1) {
      chart(el.querySelector('#cComm'), { type: 'bar', data: { labels: d.communities.map((c) => c.name), datasets: [
        { label: 'Total', data: d.communities.map((c) => c.total), backgroundColor: PALETTE[2] },
        { label: 'Open', data: d.communities.map((c) => c.open), backgroundColor: PALETTE[1] },
        { label: 'Overdue', data: d.communities.map((c) => c.overdue), backgroundColor: PALETTE[3] },
        { label: 'SLA compliance %', data: d.communities.map((c) => c.sla_compliance_pct), type: 'line', borderColor: PALETTE[0], yAxisID: 'y1' }] },
        options: { scales: { y: { beginAtZero: true, position: 'left' }, y1: { min: 0, max: 100, position: 'right', grid: { drawOnChartArea: false } } } } });
    }
  };

  el.innerHTML = `${filterBar(state, { communities: comms, vendors })}<div id="dash">${loading()}</div>`;
  const f = el.querySelector('#filters');
  f.onsubmit = (e) => { e.preventDefault(); Object.keys(state).forEach((k) => delete state[k]); for (const [k, v] of new FormData(f)) if (v) state[k] = v; draw(); };
  el.querySelector('#resetF').onclick = () => { f.reset(); f.querySelectorAll('input,select').forEach((x) => { x.value = ''; }); Object.keys(state).forEach((k) => delete state[k]); draw(); };
  await draw();
}
