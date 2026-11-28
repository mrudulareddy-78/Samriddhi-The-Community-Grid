// Shared rich components: AI validation panel, lifecycle progress.
import { esc, catLabel } from './ui.js';

export function aiPanel(r, { compact = false, applyButtons = false } = {}) {
  if (!r) return '<div class="ai-panel"><b>AI validation</b><p class="small muted">No AI result recorded (no image evidence, or validation still pending).</p></div>';
  const clip = r.method === 'clip';
  const bar = (s) => `<div class="conf"><span style="width:${Math.round(s * 100)}%"></span></div>`;
  const rows = (list) => list.map((x) => `<div class="score-row"><span>${esc(x.label)}</span>${bar(x.score)}<span class="right mono">${(x.score * 100).toFixed(1)}%</span></div>`).join('');
  const imgs = (r.images || []).map((im) => `<div class="small" style="margin-top:.5rem"><b>${esc(im.name)}</b> · ${im.quality.width}×${im.quality.height}px · brightness ${im.quality.brightness} · contrast ${im.quality.contrast}
      ${im.clip ? `<div class="tiny muted">CLIP best-matching prompt: “${esc(im.clip.best_matching_prompt)}” · P(irrelevant) = ${(im.clip.irrelevant_probability * 100).toFixed(1)}%</div>` : ''}
      ${im.colour_cues ? `<div class="tiny muted">${esc(im.colour_cues.note)} Fractions: ${Object.entries(im.colour_cues.pixel_fractions).map(([k, v]) => `${k} ${(v * 100).toFixed(0)}%`).join(', ')}</div>` : ''}</div>`).join('');
  return `<div class="ai-panel ${clip ? 'clip' : 'fb'}">
    <div class="ai-method"><b>AI validation</b>
      <span class="badge ${clip ? 'b-green' : 'b-amber'}">${clip ? '✔ CLIP zero-shot (real model inference)' : '⚠ Heuristic fallback – NOT CLIP'}</span>
      ${r.model ? `<span class="tiny muted mono">${esc(r.model)}</span>` : ''}<span class="tiny muted">${r.inference_ms} ms</span></div>
    ${!clip && r.fallback_reason ? `<div class="tiny muted" style="margin-bottom:.5rem">Why fallback: ${esc(r.fallback_reason)}</div>` : ''}
    <div class="grid-2"><div>
      <div class="small muted">Suggested category</div><div style="font-size:1.1rem;font-weight:800">${esc(r.suggested_label)}</div>
      <div class="small">${r.suggested_category === r.selected_category ? '✔ matches the selected category' : `≠ selected: <b>${esc(catLabel(r.selected_category))}</b>`}</div>
      ${applyButtons && r.suggested_category !== r.selected_category ? `<button type="button" class="btn btn-sm" data-apply-cat="${esc(r.suggested_category)}" style="margin-top:.35rem">Use suggested category</button>` : ''}
    </div><div>
      <div class="small muted">Confidence</div><div style="font-size:1.1rem;font-weight:800">${(r.confidence * 100).toFixed(1)}%</div>${bar(r.confidence)}
      <div class="small" style="margin-top:.3rem">Suggested severity: <b style="text-transform:capitalize">${esc(r.severity_suggestion)}</b>
      ${applyButtons ? ` <button type="button" class="btn btn-sm" data-apply-sev="${esc(r.severity_suggestion)}">Use</button>` : ''}</div>
      ${r.image_relevant === false ? '<div class="small" style="color:var(--red)">Image judged NOT relevant</div>' : r.image_relevant ? '<div class="small" style="color:var(--green)">Image judged relevant</div>' : ''}
    </div></div>
    ${(r.flags || []).map((f) => `<div class="flag ${f.level}"><b>${f.level === 'warning' ? '⚑' : 'ℹ'} ${esc(f.code)}</b><span>${esc(f.message)}</span></div>`).join('')}
    ${compact ? '' : `<details style="margin-top:.7rem"><summary class="small" style="cursor:pointer"><b>Show scores & reasoning</b></summary>
      <div class="cols cols-2" style="margin-top:.5rem"><div><div class="small muted">${clip ? 'Combined (75% image, 25% text)' : 'Combined (text keywords + weak colour cues)'}</div>${rows(r.category_scores || [])}</div>
      <div><div class="small muted">Text keyword analysis</div>${rows(r.text_scores || []) || '<div class="tiny muted">No category keywords found.</div>'}</div></div>
      <div class="small muted" style="margin-top:.5rem">Severity reasoning</div><ul class="small" style="margin:.2rem 0 0 1rem;padding:0">${(r.severity_reasons || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>${imgs}</details>`}
    <div class="tiny muted" style="margin-top:.6rem">${esc(r.disclaimer)}</div></div>`;
}

const FLOW = ['REPORTED', 'UNDER_REVIEW', 'VERIFIED', 'ASSIGNED', 'ACCEPTED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED'];
const LABEL = { REPORTED: 'Reported', UNDER_REVIEW: 'Review', VERIFIED: 'Stamped', ASSIGNED: 'Assigned', ACCEPTED: 'Accepted', IN_PROGRESS: 'In progress', RESOLVED: 'Resolved', CLOSED: 'Closed' };
export function progressSteps(inc) {
  const map = { AI_VALIDATION_PENDING: 'UNDER_REVIEW', MORE_INFO_REQUIRED: 'UNDER_REVIEW', REOPENED: 'VERIFIED' };
  let cur = map[inc.status] || inc.status;
  if (inc.status === 'ESCALATED') {
    const last = [...inc.history].reverse().find((h) => h.from_status && h.to_status === 'ESCALATED');
    cur = map[last?.from_status] || last?.from_status || 'IN_PROGRESS';
  }
  if (inc.status === 'REJECTED') return '<div class="alert alert-bad" style="margin:.6rem 0 0">This incident was rejected during verification and the lifecycle ended.</div>';
  const idx = FLOW.indexOf(cur);
  return `<div class="progress-steps">${FLOW.map((s, i) => `<div class="st ${i < idx || (s === 'CLOSED' && cur === 'CLOSED') ? 'done' : ''} ${i === idx && cur !== 'CLOSED' ? 'cur' : ''}">${LABEL[s]}</div>`).join('')}</div>`;
}
