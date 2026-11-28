// Thin fetch wrapper: bearer token, JSON/multipart, uniform errors.
const KEY = 'samriddhi.token';
export const auth = {
  get token() { return sessionStorage.getItem(KEY) || localStorage.getItem(KEY); },
  set(token, remember = true) { (remember ? localStorage : sessionStorage).setItem(KEY, token); },
  clear() { localStorage.removeItem(KEY); sessionStorage.removeItem(KEY); },
  user: null,
};

export class ApiError extends Error {
  constructor(message, status, details) { super(message); this.status = status; this.details = details; }
}

export async function api(path, { method = 'GET', body, form, query, raw } = {}) {
  let url = '/api' + path;
  if (query) {
    const q = new URLSearchParams();
    Object.entries(query).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.set(k, v); });
    const s = q.toString(); if (s) url += (url.includes('?') ? '&' : '?') + s;
  }
  const headers = {};
  if (auth.token) headers.Authorization = 'Bearer ' + auth.token;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  let res;
  try { res = await fetch(url, { method, headers, body: payload }); }
  catch (e) { throw new ApiError('Cannot reach the Samriddhi server. Is `python run.py` still running?', 0); }
  if (raw) {
    if (!res.ok) { const j = await res.json().catch(() => ({})); throw new ApiError(j.error || res.statusText, res.status); }
    return res;
  }
  const json = await res.json().catch(() => ({ ok: false, error: 'Unexpected server response' }));
  if (res.status === 401 && auth.token && !path.startsWith('/auth/login')) {
    auth.clear(); auth.user = null;
    if (!location.hash.startsWith('#/login')) location.hash = '#/login';
  }
  if (!res.ok || json.ok === false) throw new ApiError(json.error || res.statusText, res.status, json.details);
  return json;
}

export async function download(path, query, filename) {
  const res = await api(path, { query, raw: true });
  const blob = await res.blob();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename || (res.headers.get('Content-Disposition') || '').split('filename=')[1] || 'export.csv';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
