import { api, auth } from '../api.js';
import { app } from '../app.js';
import { esc, options, showFormError, toast } from '../ui.js';

const side = (extra = '') => `<div class="auth-side"><div><a class="brand" href="#/"><span class="brand-mark">S</span><span>SAMRIDDHI<small>THE COMMUNITY GRID</small></span></a>
  <h1 style="margin-top:2.5rem">One grid for every complaint, vendor and deadline.</h1>
  <p style="color:#a9c0c9">Log in with a demo account to experience each stakeholder's view of the same incident lifecycle.</p></div>${extra}</div>`;

export async function login(root) {
  let demo = [];
  try { demo = (await api('/auth/demo-accounts')).data; } catch { /* ignore */ }
  root.innerHTML = `<div class="auth-wrap">${side(demo.length ? `<div><h3 style="color:#fff">Demo accounts <span class="tiny" style="color:#9ee6dc">(click to sign in · password <code>${esc(demo[0].password)}</code>)</span></h3>
    <table class="demo-table">${demo.map((d, i) => `<tr data-i="${i}"><td><span class="role-chip">${esc(d.role.replace('_', ' '))}</span></td><td>${esc(d.label)}</td></tr>`).join('')}</table></div>` : '')}
  <div class="auth-main"><form class="auth-card card card-b" id="f" novalidate>
    <h2>Log in</h2><p class="muted small">Welcome back to Samriddhi.</p>
    <div class="field"><label>Email</label><input type="email" name="email" autocomplete="username" required></div>
    <div class="field"><label>Password</label><input type="password" name="password" autocomplete="current-password" required></div>
    <label class="check small"><input type="checkbox" name="remember" checked> Keep me signed in on this device</label>
    <button class="btn btn-primary btn-lg" style="width:100%;justify-content:center;margin-top:1rem">Log in</button>
    <p class="small center" style="margin-top:1rem">New resident? <a href="#/register">Create an account</a> · <a href="#/">Home</a></p>
  </form></div></div>`;
  const f = root.querySelector('#f');
  const doLogin = async (email, password, remember = true) => {
    const btn = f.querySelector('button'); btn.disabled = true;
    try {
      const r = await api('/auth/login', { method: 'POST', body: { email, password } });
      auth.set(r.data.token, remember); auth.user = r.data.user;
      toast(`Welcome, ${r.data.user.name}`, 'ok'); location.hash = app.home();
    } catch (e) { showFormError(f, e); } finally { btn.disabled = false; }
  };
  f.onsubmit = (e) => { e.preventDefault(); doLogin(f.email.value.trim(), f.password.value, f.remember.checked); };
  root.querySelectorAll('.demo-table tr').forEach((tr) => tr.onclick = () => {
    const d = demo[+tr.dataset.i]; f.email.value = d.email; f.password.value = d.password; doLogin(d.email, d.password);
  });
}

export async function register(root) {
  const comms = (await api('/communities/public')).data;
  root.innerHTML = `<div class="auth-wrap">${side()}<div class="auth-main"><form class="auth-card card card-b" id="f" novalidate>
    <h2>Resident registration</h2><p class="muted small">Staff, vendor, PMC, auditor and insurer accounts are provisioned by administrators.</p>
    <div class="field"><label>Full name</label><input type="text" name="name" required maxlength="80"></div>
    <div class="field"><label>Email</label><input type="email" name="email" required></div>
    <div class="grid-2"><div class="field"><label>Community</label><select name="community_id" required>${options(comms.map((c) => [c.id, `${c.name} (${c.city})`]), '', { blank: 'Select…' })}</select></div>
    <div class="field"><label>Flat / unit no.</label><input type="text" name="flat_no" placeholder="e.g. A-302" required></div></div>
    <div class="field"><label>Phone (optional)</label><input type="text" name="phone"></div>
    <div class="field"><label>Password</label><input type="password" name="password" autocomplete="new-password" required>
      <div class="hint">At least 8 characters with a letter and a digit. Stored only as a salted PBKDF2 hash.</div></div>
    <button class="btn btn-primary btn-lg" style="width:100%;justify-content:center">Create account</button>
    <p class="small center" style="margin-top:1rem">Already registered? <a href="#/login">Log in</a></p></form></div></div>`;
  const f = root.querySelector('#f');
  f.onsubmit = async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(f));
    try {
      const r = await api('/auth/register', { method: 'POST', body });
      auth.set(r.data.token); auth.user = r.data.user; toast('Account created', 'ok'); location.hash = '#/dashboard';
    } catch (err) { showFormError(f, err); }
  };
}
