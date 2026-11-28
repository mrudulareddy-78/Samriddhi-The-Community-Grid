import { api, auth } from '../api.js';
import { empty, esc, fmtDate, loading, modal, statusBadge, toast } from '../ui.js';

const CS = { submitted: 'b-blue', under_review: 'b-amber', approved: 'b-green', rejected: 'b-red' };

export default async function insurance(el) {
  const u = auth.user;
  let tab = 'claims';
  const draw = async () => {
    el.innerHTML = loading();
    const [claims, elig] = await Promise.all([api('/insurance/claims'), api('/insurance/eligible')]);
    el.innerHTML = `<div class="page-head"><div><h1>${u.role === 'insurer' ? 'Insurance claims desk' : 'Insurance claim references'}</h1>
      <p>Claims link a verified, resolved incident to its evidence hashes, resolution history and audit trail. Insurers have read-only access to eligible records.</p></div></div>
    <div class="tabs"><button data-t="claims" class="${tab === 'claims' ? 'on' : ''}">Claims (${claims.data.length})</button><button data-t="elig" class="${tab === 'elig' ? 'on' : ''}">Eligible incident records (${elig.data.length})</button></div>
    <div id="tb"></div>`;
    const tb = el.querySelector('#tb');
    if (tab === 'claims') {
      tb.innerHTML = `<div class="card"><div class="table-wrap"><table class="tbl"><thead><tr><th>Claim</th><th>Incident</th><th>Community</th><th>Insurer / policy</th><th class="right">Amount (₹)</th><th>Status</th><th>Updated</th><th></th></tr></thead><tbody>
      ${claims.data.map((c) => `<tr><td class="mono"><b>${esc(c.claim_ref)}</b><div class="tiny muted">${fmtDate(c.created_at, false)} by ${esc(c.created_by_name)}</div></td>
        <td><a class="mono" href="#/incidents/${c.incident_id}">${esc(c.incident_ref)}</a><div class="small">${esc(c.incident_title)}</div></td><td class="small">${esc(c.community_name)}</td>
        <td class="small">${esc(c.insurer_name)}<div class="tiny muted">${esc(c.policy_number || '')}</div></td><td class="right">${c.amount_claimed != null ? Number(c.amount_claimed).toLocaleString('en-IN') : '—'}</td>
        <td><span class="badge ${CS[c.status]}">${esc(c.status.replace('_', ' '))}</span>${c.notes ? `<div class="tiny muted">${esc(c.notes)}</div>` : ''}</td><td class="small">${fmtDate(c.updated_at)}</td>
        <td>${u.role === 'insurer' && !['approved', 'rejected'].includes(c.status) ? `<button class="btn btn-sm btn-primary" data-upd="${c.id}">Update</button>` : ''}</td></tr>`).join('') || `<tr><td colspan="8">${empty('No claims yet')}</td></tr>`}</tbody></table></div></div>`;
    } else {
      tb.innerHTML = `<div class="card"><div class="table-wrap"><table class="tbl"><thead><tr><th>Incident</th><th>Category</th><th>Community</th><th>Status</th><th>Resolved</th><th>Evidence</th><th>Claim</th><th></th></tr></thead><tbody>
      ${elig.data.map((i) => `<tr><td><a class="mono" href="#/incidents/${i.id}">${esc(i.ref)}</a><div class="small">${esc(i.title)}</div></td><td class="small">${esc(i.category_label)} · ${esc(i.severity)}</td><td class="small">${esc(i.community_code)}</td>
        <td>${statusBadge(i.status)}</td><td class="small">${fmtDate(i.resolved_at, false)}${i.resolved_at && i.sla_deadline ? (i.resolved_at <= i.sla_deadline ? ' ✔ SLA' : ' ✖ SLA') : ''}</td>
        <td class="small">${i.evidence_count} files (${i.resolution_evidence} after)</td><td class="mono small">${esc(i.claim_ref || '—')}</td>
        <td>${u.role === 'rwa_admin' && !i.claim_ref ? `<button class="btn btn-sm" data-claim="${i.id}" data-ref="${esc(i.ref)}">Create claim ref</button>` : ''}</td></tr>`).join('') || `<tr><td colspan="8">${empty('No eligible records')}</td></tr>`}</tbody></table></div></div>`;
    }
    el.querySelectorAll('[data-t]').forEach((b) => b.onclick = () => { tab = b.dataset.t; draw(); });
    tb.querySelectorAll('[data-upd]').forEach((b) => b.onclick = () => modal({ title: 'Update claim status', body: `<div class="field"><label>Status</label><select name="status">
      <option value="under_review">Under review</option><option value="approved">Approved</option><option value="rejected">Rejected</option></select></div><div class="field"><label>Notes</label><textarea name="notes"></textarea></div>`,
      actions: [{ label: 'Cancel', value: null }, { label: 'Update', cls: 'btn-primary', onClick: async (m) => {
        await api(`/insurance/claims/${b.dataset.upd}/status`, { method: 'POST', body: { status: m.querySelector('[name=status]').value, notes: m.querySelector('[name=notes]').value } });
        toast('Claim updated', 'ok'); draw(); } }] }));
    tb.querySelectorAll('[data-claim]').forEach((b) => b.onclick = () => modal({ title: `Create claim reference for ${b.dataset.ref}`, body: `
      <div class="field"><label>Insurer *</label><input type="text" name="insurer_name" value="Shield General Insurance"></div>
      <div class="grid-2"><div class="field"><label>Policy number</label><input type="text" name="policy_number"></div><div class="field"><label>Amount claimed (₹)</label><input type="number" min="0" name="amount_claimed"></div></div>
      <div class="field"><label>Notes</label><textarea name="notes"></textarea></div><p class="tiny muted">The claim stores the SHA-256 of the incident's evidence set and is recorded in the audit chain (InsuranceClaims contract when blockchain is enabled).</p>`,
      actions: [{ label: 'Cancel', value: null }, { label: 'Create', cls: 'btn-primary', onClick: async (m) => {
        const body = Object.fromEntries([...m.querySelectorAll('[name]')].map((i) => [i.name, i.value])); body.incident_id = b.dataset.claim;
        const r = await api('/insurance/claims', { method: 'POST', body }); toast(`Claim ${r.data.claim_ref} created`, 'ok'); tab = 'claims'; draw(); } }] }));
  };
  await draw();
}
