import { api, auth, download } from '../api.js';
import { empty, esc, fmtDate, loading, modal, options, toast } from '../ui.js';

const TYPES = [['fire_safety', 'Fire Safety'], ['electrical_safety', 'Electrical Safety'], ['lift_maintenance', 'Lift Maintenance'], ['infrastructure', 'Infrastructure Maintenance'], ['other', 'Other']];
const ST = { open: 'b-amber', documented: 'b-blue', reviewed: 'b-green' };

export default async function compliance(el, { query }) {
  const u = auth.user;
  const f = { record_type: query.record_type || '', status: query.status || '' };
  const draw = async () => {
    el.innerHTML = loading();
    const r = await api('/compliance', { query: f });
    el.innerHTML = `<div class="page-head"><div><h1>Compliance records</h1><p>Organised evidence for fire, electrical, lift and infrastructure safety, linked to incidents, resolution evidence, SLA history and audit entries.</p></div>
      <div class="btn-row no-print"><button class="btn" id="print">🖨 Print / PDF</button><button class="btn" id="csv">⇩ CSV</button>${u.role === 'rwa_admin' ? '<button class="btn btn-accent" id="add">＋ New record</button>' : ''}</div></div>
    <div class="alert alert-warn small">⚖ ${esc(r.disclaimer)}</div>
    <div class="kpis">${r.summary.map((s) => `<div class="kpi"><div class="lbl">${esc(s.label)}</div><div class="val">${s.records}<span class="small muted"> records</span></div>
      <div class="sub">${s.reviewed} reviewed · ${s.incidents} incidents (${s.resolved} resolved, ${s.within_sla} within SLA)</div></div>`).join('')}</div>
    <div class="filters no-print"><div class="field"><label>Type</label><select id="ft">${options(TYPES, f.record_type, { blank: 'All types' })}</select></div>
      <div class="field"><label>Status</label><select id="fs">${options([['open', 'Open'], ['documented', 'Documented'], ['reviewed', 'Reviewed']], f.status, { blank: 'Any' })}</select></div></div>
    <div class="card"><div class="table-wrap"><table class="tbl"><thead><tr><th>Record</th><th>Type</th><th>Community</th><th>Linked incident</th><th>Status</th><th>Due</th><th>Review</th><th class="no-print"></th></tr></thead><tbody>
    ${r.data.map((x) => `<tr><td><b>${esc(x.title)}</b><div class="tiny muted">${esc(x.description || '')}</div><div class="tiny muted">#${x.id} · created ${fmtDate(x.created_at, false)} by ${esc(x.created_by_name || '')}</div></td>
      <td class="small">${esc(x.record_type_label)}</td><td class="small">${esc(x.community_code)}</td>
      <td>${x.incident_ref ? `<a class="mono" href="#/incidents/${x.incident_id}">${esc(x.incident_ref)}</a><div class="tiny muted">${esc(x.incident_status)} · ${x.evidence_count} evidence${x.resolved_at && x.sla_deadline ? (x.resolved_at <= x.sla_deadline ? ' · within SLA' : ' · SLA missed') : ''}</div>` : '—'}</td>
      <td><span class="badge ${ST[x.status]}">${esc(x.status)}</span></td><td class="small">${esc(x.due_date || '—')}</td>
      <td class="small">${x.reviewed_at ? `${esc(x.reviewed_by_name)} · ${fmtDate(x.reviewed_at, false)}<div class="tiny muted">${esc(x.review_note || '')}</div>` : '—'}</td>
      <td class="no-print">${u.role === 'rwa_admin' && x.status === 'open' ? `<button class="btn btn-sm" data-doc="${x.id}">Mark documented</button>` : ''}
        ${['auditor', 'pmc'].includes(u.role) && x.status === 'documented' ? `<button class="btn btn-sm btn-primary" data-rev="${x.id}">Mark reviewed</button>` : ''}</td></tr>`).join('') || `<tr><td colspan="8">${empty('No compliance records')}</td></tr>`}</tbody></table></div></div>`;
    el.querySelector('#ft').onchange = (e) => { f.record_type = e.target.value; draw(); };
    el.querySelector('#fs').onchange = (e) => { f.status = e.target.value; draw(); };
    el.querySelector('#print').onclick = () => window.print();
    el.querySelector('#csv').onclick = () => download('/reports/compliance.csv');
    const setStatus = (id, status, title) => modal({ title, body: '<div class="field"><label>Note</label><textarea name="note"></textarea></div>',
      actions: [{ label: 'Cancel', value: null }, { label: title, cls: 'btn-primary', onClick: async (m) => {
        await api(`/compliance/${id}/status`, { method: 'POST', body: { status, note: m.querySelector('[name=note]').value } }); toast('Compliance record updated', 'ok'); draw();
      } }] });
    el.querySelectorAll('[data-doc]').forEach((b) => b.onclick = () => setStatus(b.dataset.doc, 'documented', 'Mark documented'));
    el.querySelectorAll('[data-rev]').forEach((b) => b.onclick = () => setStatus(b.dataset.rev, 'reviewed', 'Mark reviewed'));
    el.querySelector('#add')?.addEventListener('click', async () => {
      const inc = (await api('/incidents', { query: { page_size: 100, sort: 'updated' } })).data;
      modal({ title: 'New compliance record', wide: true, body: `<div class="grid-2"><div class="field"><label>Type *</label><select name="record_type">${options(TYPES, 'fire_safety')}</select></div>
        <div class="field"><label>Status</label><select name="status">${options([['open', 'Open (action pending)'], ['documented', 'Documented']], 'open')}</select></div></div>
        <div class="field"><label>Title *</label><input type="text" name="title"></div><div class="field"><label>Description</label><textarea name="description"></textarea></div>
        <div class="grid-2"><div class="field"><label>Due / next review date</label><input type="date" name="due_date"></div>
        <div class="field"><label>Linked incident (optional)</label><select name="incident_id">${options(inc.map((i) => [i.id, `${i.ref} – ${i.title.slice(0, 40)}`]), '', { blank: 'None' })}</select></div></div>`,
        actions: [{ label: 'Cancel', value: null }, { label: 'Create record', cls: 'btn-primary', onClick: async (m) => {
          const body = Object.fromEntries([...m.querySelectorAll('[name]')].map((i) => [i.name, i.value]));
          await api('/compliance', { method: 'POST', body }); toast('Compliance record created', 'ok'); draw();
        } }] });
    });
  };
  await draw();
}
