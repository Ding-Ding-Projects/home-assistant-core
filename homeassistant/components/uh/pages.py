"""HTML shells for the UH Status Hub, styled per the uh Material 3 contract."""

STYLE = """
:root {
  --bg: #fff8ed; --surface: #fffdf8; --ink: #28231f; --muted: #655f58;
  --coral: #c84f3d; --teal: #007b78; --sun: #f0bd35;
  --r-card: 16px; --r-ctl: 12px;
}
@media (prefers-color-scheme: dark) {
  :root { --bg: #201d1a; --surface: #2c2824; --ink: #f4ede4; --muted: #cfc5ba; }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: "Atkinson Hyperlegible Next", "Atkinson Hyperlegible",
    system-ui, sans-serif;
  min-height: 100vh;
}
h1, h2, h3 { font-family: Fraunces, Georgia, serif; margin: 0 0 8px; }
h1 { color: var(--coral); }
main { max-width: 60rem; margin: 0 auto; padding: 24px 16px 64px; }
.card {
  background: var(--surface); border-radius: var(--r-card);
  box-shadow: 0 1px 3px rgb(0 0 0 / 12%); padding: 20px; margin: 0 0 16px;
}
button, input, select {
  font: inherit; min-height: 48px; border-radius: var(--r-ctl);
  border: 1px solid var(--muted); background: var(--surface);
  color: var(--ink); padding: 8px 16px;
}
button.primary { background: var(--coral); border-color: var(--coral); color: #fff; }
button { cursor: pointer; transition: transform 200ms ease-out; }
button:active { transform: scale(0.97); }
:focus-visible { outline: 3px solid var(--teal); outline-offset: 2px; }
nav.tabs {
  display: flex; gap: 8px; overflow-x: auto; padding: 12px 16px;
  background: var(--surface); position: sticky; top: 0;
}
nav.tabs a {
  min-height: 48px; display: inline-flex; align-items: center;
  padding: 0 16px; border-radius: 999px; color: var(--ink);
  text-decoration: none; white-space: nowrap;
}
nav.tabs a[aria-current="page"] { background: var(--sun); color: #28231f; }
.chip {
  display: inline-block; padding: 2px 10px; border-radius: 999px;
  background: var(--teal); color: #fff; font-size: 0.8rem;
}
.muted { color: var(--muted); }
.record { display: flex; flex-direction: column; gap: 8px; }
.record .entry {
  border-left: 4px solid var(--teal); padding: 8px 12px;
  background: var(--bg); border-radius: 8px;
  animation: enter 240ms ease-out;
}
dialog {
  border: none; border-radius: var(--r-card); background: var(--surface);
  color: var(--ink); width: min(90vw, 32rem); padding: 20px;
}
@keyframes enter { from { opacity: 0; transform: translateY(8px); } }
@media (prefers-reduced-motion: reduce) {
  * { animation: none !important; transition: none !important; }
}
"""

PALETTE_JS = """
const pal = document.getElementById('palette');
addEventListener('keydown', (e) => {
  if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'f') {
    e.preventDefault(); pal.showModal();
    document.getElementById('pal-q').focus();
  }
});
function palFilter() {
  const q = document.getElementById('pal-q').value.toLowerCase();
  for (const li of document.querySelectorAll('#pal-list li')) {
    li.hidden = !li.textContent.toLowerCase().includes(q);
  }
}
function palGo(href) { pal.close(); location.href = href; }
"""

LOGIN_PAGE = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Status Hub sign in</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<div class="card">
<h1>Status Hub</h1>
<p class="muted">Sign in with your passkey to open this private site on
<strong id="host"></strong>. There is no password and no account recovery
form on this site.</p>
<button class="primary" id="login">Sign in with a passkey</button>
</div>
<div class="card" id="reg-card" hidden>
<h2 id="reg-title">Register</h2>
<p class="muted" id="reg-hint"></p>
<label>Display name <input id="reg-name" maxlength="64"></label>
<button class="primary" id="register">Create passkey</button>
</div>
<p class="muted" id="msg" role="status"></p>
</main>
<script>
const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)))
  .replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '');
const unb64u = (s) => Uint8Array.from(
  atob(s.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0));
document.getElementById('host').textContent = location.host;
const msg = (t) => document.getElementById('msg').textContent = t;
const inviteToken = new URLSearchParams(location.search).get('invite');
async function api(path, body) {{
  const resp = await fetch('/api/uh/' + path, {{
    method: 'POST', headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify(body || {{}})}});
  const data = await resp.json();
  if (!resp.ok) throw new Error(data.error || 'Request failed');
  return data;
}}
async function boot() {{
  const st = await (await fetch('/api/uh/state')).json();
  const card = document.getElementById('reg-card');
  if (st.registration_open) {{
    card.hidden = false;
    document.getElementById('reg-title').textContent = 'Claim this site';
    document.getElementById('reg-hint').textContent =
      'No one has registered yet. The first passkey becomes the owner ' +
      'and registration closes immediately.';
  }} else if (inviteToken) {{
    card.hidden = false;
    document.getElementById('reg-hint').textContent =
      'You were invited. Invitations are single use and expire.';
  }}
}}
document.getElementById('register').addEventListener('click', async () => {{
  try {{
    const name = document.getElementById('reg-name').value || 'Reader';
    const begin = await api('webauthn/register/begin', {{}});
    const cred = await navigator.credentials.create({{publicKey: {{
      challenge: unb64u(begin.challenge),
      rp: {{name: 'Status Hub', id: location.hostname}},
      user: {{id: crypto.getRandomValues(new Uint8Array(16)),
              name, displayName: name}},
      pubKeyCredParams: [{{type: 'public-key', alg: -7}},
                         {{type: 'public-key', alg: -257}}],
      authenticatorSelection: {{residentKey: 'preferred',
                               userVerification: 'preferred'}},
      attestation: 'none'}}}});
    await api('webauthn/register/finish', {{name, invite: inviteToken,
      credential: {{
        id: cred.id,
        publicKey: b64u(cred.response.getPublicKey()),
        alg: cred.response.getPublicKeyAlgorithm(),
        clientDataJSON: b64u(cred.response.clientDataJSON)}}}});
    msg('Registered. Signing in…');
    location.reload();
  }} catch (err) {{ msg(err.message); }}
}});
document.getElementById('login').addEventListener('click', async () => {{
  try {{
    const begin = await api('webauthn/login/begin', {{}});
    const cred = await navigator.credentials.get({{publicKey: {{
      challenge: unb64u(begin.challenge),
      rpId: location.hostname,
      allowCredentials: begin.credentials.map((id) => (
        {{type: 'public-key', id: unb64u(id)}})),
      userVerification: 'preferred'}}}});
    await api('webauthn/login/finish', {{
      id: cred.id,
      authenticatorData: b64u(cred.response.authenticatorData),
      clientDataJSON: b64u(cred.response.clientDataJSON),
      signature: b64u(cred.response.signature)}});
    location.reload();
  }} catch (err) {{ msg(err.message); }}
}});
boot();
</script>
</body>
</html>
"""

APP_PAGE = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Status Hub</title>
<style>{STYLE}</style>
</head>
<body>
<nav class="tabs" aria-label="Areas">
<a href="/uh/status">Agent status</a>
<a href="/uh/docs">Documentation</a>
<a href="/uh/downloads">Downloads</a>
<a href="/uh/changelog">Changelog</a>
<a href="/uh/machines">Machines</a>
<a href="/uh/settings">Settings</a>
<a href="/uh/users" data-owner hidden>People</a>
<a href="#" id="logout">Sign out</a>
</nav>
<main id="content"><p class="muted">Loading…</p></main>
<dialog id="palette" aria-label="Command palette">
<input id="pal-q" placeholder="Search commands, settings, areas…"
  oninput="palFilter()">
<ul id="pal-list">
<li><button onclick="palGo('/uh/status')">Go to agent status</button></li>
<li><button onclick="palGo('/uh/docs')">Go to documentation</button></li>
<li><button onclick="palGo('/uh/downloads')">Go to downloads</button></li>
<li><button onclick="palGo('/uh/changelog')">Go to changelog</button></li>
<li><button onclick="palGo('/uh/machines')">Go to machine capacity</button></li>
<li><button onclick="palGo('/uh/settings')">Open settings</button></li>
<li><button onclick="setAppearance('light')">Appearance: light</button></li>
<li><button onclick="setAppearance('dark')">Appearance: dark</button></li>
<li><button onclick="setAppearance('auto')">Appearance: auto</button></li>
</ul>
</dialog>
<script>
{PALETTE_JS}
const esc = (s) => String(s ?? '').replace(/[&<>"]/g,
  (c) => ({{'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}})[c]);
const page = location.pathname.replace(/^\\/uh\\/?/, '') || 'status';
for (const a of document.querySelectorAll('nav.tabs a')) {{
  if (a.getAttribute('href') === '/uh/' + page)
    a.setAttribute('aria-current', 'page');
}}
async function api(path, opts) {{
  const resp = await fetch('/api/uh/' + path, opts && {{
    method: 'POST', headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify(opts)}});
  const data = await resp.json();
  if (!resp.ok) throw new Error(data.error || 'Request failed');
  return data;
}}
function applyAppearance(mode) {{
  document.documentElement.style.colorScheme =
    mode === 'auto' ? 'light dark' : mode;
}}
async function setAppearance(mode) {{
  applyAppearance(mode);
  await api('settings', {{appearance: mode}});
}}
const fmt = (ts) => new Date(ts * 1000).toLocaleString();
async function render() {{
  const me = await api('me');
  if (me.is_owner) {{
    for (const el of document.querySelectorAll('[data-owner]'))
      el.hidden = false;
  }}
  applyAppearance(me.settings.appearance);
  const view = await api('overview');
  const el = document.getElementById('content');
  const q = new URLSearchParams(location.search).get('q') || '';
  if (page === 'status') {{
    const sid = new URLSearchParams(location.search).get('s');
    if (sid) return renderSession(el, sid, q);
    el.innerHTML = '<h1>Agent status</h1>' + (view.sessions.map((s) =>
      `<div class="card"><h2><a href="/uh/status?s=${{s.id}}">` +
      `${{esc(s.title)}}</a></h2>` +
      `<p class="muted">${{esc(s.pc)}} · updated ${{fmt(s.updated)}} · ` +
      `${{s.entries}} entries</p></div>`).join('') ||
      '<p class="muted">No agent sessions yet.</p>');
  }} else if (page === 'docs' || page === 'downloads' ||
             page === 'changelog') {{
    const items = view[page];
    el.innerHTML = `<h1>${{page[0].toUpperCase() + page.slice(1)}}</h1>` +
      (items.map((d) => `<div class="card"><h2>${{esc(d.title || '')}}</h2>` +
        (d.url ? `<p><a href="${{esc(d.url)}}">${{esc(d.url)}}</a></p>` : '') +
        `<p>${{esc(d.body || d.text || '')}}</p>` +
        `<p class="muted">${{fmt(d.ts || d.updated)}}</p></div>`).join('') ||
       '<p class="muted">Nothing published here yet.</p>');
  }} else if (page === 'machines') {{
    el.innerHTML = '<h1>Machine capacity</h1>' + (view.machines.map((m) =>
      `<div class="card"><h2>${{esc(m.pc)}}</h2>` + m.repos.map((r) =>
        `<p><span class="chip">${{esc(r.jer)}}</span> ${{esc(r.path)}} ` +
        `@ ${{esc((r.commit || '').slice(0, 10))}}` +
        `${{r.dirty ? ' · dirty' : ''}} · ` +
        `${{(r.disk_bytes / 1e6).toFixed(1)}} MB</p>`).join('') +
      '</div>').join('') ||
      '<p class="muted">No machine reports yet.</p>');
  }} else if (page === 'settings') {{
    el.innerHTML = '<h1>Settings</h1><div class="card">' +
      '<p>These preferences change only your own view.</p>' +
      '<label>Appearance <select id="set-appearance">' +
      ['auto', 'light', 'dark'].map((m) =>
        `<option ${{m === me.settings.appearance ? 'selected' : ''}}>` +
        `${{m}}</option>`).join('') +
      '</select></label></div>';
    document.getElementById('set-appearance').addEventListener('change',
      (e) => setAppearance(e.target.value));
  }} else if (page === 'users') {{
    const users = await api('users');
    el.innerHTML = '<h1>People</h1>' + users.users.map((u) =>
      `<div class="card"><h2>${{esc(u.name)}}` +
      (u.is_owner ? ' <span class="chip">owner</span>' : '') + '</h2>' +
      (u.is_owner ? '' :
        `<button onclick="removeUser('${{u.id}}')">Remove access</button>`) +
      '</div>').join('') +
      '<div class="card"><button class="primary" onclick="invite()">' +
      'Create single-use invitation</button><p id="invite-out"></p></div>';
  }}
}}
async function renderSession(el, sid, q) {{
  const s = await api('sessions/' + sid + '?q=' + encodeURIComponent(q));
  el.innerHTML = `<h1>${{esc(s.title)}}</h1>` +
    `<form><input type="hidden" name="s" value="${{esc(sid)}}">` +
    `<input name="q" value="${{esc(q)}}" ` +
    `placeholder="Search this session record"></form>` +
    '<div class="record">' + s.record.map((e) =>
      `<div class="entry"><span class="chip">${{esc(e.kind)}}</span> ` +
      `${{esc(e.text)}}<br><span class="muted">${{esc(e.by)}} · ` +
      `${{fmt(e.ts)}}</span>` +
      (e.kind === 'question' && !e.answer ?
        `<br><button onclick="reply('${{sid}}', '${{e.id}}')">` +
        'Answer ❓</button>' : '') +
      '</div>').join('') + '</div>' +
    `<div class="card"><h2>Send a request</h2>` +
    `<button class="primary" onclick="request('${{sid}}')">` +
    'Send request to session inbox</button> ' +
    `<button onclick="requestDelete('${{sid}}')">Request deletion…</button>` +
    '</div>';
}}
async function reply(sid, qid) {{
  const text = prompt('Answer for the agent:');
  if (!text) return;
  await api('sessions/' + sid + '/message',
    {{kind: 'reply', text, question_id: qid}});
  render();
}}
async function request(sid) {{
  const text = prompt('Request for the agent:');
  if (!text) return;
  await api('sessions/' + sid + '/message', {{kind: 'request', text}});
  alert('Delivered to the session inbox');
}}
async function requestDelete(sid) {{
  const phrase = 'DELETE ' + sid + ' PERMANENTLY';
  const confirmText = prompt(
    'This is destructive and cannot be undone. Type exactly: ' + phrase);
  if (confirmText === null) return;
  await api('sessions/' + sid + '/message',
    {{kind: 'delete_request', text: 'Deletion requested',
      confirm: confirmText}});
  alert('Delivered to the session inbox');
}}
async function removeUser(uid) {{
  if (!confirm('Remove this reader\\u2019s access?')) return;
  await api('users/' + uid + '/remove', {{}});
  render();
}}
async function invite() {{
  const inv = await api('invite', {{}});
  document.getElementById('invite-out').textContent =
    location.origin + '/uh?invite=' + inv.token +
    ' (single use, expires ' + fmt(inv.expires) + ')';
}}
document.getElementById('logout').addEventListener('click', async (e) => {{
  e.preventDefault(); await api('logout', {{}}); location.href = '/uh';
}});
render().catch((err) => {{
  document.getElementById('content').textContent = err.message;
}});
</script>
</body>
</html>
"""
