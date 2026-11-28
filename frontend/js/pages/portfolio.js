import { api } from '../api.js';
import { PALETTE, chart, empty, esc, fmtDate, hrs, loading, pct, slaChip, statusBadge } from '../ui.js';
import { incidentTable } from './incidents.js';

export default async function portfolio(el) {
  el.innerHTML = loading('Aggregating communities…');
  const [dash, rec, esc_] = await Promise.all([api('/analytics/dashboard'), api('/analytics/recurring'),
    api('/incidents', { query: { escalated: '1', status: 'ESCALATED,ASSIGNED,ACCEPTED,IN_PROGRESS,VERIFIED,REOPENED', sort: 'deadline', page_size: 20 } })]);
  const d = dash.data, r = rec.data;
  const cats = r.categories.filter((c) => Object.values(r.matrix).some((m) => m[c.key]));
  const max = Math.max(1, ...Object.values(r.matrix).flatMap((m) => Object.values(m)));
  const heat = (n) => n ? `background:rgba(15,118,110,${0.12 + 0.75 * n / max});color:${n / max > .55 ? '#fff' : 'inherit'}` : '';
  el.innerHTML = `<div class="page-head"><div><h1>Portfolio overview</h1><p>Consolidated, read-only oversight across ${d.communities.length} communities. Each RWA keeps operational control of its own incidents, vendors and SLA policy.</p></div></div>
  <div class="kpis">${[['Communities', d.communities.length, 'info'], ['Total incidents', d.kpis.total, ''], ['Open overdue', d.kpis.overdue, d.kpis.overdue ? 'bad' : 'good'],
    ['Escalated now', d.kpis.escalated, d.kpis.escalated ? 'bad' : ''], ['Critical open', d.kpis.critical_open, 'warn'], ['Portfolio SLA compliance', pct(d.kpis.sla_compliance_pct), 'good'], ['Avg resolution', hrs(d.kpis.avg_resolution_hours), '']]
    .map(([l, v, c]) => `<div class="kpi ${c}"><div class="lbl">${l}</div><div class="val">${v}</div></div>`).join('')}</div>
  <div class="card"><div class="card-h"><h3>Community SLA league table</h3></div><div class="table-wrap"><table class="tbl"><thead><tr><th>Community</th><th class="right">Incidents</th><th class="right">Open</th><th class="right">Overdue</th><th class="right">Escalated (ever)</th><th class="right">Critical</th><th class="right">Avg resolution</th><th>SLA compliance</th></tr></thead><tbody>
  ${[...d.communities].sort((a, b) => (b.sla_compliance_pct ?? -1) - (a.sla_compliance_pct ?? -1)).map((c) => `<tr class="click" data-href="#/communities/${c.community_id}"><td><b>${esc(c.name)}</b> <span class="mono tiny">${esc(c.code)}</span></td><td class="right">${c.total}</td><td class="right">${c.open}</td>
    <td class="right">${c.overdue ? `<span class="badge b-red">${c.overdue}</span>` : 0}</td><td class="right">${c.escalated}</td><td class="right">${c.critical}</td><td class="right">${hrs(c.avg_resolution_hours)}</td>
    <td><div style="display:flex;align-items:center;gap:.5rem"><div class="conf" style="flex:1;min-width:80px"><span style="width:${c.sla_compliance_pct || 0}%"></span></div><b>${pct(c.sla_compliance_pct)}</b></div></td></tr>`).join('')}</tbody></table></div></div>
  <div class="cols cols-2" style="margin-top:1rem">
    <div class="card"><div class="card-h"><h3>Community comparison</h3></div><div class="card-b"><div class="chart-box"><canvas id="c1"></canvas></div></div></div>
    <div class="card"><div class="card-h"><h3>Category × community (last 180 days)</h3></div><div class="table-wrap"><table class="tbl heat"><thead><tr><th>Category</th>${Object.keys(r.matrix).map((k) => `<th>${esc(k)}</th>`).join('')}</tr></thead><tbody>
      ${cats.map((c) => `<tr><td style="text-align:left;font-weight:600">${esc(c.label)}</td>${Object.keys(r.matrix).map((k) => `<td style="${heat(r.matrix[k][c.key] || 0)}">${r.matrix[k][c.key] || ''}</td>`).join('')}</tr>`).join('')}</tbody></table></div></div></div>
  <div class="card" style="margin-top:1rem"><div class="card-h"><h3>Recurring infrastructure problems</h3><span class="tiny muted">same category + same location reported ≥ 2 times since ${fmtDate(r.since, false)}</span></div><div class="table-wrap"><table class="tbl"><thead><tr><th>Community</th><th>Category</th><th>Location</th><th class="right">Occurrences</th><th>Last seen</th><th>Incidents</th></tr></thead><tbody>
    ${r.hotspots.map((h) => `<tr><td>${esc(h.community)}</td><td>${esc(h.category_label)}</td><td><b>${esc(h.location)}</b></td><td class="right"><span class="badge ${h.n >= 3 ? 'b-red' : 'b-amber'}">${h.n}×</span></td><td class="small">${fmtDate(h.last_seen, false)}</td><td class="mono tiny">${esc(h.refs)}</td></tr>`).join('') || `<tr><td colspan="6">${empty('No recurring hotspots detected')}</td></tr>`}</tbody></table></div></div>
  <h2 style="margin-top:1.2rem">Escalated incidents across communities</h2>${esc_.data.length ? incidentTable(esc_.data) : `<div class="card">${empty('No open escalated incidents', '✔')}</div>`}`;
  el.querySelectorAll('[data-href]').forEach((x) => x.onclick = () => { location.hash = x.dataset.href; });
  chart(el.querySelector('#c1'), { type: 'bar', data: { labels: d.communities.map((c) => c.code), datasets: [
    { label: 'Open', data: d.communities.map((c) => c.open), backgroundColor: PALETTE[1] }, { label: 'Overdue', data: d.communities.map((c) => c.overdue), backgroundColor: PALETTE[3] },
    { label: 'Escalated (ever)', data: d.communities.map((c) => c.escalated), backgroundColor: PALETTE[4] },
    { type: 'line', label: 'SLA compliance %', data: d.communities.map((c) => c.sla_compliance_pct), borderColor: PALETTE[0], yAxisID: 'y1' }] },
    options: { scales: { y: { beginAtZero: true, position: 'left', title: { display: true, text: 'incidents' } }, y1: { min: 0, max: 100, position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'SLA %' } } } } });
}
