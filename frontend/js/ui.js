// UI helpers: escaping, formatting, badges, toasts, modals, charts.
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export const META = { categories: [], statuses: [], severities: [], catLabel: {}, statusLabel: {} };
export function setMeta(m) {
  Object.assign(META, m);
  META.catLabel = Object.fromEntries(m.categories.map((c) => [c.key, c.label]));
  META.statusLabel = Object.fromEntries(m.statuses.map((s) => [s.key, s.label]));
}

export function fmtDate(s, withTime = true) {
  if (!s) return '—';
  const d = new Date(s);
  return d.toLocaleString('en-IN', withTime ? { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }
                                            : { day: '2-digit', month: 'short', year: 'numeric' });
}
export function ago(s) {
  if (!s) return '—';
  const sec = (Date.now() - new Date(s).getTime()) / 1000;
  const f = (n, u) => `${Math.floor(n)} ${u}${Math.floor(n) === 1 ? '' : 's'} ago`;
  if (sec < 60) return 'just now'; if (sec < 3600) return f(sec / 60, 'min'); if (sec < 86400) return f(sec / 3600, 'hour');
  return f(sec / 86400, 'day');
}
export function dur(hours) {
  if (hours === null || hours === undefined) return '—';
  const neg = hours < 0; let h = Math.abs(hours);
  const d = Math.floor(h / 24); h -= d * 24; const m = Math.round((h - Math.floor(h)) * 60);
  const s = d ? `${d}d ${Math.floor(h)}h` : (Math.floor(h) ? `${Math.floor(h)}h ${m}m` : `${m}m`);
  return neg ? `${s} overdue` : s;
}
export const hrs = (h) => (h === null || h === undefined ? '—' : h < 48 ? `${h.toFixed(1)} h` : `${(h / 24).toFixed(1)} d`);
export const pct = (v) => (v === null || v === undefined ? '—' : `${v}%`);
export const short = (h, n = 10) => (h ? `${h.slice(0, n)}…${h.slice(-6)}` : '—');

const STATUS_COLOR = { REPORTED: 'b-gray', AI_VALIDATION_PENDING: 'b-violet', UNDER_REVIEW: 'b-blue', MORE_INFO_REQUIRED: 'b-amber',
  VERIFIED: 'b-teal', REJECTED: 'b-gray', ASSIGNED: 'b-blue', ACCEPTED: 'b-blue', IN_PROGRESS: 'b-violet', RESOLVED: 'b-green',
  CLOSED: 'b-dark', ESCALATED: 'b-red', REOPENED: 'b-amber' };
export const statusBadge = (s, label) => `<span class="badge ${STATUS_COLOR[s] || 'b-gray'}">${esc(label || META.statusLabel[s] || s)}</span>`;
export const sevBadge = (s) => `<span class="badge sev sev-${esc(s)}">${esc(s)}</span>`;
export function slaChip(sla) {
  if (!sla || sla.state === 'none') return '<span class="sla-chip sla-none">No SLA</span>';
  const txt = { on_track: `⏱ ${dur(sla.remaining_hours)} left`, at_risk: `⚠ ${dur(sla.remaining_hours)} left`,
    overdue: `⛔ ${dur(sla.remaining_hours)}`, met: '✔ SLA met', missed: '✖ SLA missed' }[sla.state];
  return `<span class="sla-chip sla-${sla.state}">${txt}</span>`;
}
export const catLabel = (k) => META.catLabel[k] || k;
export function chainBadge(c) {
  if (!c) return '';
  if (c.network === 'local-hash-chain') return '<span class="badge b-gray" title="Recorded in the local SHA-256 audit chain only – NOT on a blockchain">LOCAL CHAIN ONLY</span>';
  const col = { confirmed: 'b-violet', failed: 'b-red', queued: 'b-amber', submitted: 'b-amber' }[c.status] || 'b-gray';
  return `<span class="badge ${col}" title="${esc(c.network)}">⛓ ${esc(c.network)} · ${esc(c.status)}</span>`;
}

export function toast(msg, kind = '') {
  const t = document.createElement('div');
  t.className = 'toast ' + kind; t.textContent = msg;
  document.getElementById('toasts').appendChild(t);
  setTimeout(() => t.remove(), kind === 'err' ? 6500 : 3800);
}
export const errToast = (e) => toast(e.message || String(e), 'err');

export function modal({ title, body, wide = false, actions = [] }) {
  return new Promise((resolve) => {
    const bg = document.createElement('div');
    bg.className = 'modal-bg';
    bg.innerHTML = `<div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true">
      <div class="modal-h"><h3>${esc(title)}</h3><button class="btn btn-ghost btn-sm" data-x>✕</button></div>
      <div class="modal-b">${body}</div>
      ${actions.length ? `<div class="modal-f">${actions.map((a, i) => `<button class="btn ${a.cls || ''}" data-i="${i}">${esc(a.label)}</button>`).join('')}</div>` : ''}
    </div>`;
    const close = (v) => { bg.remove(); document.removeEventListener('keydown', onKey); resolve(v); };
    const onKey = (e) => { if (e.key === 'Escape') close(null); };
    document.addEventListener('keydown', onKey);
    bg.addEventListener('click', async (e) => {
      if (e.target === bg || e.target.closest('[data-x]')) return close(null);
      const b = e.target.closest('[data-i]');
      if (!b) return;
      const a = actions[+b.dataset.i];
      if (a.onClick) {
        b.disabled = true; const prev = b.innerHTML; b.innerHTML = '<span class="spinner" style="width:14px;height:14px"></span> ' + prev;
        try { const r = await a.onClick(bg.querySelector('.modal')); if (r !== false) close(r ?? true); }
        catch (err) { showFormError(bg, err); }
        finally { b.disabled = false; b.innerHTML = prev; }
      } else close(a.value ?? true);
    });
    document.body.appendChild(bg);
    const first = bg.querySelector('input,select,textarea'); if (first) first.focus();
  });
}
export function showFormError(root, err) {
  $$('.field.error', root).forEach((f) => { f.classList.remove('error'); f.querySelector('.err')?.remove(); });
  const field = err.details?.field;
  const el = field && root.querySelector(`[name="${field}"]`);
  if (el) {
    const f = el.closest('.field'); f.classList.add('error');
    f.insertAdjacentHTML('beforeend', `<div class="err">${esc(err.message)}</div>`);
  }
  errToast(err);
}
export const confirmBox = (title, text, label = 'Confirm', cls = 'btn-primary') =>
  modal({ title, body: `<p>${esc(text)}</p>`, actions: [{ label: 'Cancel', value: false }, { label, cls, value: true }] });

export function lightbox(url, caption) {
  modal({ title: caption || 'Evidence', wide: true, body: `<div class="lightbox"><img src="${esc(url)}" alt="evidence"></div>` });
}

export const loading = (msg = 'Loading…') => `<div class="loading"><span class="spinner"></span> ${esc(msg)}</div>`;
export const empty = (msg, icon = '∅') => `<div class="empty"><div class="big">${icon}</div>${esc(msg)}</div>`;
export const errorBox = (e) => `<div class="alert alert-bad"><b>Could not load:</b> ${esc(e.message || e)}</div>`;

export function options(list, selected, { blank } = {}) {
  return (blank !== undefined ? `<option value="">${esc(blank)}</option>` : '') +
    list.map((o) => { const [v, l] = Array.isArray(o) ? o : [o.key ?? o.id ?? o, o.label ?? o.name ?? o];
      return `<option value="${esc(v)}" ${String(v) === String(selected ?? '') ? 'selected' : ''}>${esc(l)}</option>`; }).join('');
}

// Charts -------------------------------------------------------------
export const PALETTE = ['#0f766e', '#f59e0b', '#2563eb', '#dc2626', '#7c3aed', '#15803d', '#db2777', '#0891b2', '#65a30d', '#ea580c', '#475569', '#a16207', '#4f46e5'];
const charts = new Set();
export function destroyCharts() { charts.forEach((c) => c.destroy()); charts.clear(); }
export function chart(canvas, config) {
  if (!window.Chart || !canvas) return null;
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = '#475569';
  const opts = config.options || {};
  const c = new Chart(canvas, { ...config, options: { responsive: true, maintainAspectRatio: false, ...opts,
    plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } }, ...(opts.plugins || {}) } } });
  charts.add(c); return c;
}

export function formData(form) {
  const fd = new FormData(form);
  return fd;
}

export function filePicker(container, { multiple = true, accept = 'image/*,.pdf', name = 'files', onChange } = {}) {
  const files = [];
  container.innerHTML = `<div class="file-drop" tabindex="0">📎 Click or drop photos / PDF here <div class="tiny muted">JPG, PNG, WEBP, GIF or PDF · up to 5 files · ${META.max_upload_mb || 10} MB each</div></div>
    <input type="file" ${multiple ? 'multiple' : ''} accept="${accept}" class="hidden"><div class="previews"></div>`;
  const input = container.querySelector('input'); const drop = container.querySelector('.file-drop'); const pv = container.querySelector('.previews');
  const render = () => {
    pv.innerHTML = files.map((f, i) => f.type.startsWith('image/')
      ? `<div class="pv" style="background-image:url(${URL.createObjectURL(f)})"><button type="button" data-rm="${i}">×</button></div>`
      : `<div class="pv">📄 ${esc(f.name.slice(0, 14))}<button type="button" data-rm="${i}">×</button></div>`).join('');
    onChange?.(files);
  };
  const add = (list) => { for (const f of list) if (files.length < 5) files.push(f); render(); };
  drop.onclick = () => input.click();
  drop.onkeydown = (e) => { if (e.key === 'Enter') input.click(); };
  input.onchange = () => { add(input.files); input.value = ''; };
  drop.ondragover = (e) => { e.preventDefault(); drop.style.borderColor = 'var(--teal)'; };
  drop.ondragleave = () => { drop.style.borderColor = ''; };
  drop.ondrop = (e) => { e.preventDefault(); drop.style.borderColor = ''; add(e.dataTransfer.files); };
  pv.onclick = (e) => { const b = e.target.closest('[data-rm]'); if (b) { files.splice(+b.dataset.rm, 1); render(); } };
  return { files, append(fd) { files.forEach((f) => fd.append(name, f)); } };
}

export function sortableTable(el, rows, columns, { onRow, initial } = {}) {
  let sortKey = initial?.key, dir = initial?.dir || 1;
  const draw = () => {
    const data = [...rows];
    if (sortKey) {
      const col = columns.find((c) => c.key === sortKey);
      const val = col.sort || ((r) => r[sortKey]);
      data.sort((a, b) => { const x = val(a), y = val(b);
        if (x === null || x === undefined) return 1; if (y === null || y === undefined) return -1;
        return (x > y ? 1 : x < y ? -1 : 0) * dir; });
    }
    el.innerHTML = `<div class="table-wrap"><table class="tbl"><thead><tr>${columns.map((c) =>
      `<th class="${c.nosort ? '' : 'sort'} ${c.cls || ''}" data-k="${c.key}">${esc(c.label)}${sortKey === c.key ? (dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead>
      <tbody>${data.length ? data.map((r, i) => `<tr class="${onRow ? 'click' : ''}" data-i="${rows.indexOf(r)}">${columns.map((c) =>
        `<td class="${c.cls || ''}">${c.render ? c.render(r) : esc(r[c.key] ?? '—')}</td>`).join('')}</tr>`).join('')
        : `<tr><td colspan="${columns.length}">${empty('No records match.')}</td></tr>`}</tbody></table></div>`;
  };
  el.onclick = (e) => {
    const th = e.target.closest('th.sort');
    if (th) { const k = th.dataset.k; dir = sortKey === k ? -dir : 1; sortKey = k; draw(); return; }
    const tr = e.target.closest('tr[data-i]');
    if (tr && onRow && !e.target.closest('button,a')) onRow(rows[+tr.dataset.i]);
  };
  draw();
}
