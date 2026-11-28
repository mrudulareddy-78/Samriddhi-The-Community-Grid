import { api } from '../api.js';
import { aiPanel } from '../components.js';
import { META, esc, filePicker, loading, options, showFormError, toast } from '../ui.js';

export default async function report(el) {
  el.innerHTML = `<div class="page-head"><div><h1>Report an incident</h1><p>Attach a clear photo. Samriddhi's AI checks that the image matches the problem before it reaches your RWA.</p></div></div>
  <div class="cols cols-main"><form class="card card-b" id="f" novalidate>
    <div class="field"><label>Title</label><input type="text" name="title" maxlength="120" placeholder="e.g. Water leaking from ceiling near B-block lift" required></div>
    <div class="grid-2">
      <div class="field"><label>Category</label><select name="category" required>${options(META.categories, '', { blank: 'Select category…' })}</select></div>
      <div class="field"><label>Location within community</label><input type="text" name="location" maxlength="150" placeholder="Block / floor / landmark" required></div></div>
    <div class="field"><label>Description</label><textarea name="description" maxlength="3000" placeholder="What is happening, since when, who is affected?" required></textarea>
      <div class="hint">Minimum 10 characters. Mention safety risks (sparks, smoke, trapped people) so severity is estimated correctly.</div></div>
    <div class="field"><label>Severity (optional)</label><select name="severity">${options(META.severities.map((s) => [s, s[0].toUpperCase() + s.slice(1)]), '', { blank: 'Let the RWA decide (AI will suggest)' })}</select></div>
    <div class="field"><label>Photos / evidence</label><div id="fp"></div></div>
    <div class="btn-row"><button type="button" class="btn" id="analyze">◎ Run AI validation preview</button><button class="btn btn-primary" id="submit">Submit incident</button></div>
    <p class="tiny muted" style="margin-top:.6rem">The preview runs the same AI used after submission; nothing is saved until you click Submit.</p>
  </form>
  <div><div id="ai"><div class="ai-panel"><b>AI validation preview</b><p class="small muted">Fill in the details, add a photo and click <i>Run AI validation preview</i>.
    The result shows the suggested category, a confidence score, a severity estimate and any mismatch or suspicious-image flags.</p></div></div>
  <div class="card card-b" style="margin-top:1rem"><h3>What happens next</h3><ol class="small" style="padding-left:1.1rem;margin:0">
    <li>Your incident enters the RWA verification queue with the AI result attached.</li><li>The RWA admin stamps it and an SLA deadline is set from your community's policy.</li>
    <li>A vendor is assigned; you are notified at every step.</li><li>You can review resolution photos and reopen the incident if the fix is unsatisfactory.</li></ol></div></div></div>`;
  const f = el.querySelector('#f');
  const picker = filePicker(el.querySelector('#fp'));
  const build = () => { const fd = new FormData(f); picker.append(fd); return fd; };
  const bindApply = () => {
    el.querySelectorAll('[data-apply-cat]').forEach((b) => b.onclick = () => { f.category.value = b.dataset.applyCat; toast('Category updated to AI suggestion'); });
    el.querySelectorAll('[data-apply-sev]').forEach((b) => b.onclick = () => { f.severity.value = b.dataset.applySev; toast('Severity set to AI suggestion'); });
  };
  el.querySelector('#analyze').onclick = async () => {
    if (!f.category.value) { toast('Choose a category first so the AI can check for mismatches', 'err'); return; }
    const box = el.querySelector('#ai'); box.innerHTML = `<div class="ai-panel">${loading('Running AI validation… (first CLIP run can take a while)')}</div>`;
    try { const r = await api('/ai/analyze', { method: 'POST', form: build() }); box.innerHTML = aiPanel(r.data, { applyButtons: true }); bindApply(); }
    catch (e) { box.innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; }
  };
  f.onsubmit = async (e) => {
    e.preventDefault();
    const btn = el.querySelector('#submit'); btn.disabled = true; btn.innerHTML = '<span class="spinner" style="width:14px;height:14px"></span> Submitting…';
    try {
      const r = await api('/incidents', { method: 'POST', form: build() });
      toast(`Incident ${r.data.ref} submitted`, 'ok'); location.hash = `#/incidents/${r.data.id}`;
    } catch (err) { showFormError(f, err); btn.disabled = false; btn.textContent = 'Submit incident'; }
  };
}
