import { api, auth, download } from '../api.js';
import { chainBadge, empty, esc, fmtDate, loading, modal, options, short, toast } from '../ui.js';

export default async function auditPage(el) {
  const u = auth.user;
  const st = { page: 1, q: '', action: '' };
  el.innerHTML = `<div class="page-head"><div><h1>Audit trail & integrity</h1><p>Every governance action is appended to a SHA-256 hash chain: each entry's hash covers the previous hash and its own content, so edits, deletions or re-ordering are detectable.</p></div>
    <div class="btn-row"><button class="btn" id="csv">⇩ Audit CSV</button>${['auditor', 'rwa_admin'].includes(u.role) ? '<button class="btn" id="anchor">⚓ Anchor checkpoint</button>' : ''}<button class="btn btn-primary" id="verify">✔ Verify entire chain</button></div></div>
  <div id="vr"></div>
  <div class="filters"><div class="field grow"><label>Search payload / actor</label><input type="text" id="q" placeholder="e.g. SAM-GM-0033 or Suresh"></div>
    <div class="field"><label>Action</label><select id="act"><option value="">All actions</option></select></div><div class="btn-row"><button class="btn btn-primary" id="go">Filter</button></div></div>
  <div class="card" id="log">${loading()}</div>`;
  const verify = async () => {
    const box = el.querySelector('#vr'); box.innerHTML = loading('Recomputing every hash…');
    try {
      const v = (await api('/audit/verify')).data, cp = v.last_checkpoint;
      box.innerHTML = `<div class="verify-box ${v.valid ? 'ok' : 'bad'}" style="margin-bottom:1rem"><div class="big">${v.valid ? '✔' : '✖'}</div><div style="flex:1">
        <b>${v.valid ? 'Audit chain intact' : 'INTEGRITY FAILURE'}</b> · ${v.entries_checked} entries recomputed at ${fmtDate(v.verified_at)}
        ${v.valid ? `<div class="small mono break">head hash ${esc(v.head_hash)}</div>` : `<div class="small">Broken at entry #${v.broken_at_seq}: ${esc(v.problem)}</div>`}
        ${cp ? `<div class="small" style="margin-top:.35rem">Last checkpoint: entry #${cp.anchored_seq} anchored ${fmtDate(cp.created_at)} on <b>${esc(cp.network === 'local-hash-chain' ? 'local audit chain only (not blockchain)' : cp.network)}</b>
          ${cp.tx_hash ? ` · tx <span class="mono">${esc(short(cp.tx_hash))}</span>` : ''} · ${cp.matches_current_db ? '✔ matches current database' : '✖ DOES NOT match current database'}
          ${cp.onchain_verified !== undefined ? ` · on-chain verifyCheckpoint() = <b>${cp.onchain_verified}</b>` : ''}</div>` : ''}</div></div>`;
    } catch (e) { box.innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; }
  };
  const draw = async () => {
    const box = el.querySelector('#log'); box.innerHTML = loading();
    const r = await api('/audit/log', { query: { ...st, page_size: 50 } });
    const sel = el.querySelector('#act');
    if (sel.options.length === 1) sel.innerHTML += options(r.actions.map((a) => [a, a]), st.action);
    const pages = Math.ceil(r.total / r.page_size);
    box.innerHTML = `<div class="card-h"><h3>${r.total} audit entries</h3><span class="tiny muted">newest first · click a row for payload & verification</span></div>
    <div class="table-wrap"><table class="tbl"><thead><tr><th>#</th><th>Time</th><th>Action</th><th>Entity</th><th>Actor</th><th>Hash</th><th>Prev hash</th><th>Anchoring</th></tr></thead><tbody>
    ${r.data.map((a, i) => `<tr class="click" data-i="${i}"><td class="mono">${a.seq}</td><td class="small nowrap">${fmtDate(a.created_at)}</td><td><b class="small">${esc(a.action)}</b></td>
      <td class="small">${a.incident_ref ? `<a class="mono" href="#/incidents/${a.incident_id}">${esc(a.incident_ref)}</a>` : `${esc(a.entity_type)} ${esc(a.entity_id || '')}`}</td><td class="small">${esc(a.actor_label)}</td>
      <td class="mono tiny">${esc(short(a.hash, 10))}</td><td class="mono tiny muted">${esc(short(a.prev_hash, 8))}</td>
      <td>${a.network ? chainBadge({ network: a.network, status: a.chain_status }) : '<span class="tiny muted">hash chain</span>'}</td></tr>`).join('') || `<tr><td colspan="8">${empty('No entries')}</td></tr>`}</tbody></table></div>
    ${pages > 1 ? `<div class="btn-row" style="justify-content:center;padding:.8rem"><button class="btn btn-sm" data-p="${r.page - 1}" ${r.page <= 1 ? 'disabled' : ''}>← Newer</button><span class="small">Page ${r.page}/${pages}</span><button class="btn btn-sm" data-p="${r.page + 1}" ${r.page >= pages ? 'disabled' : ''}>Older →</button></div>` : ''}`;
    box.querySelectorAll('[data-p]').forEach((b) => b.onclick = () => { st.page = +b.dataset.p; draw(); });
    box.querySelectorAll('tr[data-i]').forEach((tr) => tr.onclick = async (e) => {
      if (e.target.closest('a')) return;
      const a = r.data[+tr.dataset.i];
      const v = (await api(`/audit/entries/${a.id}/verify`)).data;
      modal({ title: `Audit entry #${a.seq} – ${a.action}`, wide: true, body: `<div class="verify-box ${v.content_intact && v.link_intact ? 'ok' : 'bad'}"><div class="big">${v.content_intact && v.link_intact ? '✔' : '✖'}</div>
        <div><b>${v.content_intact ? 'Content hash matches' : 'Content was modified'}</b> · ${v.link_intact ? 'linked correctly to entry #' + (a.seq - 1) : 'chain link broken'}</div></div>
        <dl class="kv" style="margin-top:1rem"><dt>Stored hash</dt><dd class="mono break">${esc(v.stored_hash)}</dd><dt>Recomputed</dt><dd class="mono break">${esc(v.recomputed_hash)}</dd>
        <dt>Prev hash</dt><dd class="mono break">${esc(a.prev_hash)}</dd><dt>Actor</dt><dd>${esc(a.actor_label)}</dd><dt>Time</dt><dd>${fmtDate(a.created_at)}</dd>
        <dt>Anchoring</dt><dd>${a.network ? `${chainBadge({ network: a.network, status: a.chain_status })} ${esc(a.contract_name || '')} ${a.tx_hash ? `<div class="mono break tiny">${esc(a.tx_hash)}</div>` : ''}` : 'Local hash chain only'}</dd></dl>
        <div class="small muted" style="margin:.6rem 0 .3rem">Canonical payload (hashed)</div><div class="json">${esc(JSON.stringify(a.payload, null, 2))}</div>
        <p class="tiny muted">hash = SHA-256(prev_hash ‖ canonical JSON of {seq, action, entity, incident, community, actor, payload, created_at})</p>` });
    });
  };
  el.querySelector('#verify').onclick = verify;
  el.querySelector('#csv').onclick = () => download('/reports/audit.csv');
  el.querySelector('#go').onclick = () => { st.q = el.querySelector('#q').value; st.action = el.querySelector('#act').value; st.page = 1; draw(); };
  el.querySelector('#anchor')?.addEventListener('click', async () => {
    try { const r = (await api('/audit/anchor', { method: 'POST' })).data;
      toast(`Checkpoint at entry #${r.anchored_seq} recorded (${r.network === 'local-hash-chain' ? 'local only – blockchain not configured' : r.network})`, 'ok'); verify(); draw(); }
    catch (e) { toast(e.message, 'err'); }
  });
  await Promise.all([verify(), draw()]);
}

export async function ledger(el) {
  const u = auth.user;
  el.innerHTML = loading();
  const draw = async (status = '') => {
    const r = await api('/chain/records', { query: { status } });
    const c = r.chain;
    const on = c.mode === 'blockchain';
    const counts = r.data.reduce((m, x) => ({ ...m, [x.status]: (m[x.status] || 0) + 1 }), {});
    el.innerHTML = `<div class="page-head"><div><h1>Blockchain ledger</h1><p>Governance events mapped to the seven Samriddhi smart contracts. The network column tells you where each event really lives.</p></div>
      ${on && ['auditor', 'rwa_admin'].includes(u.role) ? '<button class="btn" id="retry">↻ Retry failed</button>' : ''}</div>
    <div class="alert ${on ? 'alert-ok' : 'alert-warn'}"><b>${on ? `Blockchain mode: ${esc(c.network)} (chain id ${c.chain_id})` : 'Local mode – no blockchain configured.'}</b> ${esc(c.reason)}<br>
      ${on ? `Signing account <span class="mono">${esc(c.account)}</span>. Queued events are sent by a background worker; tx hashes come from real network receipts.`
        : 'Events below are stored ONLY in the local SHA-256 audit chain. They have no transaction hash and are not on Polygon. See README → "Optional: Polygon Amoy" to deploy the contracts and enable on-chain recording.'}</div>
    <div class="cols cols-2"><div class="card"><div class="card-h"><h3>Smart contracts</h3></div><div class="table-wrap"><table class="tbl"><tbody>
      ${Object.entries(c.contracts).map(([n, a]) => `<tr><td><b>${esc(n)}</b></td><td class="mono tiny">${a ? (c.explorer ? `<a href="${esc(c.explorer)}/address/${esc(a)}" target="_blank" rel="noopener">${esc(a)}</a>` : esc(a)) : '<span class="muted">not deployed (local mode)</span>'}</td></tr>`).join('')}</tbody></table></div></div>
    <div class="card"><div class="card-h"><h3>Record status</h3></div><div class="card-b"><div class="kpis" style="grid-template-columns:repeat(2,1fr)">${Object.entries(counts).map(([k, v]) => `<div class="kpi"><div class="lbl">${esc(k)}</div><div class="val">${v}</div></div>`).join('')}</div>
      <p class="tiny muted">Mapping: stamping → IncidentRegistry.stampIncident · assignment → VendorRegistry.recordAssignment · resolution submit/approve/reopen → IncidentRegistry.recordLifecycleEvent ·
      SLA policy/breach → SLAPolicy · escalation → EscalationLog · compliance → ComplianceTracker · claims → InsuranceClaims · audit checkpoints → AuditVault.</p></div></div></div>
    <div class="filters"><div class="field"><label>Status</label><select id="fs">${options(['local-only', 'queued', 'submitted', 'confirmed', 'failed'].map((s) => [s, s]), status, { blank: 'All' })}</select></div></div>
    <div class="card"><div class="table-wrap"><table class="tbl"><thead><tr><th>Time</th><th>Event</th><th>Incident</th><th>Contract.function</th><th>Network</th><th>Transaction hash</th><th>Block</th><th>Audit #</th></tr></thead><tbody>
    ${r.data.map((x) => `<tr><td class="small nowrap">${fmtDate(x.created_at)}</td><td><b class="small">${esc(x.event)}</b></td>
      <td class="nowrap">${x.incident_ref ? `<a class="mono small" href="#/incidents/${x.incident_id}">${esc(x.incident_ref)}</a>` : '—'}</td>
      <td class="mono tiny">${esc(x.contract_name)}.${esc(x.function_name)}${x.contract_address ? `<div class="muted">${esc(short(x.contract_address, 8))}</div>` : ''}</td>
      <td>${chainBadge(x)}${x.error ? `<div class="tiny" style="color:var(--red)">${esc(x.error.slice(0, 120))}</div>` : ''}</td>
      <td class="mono tiny">${x.tx_hash ? (c.explorer ? `<a href="${esc(c.explorer)}/tx/${esc(x.tx_hash)}" target="_blank" rel="noopener">${esc(short(x.tx_hash, 12))}</a>` : esc(short(x.tx_hash, 12))) : '<span class="muted">— (no on-chain tx)</span>'}</td>
      <td class="small">${x.block_number ?? '—'}</td><td class="mono small">${x.audit_seq}</td></tr>`).join('') || `<tr><td colspan="8">${empty('No records')}</td></tr>`}</tbody></table></div></div>`;
    el.querySelector('#fs').onchange = (e) => draw(e.target.value);
    el.querySelector('#retry')?.addEventListener('click', async () => { try { await api('/chain/retry', { method: 'POST' }); toast('Failed records re-queued', 'ok'); draw(status); } catch (e) { toast(e.message, 'err'); } });
  };
  await draw();
}
