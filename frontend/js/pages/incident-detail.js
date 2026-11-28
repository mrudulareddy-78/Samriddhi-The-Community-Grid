import { api, auth } from '../api.js';
import { aiPanel, progressSteps } from '../components.js';
import { META, ago, catLabel, chainBadge, dur, errorBox, esc, filePicker, fmtDate, lightbox, loading, modal, options,
  sevBadge, short, slaChip, statusBadge, toast } from '../ui.js';

const ACTION_STYLE = { stamp: 'btn-primary', approve: 'btn-primary', accept: 'btn-primary', resolve: 'btn-primary', assign: 'btn-accent',
  provide_info: 'btn-primary', reject: 'btn-danger', decline: 'btn-danger', escalate: 'btn-danger', reject_resolution: 'btn-danger', reopen: 'btn-danger' };
const KIND_LABEL = { report: 'Reported evidence (before)', info: 'Additional information', progress: 'Work-in-progress', resolution: 'Resolution evidence (after)' };

export default async function detail(el, { id }) {
  let inc, timer;
  const load = async () => {
    try { inc = (await api(`/incidents/${id}`)).data; } catch (e) { el.innerHTML = errorBox(e); return; }
    draw();
  };
  const draw = () => {
    const u = auth.user;
    const hist = inc.history.slice().reverse();
    const groups = ['report', 'info', 'progress', 'resolution'].map((k) => [k, inc.evidence.filter((e) => e.kind === k)]).filter(([, l]) => l.length);
    el.innerHTML = `<div class="small" style="margin-bottom:.6rem"><a href="#/${u.role === 'vendor' ? 'vendor' : 'incidents'}">← Back</a></div>
    <div class="inc-head">
      <div class="top"><span class="mono muted">${esc(inc.ref)}</span>${statusBadge(inc.status, inc.status_label)}${sevBadge(inc.severity)}
        <span class="countdown" id="slaLive">${slaChip(inc.sla)}</span>${inc.escalation_level ? `<span class="badge b-red">Escalation level ${inc.escalation_level}</span>` : ''}
        ${inc.ai_flagged ? '<span class="badge b-amber">⚑ AI flagged for review</span>' : ''}${inc.reopen_count ? `<span class="badge b-amber">Reopened ×${inc.reopen_count}</span>` : ''}</div>
      <h1>${esc(inc.title)}</h1>
      <div class="small muted">${esc(inc.category_label)} · 📍 ${esc(inc.location)} · ${esc(inc.community_name)} · reported ${ago(inc.created_at)}</div>
      ${progressSteps(inc)}
      ${inc.actions.length ? `<div class="actions-bar">${inc.actions.map((a) => `<button class="btn ${ACTION_STYLE[a.action] || ''}" data-act="${a.action}">${esc(a.label)}</button>`).join('')}</div>`
        : `<div class="actions-bar"><span class="small muted">${u.role === 'auditor' || u.role === 'insurer' ? 'Read-only access – no actions available for your role.' : 'No actions available for you at this stage.'}</span></div>`}
    </div>
    <div class="cols cols-main"><div>
      <div class="card"><div class="card-h"><h3>Description</h3></div><div class="card-b" style="white-space:pre-wrap">${esc(inc.description)}</div></div>
      <div class="card"><div class="card-b">${aiPanel(inc.ai_result)}</div></div>
      <div class="card"><div class="card-h"><h3>Evidence (${inc.evidence.length})</h3><span class="tiny muted">SHA-256 + content ID recorded for every file</span></div><div class="card-b">
        ${groups.length ? groups.map(([k, list]) => `<div class="ev-group"><h4>${KIND_LABEL[k] || k}</h4><div class="gallery">${list.map((e) => `
          <div class="ev"><div class="img" ${e.is_image ? `style="background-image:url('${esc(e.url)}')" data-img="${esc(e.url)}"` : ''} data-cap="${esc(e.original_name)}">${e.is_image ? '' : '📄 PDF'}</div>
          <div class="cap"><b>${esc(e.uploader_name)}</b> <span class="muted">(${esc(e.uploader_role)})</span><div class="muted">${fmtDate(e.created_at)}</div>
          <div class="mono break" title="Locally computed CIDv1 (raw, sha2-256)">${esc(short(e.local_cid, 12))}</div>
          <div>${e.ipfs_status === 'pinned' ? `<a class="badge b-violet" href="${esc(e.ipfs_url)}" target="_blank" rel="noopener">IPFS pinned</a>` : `<span class="badge b-gray" title="Stored on the local disk; CID computed locally, not pinned to IPFS">local · not pinned</span>`}
          <button class="btn btn-sm btn-ghost" data-verify="${e.id}">Verify</button>${e.is_image ? '' : ` <a class="btn btn-sm btn-ghost" href="${esc(e.url)}">Open</a>`}</div></div></div>`).join('')}</div></div>`).join('')
        : '<p class="muted small">No evidence files uploaded.</p>'}</div></div>
      <div class="card"><div class="card-h"><h3>Activity history & audit trail</h3><span class="tiny muted">${inc.history.length} entries · newest first</span></div><div class="card-b">
        <ul class="timeline">${hist.map((h) => `<li><span class="dot ${!h.actor_id ? 'sys' : /REJECT|ESCALAT|BREACH|DECLIN|RETURN/.test(h.action) ? 'bad' : /APPROV|CLOSE|STAMP|ACCEPT/.test(h.action) ? 'ok' : ''}"></span>
          <div class="when">${fmtDate(h.created_at)} · ${ago(h.created_at)}</div>
          <div class="what">${esc(h.action.replaceAll('_', ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase()))}
            ${h.from_status !== h.to_status ? ` <span class="small muted">${esc(h.from_label || '—')} → ${esc(h.to_label)}</span>` : ''}</div>
          <div class="small">by <b>${esc(h.actor_label)}</b></div>
          ${h.comment ? `<div class="cmt">${esc(h.comment)}</div>` : ''}
          ${h.evidence_ids.length ? `<div class="tiny muted">📎 ${h.evidence_ids.length} evidence file(s) attached</div>` : ''}
          <div class="hashline">audit #${h.audit_seq} · ${esc(short(h.audit_hash, 16))} ${chainBadge(h.chain)}
            ${h.chain?.tx_hash ? `<span class="mono">tx ${esc(short(h.chain.tx_hash, 12))}</span>` : ''}</div></li>`).join('')}</ul></div></div>
    </div><div>
      <div class="card"><div class="card-h"><h3>Details</h3></div><div class="card-b"><dl class="kv">
        <dt>Incident ID</dt><dd class="mono">${esc(inc.ref)}</dd>
        <dt>Category</dt><dd>${esc(inc.category_label)}${inc.reported_category !== inc.category ? `<div class="tiny muted">Reported as: ${esc(catLabel(inc.reported_category))}</div>` : ''}</dd>
        <dt>Severity</dt><dd>${sevBadge(inc.severity)}</dd><dt>Status</dt><dd>${statusBadge(inc.status, inc.status_label)}</dd>
        <dt>Community</dt><dd>${esc(inc.community_name)} (${esc(inc.community_code)})</dd><dt>Location</dt><dd>${esc(inc.location)}</dd>
        <dt>Reported by</dt><dd>${esc(inc.reporter_name || '—')}${inc.reporter_flat && u.role !== 'insurer' ? ` · ${esc(inc.reporter_flat)}` : ''}${inc.reporter_phone ? `<div class="tiny muted">${esc(inc.reporter_phone)}</div>` : ''}</dd>
        <dt>Reported at</dt><dd>${fmtDate(inc.created_at)}</dd>
        <dt>Verified</dt><dd>${inc.verified_at ? `${fmtDate(inc.verified_at)}<div class="tiny muted">by ${esc(inc.verified_by_name)}</div>` : '—'}</dd>
        <dt>Vendor</dt><dd>${inc.vendor_name ? `${esc(inc.vendor_name)} <span class="mono tiny">${esc(inc.vendor_code)}</span>${inc.vendor_phone ? `<div class="tiny muted">${esc(inc.vendor_phone)}</div>` : ''}` : '—'}</dd>
        <dt>SLA</dt><dd>${inc.sla_hours ? `${inc.sla_hours} h (${esc(inc.severity)})` : '—'}</dd>
        <dt>SLA deadline</dt><dd>${fmtDate(inc.sla_deadline)}${inc.sla_breached ? ' <span class="badge b-red">breached</span>' : ''}</dd>
        <dt>Resolved</dt><dd>${fmtDate(inc.resolved_at)}</dd><dt>Closed</dt><dd>${fmtDate(inc.closed_at)}</dd>
      </dl></div></div>
      <div class="card"><div class="card-h"><h3>Vendor assignments</h3></div><div class="card-b">${inc.assignments.length ? inc.assignments.map((a) => `
        <div style="padding:.4rem 0;border-bottom:1px solid var(--line)"><b>${esc(a.vendor_name)}</b> <span class="badge ${a.status === 'declined' ? 'b-red' : a.status === 'completed' ? 'b-green' : a.status === 'superseded' ? 'b-gray' : 'b-blue'}">${esc(a.status)}</span>
        <div class="tiny muted">assigned ${fmtDate(a.assigned_at)} by ${esc(a.assigned_by_name)}${a.responded_at ? ` · responded ${fmtDate(a.responded_at)}` : ''}${a.completed_at ? ` · completed ${fmtDate(a.completed_at)}` : ''}</div>
        ${a.reason ? `<div class="small">Reason: ${esc(a.reason)}</div>` : ''}</div>`).join('') : '<p class="small muted">Not assigned yet.</p>'}</div></div>
      ${inc.escalations.length || inc.breaches.length ? `<div class="card"><div class="card-h"><h3>SLA breaches & escalations</h3></div><div class="card-b small">
        ${inc.breaches.map((b) => `<div>⛔ SLA breached – deadline ${fmtDate(b.deadline)}, detected ${fmtDate(b.detected_at)} (status ${esc(b.status_at_breach)})</div>`).join('')}
        ${inc.escalations.map((x) => `<div style="margin-top:.35rem">⬆ <b>Level ${x.level}</b> (${esc(x.trigger === 'sla_engine' ? 'automatic' : 'manual')}) · ${fmtDate(x.created_at)}<div class="muted">${esc(x.reason)}</div></div>`).join('')}</div></div>` : ''}
      ${inc.claims.length ? `<div class="card"><div class="card-h"><h3>Insurance claims</h3></div><div class="card-b small">${inc.claims.map((c) => `<div><b class="mono">${esc(c.claim_ref)}</b> · ${esc(c.insurer_name)} · <span class="badge b-blue">${esc(c.status.replace('_', ' '))}</span></div>`).join('')}</div></div>` : ''}
    </div></div>`;

    el.querySelectorAll('[data-img]').forEach((x) => x.onclick = () => lightbox(x.dataset.img, x.dataset.cap));
    el.querySelectorAll('[data-verify]').forEach((b) => b.onclick = () => verifyEvidence(+b.dataset.verify));
    el.querySelectorAll('[data-act]').forEach((b) => b.onclick = () => runAction(b.dataset.act));
    clearInterval(timer);
    if (inc.sla_deadline && inc.sla.state && ['on_track', 'at_risk', 'overdue'].includes(inc.sla.state)) {
      timer = setInterval(() => {
        const live = el.querySelector('#slaLive'); if (!live) { clearInterval(timer); return; }
        const rem = (new Date(inc.sla_deadline) - Date.now()) / 3600000;
        const state = rem < 0 ? 'overdue' : rem < (inc.sla_hours || 24) * 0.25 ? 'at_risk' : 'on_track';
        live.innerHTML = slaChip({ state, remaining_hours: rem });
      }, 30000);
    }
  };

  async function verifyEvidence(eid) {
    try {
      const v = (await api(`/evidence/${eid}/verify`)).data;
      modal({ title: 'Evidence integrity check', body: `<div class="verify-box ${v.intact ? 'ok' : 'bad'}"><div class="big">${v.intact ? '✔' : '✖'}</div><div>
        <b>${v.intact ? 'File is intact' : v.exists ? 'File content has CHANGED since upload' : 'File missing from storage'}</b>
        <div class="small">SHA-256 was recomputed from the stored bytes just now.</div></div></div>
        <dl class="kv" style="margin-top:1rem"><dt>Stored SHA-256</dt><dd class="mono break">${esc(v.stored_sha256)}</dd>
        <dt>Recomputed</dt><dd class="mono break">${esc(v.recomputed_sha256 || '—')}</dd>
        <dt>Local CID</dt><dd class="mono break">${esc(v.local_cid)} ${v.cid_matches ? '✔' : '✖'}<div class="tiny muted">CIDv1 (raw codec, sha2-256) computed locally. Equals the IPFS CID for files ≤ 256 KiB added with raw leaves; it is not pinned unless Pinata is configured.</div></dd>
        <dt>IPFS</dt><dd>${v.ipfs_cid ? `<span class="mono break">${esc(v.ipfs_cid)}</span> (pinned via Pinata)` : `${esc(v.ipfs_status)}`}</dd>
        <dt>Audit references</dt><dd>${v.referenced_in_audit.length ? 'hash appears in audit entries #' + v.referenced_in_audit.join(', #') : 'not referenced'}</dd></dl>` });
    } catch (e) { toast(e.message, 'err'); }
  }

  async function runAction(action) {
    const label = inc.actions.find((a) => a.action === action).label;
    const ai = inc.ai_result;
    const sevSel = (val) => `<div class="field"><label>Severity</label><select name="severity">${options(META.severities.map((s) => [s, s[0].toUpperCase() + s.slice(1)]), val)}</select></div>`;
    const comment = (lbl = 'Comment', req = false, ph = '') => `<div class="field"><label>${lbl}${req ? ' *' : ' (optional)'}</label><textarea name="comment" placeholder="${esc(ph)}"></textarea></div>`;
    const files = (lbl = 'Attach evidence', req = false) => `<div class="field"><label>${lbl}${req ? ' *' : ' (optional)'}</label><div class="fp"></div></div>`;
    let body = '', needsFiles = false, confirmOnly = false;
    switch (action) {
      case 'stamp': {
        const policy = (await api('/sla/policies', { query: { community_id: inc.community_id } })).data;
        const ph = Object.fromEntries(policy.map((p) => [p.severity, p.hours]));
        body = `${ai ? `<div class="alert ${ai.needs_admin_attention ? 'alert-warn' : 'alert-info'} small"><b>AI (${ai.method === 'clip' ? 'CLIP' : 'heuristic fallback'}):</b> ${esc(ai.suggested_label)} · ${(ai.confidence * 100).toFixed(0)}% · severity ${esc(ai.severity_suggestion)}${ai.flags?.length ? ' · flags: ' + ai.flags.map((f) => esc(f.code)).join(', ') : ''}. You make the final decision.</div>` : ''}
          <div class="grid-2"><div class="field"><label>Final category</label><select name="category">${options(META.categories, inc.category)}</select>
          ${ai && ai.suggested_category !== inc.category ? `<div class="hint">AI suggests <a href="#" data-setcat="${esc(ai.suggested_category)}">${esc(ai.suggested_label)}</a></div>` : ''}</div>
          ${sevSel(ai?.severity_suggestion || inc.severity)}</div>
          <div class="field"><label>SLA hours (blank = community policy)</label><input type="number" name="sla_hours" min="1" max="2160" placeholder="policy">
          <div class="hint">Policy: critical ${ph.critical}h · high ${ph.high}h · medium ${ph.medium}h · low ${ph.low}h. The SLA clock starts now.</div></div>
          ${comment('Verification note', false, 'e.g. Verified on site by security supervisor')}`;
        break;
      }
      case 'assign': {
        const vs = inc.eligible_vendors || [];
        body = `<div class="field"><label>Vendor *</label><select name="vendor_id">${options(vs.map((v) => [v.id, `${v.serves_category ? '✔ ' : '✖ '}${v.name} – ${v.categories.split(',').map(catLabel).join(', ')}`]),
          (vs.find((v) => v.serves_category) || {}).id, { blank: 'Select vendor…' })}</select><div class="hint">✔ = registered for "${esc(inc.category_label)}". Only vendors linked to ${esc(inc.community_name)} are listed.</div></div>
          <label class="check small"><input type="checkbox" name="override_category" value="1"> Assign anyway if the vendor is not registered for this category</label><br>
          ${comment('Instructions for vendor')}${inc.status === 'ASSIGNED' ? '<div class="alert alert-warn small">This will supersede the current pending assignment.</div>' : ''}`;
        break;
      }
      case 'request_info': body = comment('What information is needed?', true, 'e.g. Please upload a clear photo of the leak'); break;
      case 'reject': body = comment('Rejection reason', true, 'This reason is shown to the resident'); break;
      case 'provide_info': body = comment('Your response', true) + files('Additional photos'); needsFiles = true; break;
      case 'accept': body = comment('Message (e.g. visit time)'); break;
      case 'decline': body = comment('Reason for declining', true); break;
      case 'progress': body = comment('Progress update', true, 'What has been done, what is next, ETA') + files('Work-in-progress photos'); needsFiles = true; break;
      case 'resolve': body = comment('Resolution summary', true, 'What was fixed and how it was tested') + files('Resolution (after) photos', true) +
        `<div class="small muted">SLA deadline: ${fmtDate(inc.sla_deadline)} (${inc.sla.remaining_hours !== null ? dur(inc.sla.remaining_hours) : '—'})</div>`; needsFiles = true; break;
      case 'approve': body = `<p class="small">Confirm that you have reviewed the resolution evidence. The incident will be closed and the approval recorded in the audit trail.</p>${comment('Closing note')}`; break;
      case 'reject_resolution': body = comment('What is still wrong?', true); break;
      case 'reopen': body = comment('Why is the resolution unsatisfactory?', true) + files('Photos showing the issue'); needsFiles = true; break;
      case 'escalate': body = comment('Escalation reason', true, 'Escalations at level ≥ 2 notify the PMC'); break;
      case 'set_severity': body = sevSel(inc.severity) + '<div class="hint">The SLA deadline is recalculated from the original start time.</div>' + comment(); break;
      case 'rerun_ai': confirmOnly = true; body = '<p class="small">Run AI validation again on the reported images?</p>'; break;
      case 'comment': body = comment('Comment', true) + files(); needsFiles = true; break;
      default: confirmOnly = true; body = `<p>${esc(label)}?</p>`;
    }
    let picker;
    const p = modal({ title: `${label} – ${inc.ref}`, body, wide: action === 'stamp', actions: [{ label: 'Cancel', value: null },
      { label: confirmOnly ? 'Confirm' : label, cls: ACTION_STYLE[action] || 'btn-primary', onClick: async (m) => {
        const fd = new FormData();
        m.querySelectorAll('input[name],select[name],textarea[name]').forEach((x) => {
          if (x.type === 'checkbox') { if (x.checked) fd.append(x.name, x.value); } else if (x.value !== '') fd.append(x.name, x.value);
        });
        if (picker) picker.append(fd);
        const r = await api(`/incidents/${inc.id}/actions/${action}`, { method: 'POST', form: fd });
        inc = r.data; toast(`${label}: done – now ${inc.status_label}`, 'ok'); draw(); return true;
      } }] });
    const m = document.querySelector('.modal:last-of-type');
    if (needsFiles) picker = filePicker(m.querySelector('.fp'));
    m.querySelectorAll('[data-setcat]').forEach((a) => a.onclick = (e) => { e.preventDefault(); m.querySelector('[name=category]').value = a.dataset.setcat; });
    await p;
  }

  el.innerHTML = loading();
  await load();
}
