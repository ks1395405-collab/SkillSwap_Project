/* SkillSwap frontend — login-gated SPA over the Flask + SQLite backend.
   Sessions are cookie-based; every feature lives behind the auth gate. */
const API = '/api';
let ME = null;
let chatWith = null;
let chatTimer = null;
let sortMode = 'match';
let skillsDraft = [];
let pollTimer = null;
let convFilter = '';

const $ = s => document.querySelector(s);
const $$ = s => document.querySelectorAll(s);
const esc = s => { const d = document.createElement('div'); d.textContent = s ?? ''; return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;'); };
const avatar = (name, color, cls = '') => `<div class="avatar ${cls}" style="background:${color || '#8B7CFF'}">${esc((name || '?')[0].toUpperCase())}</div>`;

function toast(msg, isErr = false) {
  const t = $('#toast');
  t.textContent = msg; t.classList.toggle('err', isErr); t.classList.add('show');
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('show'), 2800);
}

async function api(path, opts = {}) {
  let res;
  try {
    res = await fetch(API + path, {
      method: opts.method || 'GET',
      headers: { 'Content-Type': 'application/json' },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      credentials: 'same-origin'
    });
  } catch (_) {
    throw new Error("Can't reach the server. Make sure the SkillSwap backend is running (python app.py).");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || 'Something went wrong');
  return data;
}

/* ---------------- LOGIN PAGE UI (validation, show/hide password, views, loading) ----------------
   initAuthUI() is shared by the Flask app and the static demo; each passes its own handlers.
   A handler does the work and throws Error(message) on failure.                              */
function initAuthUI(h) {
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const card = $('#loginCard');
  const views = { login: $('#viewLogin'), signup: $('#viewSignup'), reset: $('#viewReset') };

  function alertBox(msg, kind) {
    const a = $('#authAlert');
    if (!msg) { a.classList.remove('show'); return; }
    a.className = 'auth-alert show ' + (kind || 'error');
    a.querySelector('use').setAttribute('href', kind === 'ok' ? '#i-ok' : '#i-alert');
    $('#authAlertText').textContent = msg;
    if (kind !== 'ok') { card.classList.remove('shake'); void card.offsetWidth; card.classList.add('shake'); }
  }
  function fieldErr(id, msg) {
    const f = $('#' + id); f.classList.toggle('bad', !!msg);
    f.querySelector('.fld-err span').textContent = msg || '';
    const inp = f.querySelector('input'); if (inp) inp.setAttribute('aria-invalid', msg ? 'true' : 'false');
    return !msg;
  }
  function clearErrors() { $$('#loginCard .fld').forEach(f => fieldErr(f.id, '')); alertBox(''); }
  function go(which) {
    clearErrors();
    Object.entries(views).forEach(([k, el]) => el.classList.toggle('on', k === which));
    const first = views[which].querySelector('input:not([type=checkbox])');
    if (first && window.matchMedia('(hover:hover)').matches) setTimeout(() => first.focus(), 60);
  }
  window.authGo = go;
  function loading(btn, on, txt) {
    const bt = btn.querySelector('.bt');
    if (on) { btn._t = bt.textContent; bt.textContent = txt; } else if (btn._t) bt.textContent = btn._t;
    btn.disabled = on; btn.classList.toggle('loading', on);
  }
  const vEmail = (id, v) => fieldErr(id, !v ? 'Enter your email address.' : !EMAIL_RE.test(v) ? 'Enter a valid email, like name@example.com.' : '');

  /* show / hide password */
  $$('#loginCard .eye').forEach(b => b.addEventListener('click', () => {
    const inp = $('#' + b.dataset.eye), show = inp.type === 'password';
    inp.type = show ? 'text' : 'password';
    b.setAttribute('aria-pressed', show); b.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    b.querySelector('use').setAttribute('href', show ? '#i-eye-off' : '#i-eye');
    inp.focus();
  }));

  /* view switching */
  $('#goSignup').onclick = () => go('signup');
  $('#goReset').onclick = () => { go('reset'); $('#rsEmail').value = $('#loginEmail').value.trim(); };
  $$('#loginCard [data-go]').forEach(b => b.onclick = () => go(b.dataset.go));

  /* clear a field's error as soon as the user edits it */
  $$('#loginCard input').forEach(i => i.addEventListener('input', () => {
    const f = i.closest('.fld'); if (f && f.classList.contains('bad')) fieldErr(f.id, '');
    alertBox('');
  }));

  /* password strength (sign-up) */
  $('#suPass').addEventListener('input', e => {
    const v = e.target.value; let s = 0;
    if (v.length >= 6) s++; if (v.length >= 10) s++; if (/[A-Z]/.test(v) && /[a-z]/.test(v)) s++; if (/\d/.test(v) && /[^A-Za-z0-9]/.test(v)) s++;
    if (!v) s = 0; else if (v.length < 6) s = 1; else s = Math.max(s, 2);
    $('#suMeter').dataset.s = s;
    $('#suMeterTxt').textContent = !v ? '' : ['', 'Too short — use at least 6 characters', 'Fair', 'Good', 'Strong'][s];
  });

  /* demo accounts: fill the form so the user can press Sign in */
  const fill = (e, p) => { go('login'); $('#loginEmail').value = e; $('#loginPass').value = p; clearErrors(); $('#btnLogin').focus(); };
  $('#btnDemoPriya').onclick = () => fill('priya@demo.io', 'password123');
  $('#btnDemoSam').onclick = () => fill('sam@demo.io', 'password123');
  /* No demo admin chip: admin credentials are created on the server, never shipped in the frontend. */

  /* submit: login */
  views.login.addEventListener('submit', async e => {
    e.preventDefault(); clearErrors();
    const email = $('#loginEmail').value.trim(), pass = $('#loginPass').value;
    const ok1 = vEmail('fLoginEmail', email);
    const ok2 = fieldErr('fLoginPass', pass ? '' : 'Enter your password.');
    if (!ok1 || !ok2) { (ok1 ? $('#loginPass') : $('#loginEmail')).focus(); return; }
    const btn = $('#btnLogin'); loading(btn, true, 'Signing in…');
    try { await h.login({ email, password: pass, remember: $('#loginRemember').checked }); $('#loginPass').value = ''; }
    catch (err) { alertBox(err.message); }
    finally { loading(btn, false); }
  });
  /* submit: sign up */
  views.signup.addEventListener('submit', async e => {
    e.preventDefault(); clearErrors();
    const name = $('#suName').value.trim(), city = $('#suCity').value.trim(), email = $('#suEmail').value.trim(), pass = $('#suPass').value;
    const r = [
      fieldErr('fSuName', name.length < 2 ? 'Enter your full name.' : ''),
      vEmail('fSuEmail', email),
      fieldErr('fSuPass', !pass ? 'Choose a password.' : pass.length < 6 ? 'Password must be at least 6 characters.' : '')
    ];
    if (r.includes(false)) { const bad = $('#viewSignup .fld.bad input'); if (bad) bad.focus(); return; }
    const btn = $('#btnSignup'); loading(btn, true, 'Creating account…');
    try { await h.signup({ name, email, city, password: pass }); }
    catch (err) { alertBox(err.message); }
    finally { loading(btn, false); }
  });
  /* submit: reset */
  views.reset.addEventListener('submit', async e => {
    e.preventDefault(); clearErrors();
    const email = $('#rsEmail').value.trim(), pass = $('#rsPass').value;
    const ok1 = vEmail('fRsEmail', email);
    const ok2 = fieldErr('fRsPass', !pass ? 'Choose a new password.' : pass.length < 6 ? 'Password must be at least 6 characters.' : '');
    if (!ok1 || !ok2) return;
    const btn = $('#btnReset'); loading(btn, true, 'Updating…');
    try {
      await h.reset({ email, new_password: pass });
      $('#loginEmail').value = email; $('#loginPass').value = ''; $('#rsPass').value = '';
      go('login'); alertBox('Password updated. Sign in with your new password.', 'ok'); $('#loginPass').focus();
    } catch (err) { alertBox(err.message); }
    finally { loading(btn, false); }
  });
}

/* ---------------- THEME — one toggle element, two palettes ---------------- */
function applyTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
  try { localStorage.setItem('ss_theme', t); } catch (e) {}
  const b = $('#themeToggle'); if (!b) return;
  const label = t === 'dark' ? 'Switch to light theme' : 'Switch to dark theme';
  b.title = label; b.setAttribute('aria-label', label);
}
function toggleTheme() { applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark'); }
function initTheme() {
  $('#themeToggle').addEventListener('click', toggleTheme);
  applyTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark');
}
/* The single toggle lives top-right on the login page and in the sidebar once signed in */
function placeThemeToggle(inApp) {
  const slot = inApp ? $('#themeSlotApp') : $('#themeSlotAuth'), t = $('#themeToggle');
  if (slot && t.parentElement !== slot) slot.appendChild(t);
}

/* ---------------- AUTH GATE (talks to the Flask backend) ---------------- */
/* Keep the sidebar (and its footer/theme toggle) inside the visible area when the demo banner is showing */
function syncBannerHeight() {
  const b = document.querySelector('.demo-banner');
  const h = b && b.offsetParent !== null ? b.offsetHeight : 0;
  document.documentElement.style.setProperty('--banner-h', h + 'px');
}
window.addEventListener('resize', syncBannerHeight);

function showAuth() {
  $('#authView').style.display = 'flex'; $('#appView').style.display = 'none';
  placeThemeToggle(false); syncBannerHeight(); stopPolling();
}
function showApp() {
  $('#authView').style.display = 'none'; $('#appView').style.display = 'block';
  placeThemeToggle(true);
}
initAuthUI({
  async login(body) {
    const d = await api('/auth/login', { method: 'POST', body });
    const next = new URLSearchParams(location.search).get('next');
    if (next === '/admin' && d.is_admin) { location.href = '/admin'; return; }
    enterApp(d.user);
  },
  async signup(body) {
    const d = await api('/auth/register', { method: 'POST', body });
    enterApp(d.user);
    toast('Welcome to SkillSwap! Add a few skills so we can match you ✨');
  },
  async reset(body) {
    await api('/auth/password-reset', { method: 'POST', body });
  }
});

/* Secure logout: ends the Flask session server-side, then shows the gate */
async function logout() {
  try { await api('/auth/logout', { method: 'POST' }); } catch {}
  ME = null; chatWith = null;
  if (chatTimer) { clearInterval(chatTimer); chatTimer = null; }
  showAuth();
  authGo('login');
  toast('Logged out. See you soon!');
}
$('#btnLogout').onclick = () => { hideMenu(); logout(); };

function enterApp(user) {
  ME = user;
  showApp();
  $('#navAvatar').style.background = user.avatar_color;
  $('#navAvatar').textContent = user.name[0].toUpperCase();
  $('#menuName').textContent = user.name;
  $('#menuEmail').textContent = user.email;
  $('#menuName2').textContent = user.name;
  $('#menuEmail2').textContent = user.email;
  $('#heroGreeting').textContent = `Welcome back, ${user.name.split(' ')[0]} 👋`;
  $('#adminLink').style.display = (user.is_admin || user.role === 'admin') ? 'flex' : 'none';
  $('#demoBanner').style.display = user.email.endsWith('@demo.io') ? 'block' : 'none';
  syncBannerHeight();
  nav('home');
  startPolling();
}

/* ---------------- PROFILE DROPDOWN ---------------- */
const menu = $('#avatarMenu');
function showMenu(anchor) {
  const r = anchor.getBoundingClientRect();
  menu.style.display = 'block';
  const mw = menu.offsetWidth, mh = menu.offsetHeight;
  let top = r.bottom + 8, left = Math.min(r.left, window.innerWidth - mw - 12);
  if (top + mh > window.innerHeight - 12) top = r.top - mh - 8;   // open upward near screen bottom
  menu.style.top = Math.max(12, top) + 'px';
  menu.style.left = Math.max(12, left) + 'px';
}
function hideMenu() { menu.style.display = 'none'; }
$('#navAvatar').onclick = e => { e.stopPropagation(); menu.style.display === 'block' ? hideMenu() : showMenu(e.currentTarget); };
$('#navWho').onclick = e => { e.stopPropagation(); showMenu($('#navAvatar')); };
document.addEventListener('click', e => { if (!e.target.closest('#avatarMenu') && !e.target.closest('#navAvatar') && !e.target.closest('#navWho')) hideMenu(); });

$('#miSettings').onclick = () => {
  hideMenu();
  openModal(`<div class="prof-head"><div style="font-size:30px">⚙️</div><div><b style="font-size:19px;color:var(--heading)">Settings</b>
    <div class="meta">Account preferences</div></div></div>
    <div class="sec-title" style="margin-top:8px">Appearance</div>
    <p class="meta" style="margin-bottom:12px">Theme applies to the whole site instantly and is remembered on this device.</p>
    <button class="btn btn-ghost" onclick="toggleTheme()">Switch light / dark theme</button>
    <div class="sec-title">Account</div>
    <p class="meta">Signed in as <b style="color:var(--heading)">${esc(ME.email)}</b>${ME.email.endsWith('@demo.io') ? ' — a demo account. Create a real account from the login screen to keep your data separate.' : ''}</p>
    <div class="sec-title">Security</div>
    <p class="meta">Use “Forgot your password?” on the login screen to change your password. Logging out ends your session on the server.</p>`);
};

/* ---------------- NAVIGATION ---------------- */
document.addEventListener('click', e => {
  const navEl = e.target.closest('[data-nav]');
  if (navEl) {
    e.preventDefault(); hideMenu();
    nav(navEl.dataset.nav, navEl.dataset.anchor);
  }
});
function nav(page, anchor) {
  $$('main [id^="page"]').forEach(m => m.style.display = 'none');
  const el = $('#page' + page[0].toUpperCase() + page.slice(1));
  if (el) el.style.display = 'block';
  $$('#sideNav a').forEach(a => a.classList.toggle('on', a.dataset.nav === page));
  history.replaceState(null, '', '#' + page);
  window.scrollTo(0, 0);
  const jobs = {
    home: loadHome, explore: loadExplore, feed: loadFeed, requests: loadRequests,
    chats: openMessaging, dashboard: loadDashboard, profile: loadProfile, admin: loadAdmin
  };
  if (jobs[page]) Promise.resolve(jobs[page]()).catch(err => toast(err.message, true));
  if (page === 'profile' && anchor) {
    setTimeout(() => { const t = $('#' + anchor + 'Title'); if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 250);
  }
  if (page === 'feed' && anchor === 'mine') {
    setTimeout(() => { $('#myProjectsTitle').scrollIntoView({ behavior: 'smooth' }); }, 250);
  }
}

/* ---------------- BADGE POLLING (unread msgs, pending requests) ---------------- */
function startPolling() {
  stopPolling();
  refreshBadges();
  pollTimer = setInterval(refreshBadges, 8000);
  // also refresh the open conversation periodically (real records, live-ish)
  if (!chatTimer) chatTimer = setInterval(() => { if (chatWith) refreshConversation(true); }, 5000);
}
function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } }
async function refreshBadges() {
  if (!ME) return;
  try {
    const [p, c] = await Promise.all([api('/poll'), api('/chats')]);
    const rb = $('#reqBadge'), cb = $('#chatBadge');
    const pend = p.pending_requests || 0;
    rb.style.display = pend ? 'grid' : 'none'; rb.textContent = pend;
    const unread = (c.chats || []).reduce((s, x) => s + (x.unread || 0), 0);
    cb.style.display = unread ? 'grid' : 'none'; cb.textContent = unread;
  } catch {}
}

/* ---------------- HOME ---------------- */
async function loadHome() {
  const [m, f] = await Promise.all([api('/matches'), api('/feed')]);
  $('#homeMatches').innerHTML = m.matches.slice(0, 3).map(personCard).join('')
    || `<div class="empty"><div class="big">🌱</div><p>Add your skills to unlock matches.</p></div>`;
  $('#homeFeed').innerHTML = f.projects.slice(0, 3).map(projectCard).join('')
    || `<div class="empty"><div class="big">🛠️</div><p>No projects yet. Be the first to publish!</p></div>`;
}

/* ---------------- EXPLORE ---------------- */
async function loadExplore() {
  const q = $('#globalSearch').value.trim();
  const d = await api(`/explore?q=${encodeURIComponent(q)}&sort=${sortMode}`);
  $('#exploreGrid').innerHTML = d.users.map(personCard).join('');
  $('#exploreEmpty').style.display = d.users.length ? 'none' : 'block';
}
$$('#exploreChips button').forEach(b => b.onclick = () => {
  $$('#exploreChips button').forEach(x => x.classList.remove('on'));
  b.classList.add('on'); sortMode = b.dataset.sort; loadExplore();
});

function personCard(u) {
  const m = u.match || { label: 'Possible' };
  const cls = m.label === 'Great match' ? 'match-great' : m.label === 'Good match' ? 'match-good' : 'match-possible';
  const stars = u.stats.rating ? `★ ${u.stats.rating}` : 'New';
  return `<div class="card hoverable">
    <div class="person-top">${avatar(u.name, u.avatar_color, 'lg')}
      <div style="flex:1;min-width:0">
        <div class="name-row"><b>${esc(u.name)}</b>${u.is_verified ? '<span class="verified" title="Verified">✔️</span>' : ''}</div>
        <div class="meta">${esc(u.city || 'Anywhere')} · ${stars} · ${u.stats.swaps_completed} swaps</div>
      </div>
      <span class="match-tag ${cls}">${m.label}</span>
    </div>
    <div class="sk"><span class="lbl">Offers</span><span style="flex:1">${u.skills.offers.map(s => `<span class="chip">${esc(s.name)}</span>`).join('') || '<span class="meta">—</span>'}</span></div>
    <div class="sk"><span class="lbl">Wants</span><span style="flex:1">${u.skills.wants.map(s => `<span class="chip chip-want">${esc(s.name)}</span>`).join('') || '<span class="meta">—</span>'}</span></div>
    <div class="card-actions">
      <button class="btn btn-ghost btn-sm" data-profile="${u.id}">View profile</button>
      <button class="btn btn-primary btn-sm" data-profile="${u.id}" data-request="1">Request swap</button>
    </div>
  </div>`;
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-profile]');
  if (b) openProfile(Number(b.dataset.profile), b.dataset.request === '1');
});

/* ---------------- SEARCH + AUTOCOMPLETE ---------------- */
let sTimer;
$('#globalSearch').addEventListener('input', e => {
  clearTimeout(sTimer);
  const q = e.target.value.trim();
  if (q.length < 2) { $('#suggestBox').style.display = 'none'; return; }
  sTimer = setTimeout(async () => {
    try {
      const d = await api('/suggest?q=' + encodeURIComponent(q));
      const box = $('#suggestBox');
      box.innerHTML = d.suggestions.map(s => `<button data-skill="${esc(s)}">🔍 ${esc(s)}</button>`).join('');
      box.style.display = d.suggestions.length ? 'block' : 'none';
    } catch {}
  }, 250);
});
$('#globalSearch').addEventListener('keydown', e => { if (e.key === 'Enter') { $('#suggestBox').style.display = 'none'; nav('explore'); } });
document.addEventListener('click', e => {
  const sb = e.target.closest('#suggestBox button');
  if (sb) { $('#globalSearch').value = sb.dataset.skill; $('#suggestBox').style.display = 'none'; nav('explore'); }
  if (!e.target.closest('.side-search')) $('#suggestBox').style.display = 'none';
});

/* ---------------- MODAL HELPERS ---------------- */
function openModal(html) {
  const w = document.createElement('div');
  w.className = 'modal-bg';
  w.innerHTML = `<div class="modal"><button class="close" onclick="this.closest('.modal-bg').remove()">✕</button>${html}</div>`;
  document.body.appendChild(w);
  w.onclick = e => { if (e.target === w) w.remove(); };
  return w;
}

/* ---------------- PROFILE MODAL ---------------- */
async function openProfile(id, wantRequest = false) {
  const d = await api('/users/' + id);
  const u = d.user;
  const w = openModal(`
    <div class="prof-head">${avatar(u.name, u.avatar_color, 'lg')}
      <div style="flex:1">
        <div class="name-row" style="font-size:19px"><b>${esc(u.name)}</b>${u.is_verified ? '<span class="verified">✔️ Verified</span>' : ''}
          <span class="meta" style="display:inline-flex;align-items:center;gap:5px"><span class="online-dot ${d.is_online ? 'on' : ''}"></span>${d.is_online ? 'Online' : 'Offline'}</span></div>
        <div class="meta">${esc(u.city || 'Anywhere')} · ⭐ ${u.stats.rating || 'New'} (${u.stats.reviews}) · ${u.stats.swaps_completed} swaps · ${u.stats.followers} followers</div>
      </div>
      <button class="btn btn-ghost btn-sm" id="btnFollow">${d.is_following ? 'Following ✓' : '+ Follow'}</button>
    </div>
    <p style="font-size:14px;margin-bottom:6px">${esc(u.bio || 'No bio yet.')}</p>
    <div class="sec-title">Offers to teach</div>
    <div class="sk">${u.skills.offers.map(s => `<span class="chip">${esc(s.name)} · ${s.level}</span>`).join('') || '<span class="meta">None yet</span>'}</div>
    <div class="sec-title">Wants to learn</div>
    <div class="sk">${u.skills.wants.map(s => `<span class="chip chip-want">${esc(s.name)} · ${s.level}</span>`).join('') || '<span class="meta">None yet</span>'}</div>
    <div class="sec-title">Projects (${d.projects.length})</div>
    ${d.projects.map(p => `<div class="card" style="margin-bottom:10px;padding:13px"><b>${esc(p.title)}</b>
      <div class="tool-tags">${(p.tools || '').split(',').filter(t => t.trim()).map(t => `<span>${esc(t.trim())}</span>`).join('')}</div>
      ${p.github_url ? `<a href="${esc(p.github_url)}" target="_blank" rel="noopener" style="font-size:13px">🔗 GitHub repo</a>` : ''}</div>`).join('') || '<p class="meta">No projects yet.</p>'}
    <div class="sec-title">Reviews</div>
    ${d.reviews.map(r => `<div class="review-row"><span class="stars">${'★'.repeat(r.rating)}${'☆'.repeat(5 - r.rating)}</span><br>${esc(r.comment)} <span class="meta">— ${esc(r.reviewer_name)}</span></div>`).join('') || '<p class="meta">No reviews yet.</p>'}
    <div class="card-actions">
      <button class="btn btn-ghost" id="btnMsg">💬 Message</button>
      <button class="btn btn-primary" id="btnReq">🤝 Request swap</button>
    </div>`);
  w.querySelector('#btnFollow').onclick = async () => {
    try {
      const r = await api(`/users/${id}/follow`, { method: 'POST' });
      w.querySelector('#btnFollow').textContent = r.following ? 'Following ✓' : '+ Follow';
      toast(r.following ? 'Now following ' + u.name : 'Unfollowed');
    } catch (e) { toast(e.message, true); }
  };
  w.querySelector('#btnReq').onclick = () => sendRequest(w, u);
  w.querySelector('#btnMsg').onclick = async () => {
    w.remove();
    try { await api(`/chats/${id}/messages`, { method: 'POST', body: { body: `Hi ${u.name.split(' ')[0]}! I'd like to connect. 🤝` } }); } catch {}
    nav('chats');
    setTimeout(() => openConversation(id), 350);
  };
  if (wantRequest) setTimeout(() => sendRequest(w, u), 100);
}

async function sendRequest(w, u) {
  const message = prompt(`Message to ${u.name} — what do you want to learn from them, and what can you teach back?`);
  if (message === null) return;
  try {
    await api('/requests', { method: 'POST', body: { to_user_id: u.id, message: message.trim() } });
    toast('🤝 Request sent to ' + u.name + '!');
    w.remove();
  } catch (e) { toast(e.message, true); }
}

/* ---------------- SHOWCASE ---------------- */
async function loadFeed() {
  const d = await api('/feed');
  $('#feedGrid').innerHTML = d.projects.map(projectCard).join('')
    || '<div class="empty"><div class="big">🛠️</div><p>No projects yet. Publish the first one above!</p></div>';
}
function projectCard(p) {
  return `<div class="card hoverable" id="proj-${p.id}">
    <div class="post-head">${avatar(p.author_name, p.author_color)}
      <div style="flex:1"><b>${esc(p.author_name)}</b><div class="meta">${new Date(p.created_at + 'Z').toLocaleDateString()}</div></div>
    </div>
    <b style="font-size:16px;color:var(--heading)">${esc(p.title)}</b>
    <p style="font-size:14px;margin-top:6px">${esc(p.description)}</p>
    <div class="tool-tags">${(p.tools || '').split(',').filter(t => t.trim()).map(t => `<span>🛠️ ${esc(t.trim())}</span>`).join('')}</div>
    ${p.github_url ? `<a href="${esc(p.github_url)}" target="_blank" rel="noopener" style="font-size:13.5px">🔗 GitHub repo</a>
      ${p.demo_url ? ` · <a href="${esc(p.demo_url)}" target="_blank" rel="noopener" style="font-size:13.5px">▶ Live demo</a>` : ''}` : ''}
    <div class="post-stats">
      <button class="${p.liked_by_me ? 'liked' : ''}" data-like="${p.id}">${p.liked_by_me ? '❤️' : '🤍'} <span id="likes-${p.id}">${p.likes}</span></button>
      <button data-comments="${p.id}">💬 ${p.comments_count} comments</button>
    </div>
    <div id="comments-${p.id}" style="display:none"></div>
  </div>`;
}
$('#btnPostProject').onclick = async () => {
  try {
    await api('/projects', {
      method: 'POST', body: {
        title: $('#postTitle').value, description: $('#postDesc').value,
        tools: $('#postTools').value, github_url: $('#postGithub').value
      }
    });
    $('#postTitle').value = $('#postDesc').value = $('#postTools').value = $('#postGithub').value = '';
    toast('🚀 Project published!'); loadFeed();
  } catch (e) { toast(e.message, true); }
};
document.addEventListener('click', async e => {
  const likeBtn = e.target.closest('[data-like]');
  if (likeBtn) {
    const id = likeBtn.dataset.like;
    try {
      const r = await api(`/projects/${id}/like`, { method: 'POST' });
      likeBtn.classList.toggle('liked', r.liked);
      likeBtn.firstChild.textContent = r.liked ? '❤️ ' : '🤍 ';
      document.getElementById('likes-' + id).textContent = r.likes;
    } catch (err) { toast(err.message, true); }
  }
  const cBtn = e.target.closest('[data-comments]');
  if (cBtn) toggleComments(Number(cBtn.dataset.comments));
});
async function toggleComments(id) {
  const box = document.getElementById('comments-' + id);
  if (box.style.display === 'block') { box.style.display = 'none'; return; }
  box.style.display = 'block';
  const d = await api(`/projects/${id}/comments`);
  renderComments(box, id, d.comments);
}
function renderComments(box, id, comments) {
  box.innerHTML = comments.map(c => `<div class="comment-row">${avatar(c.author_name, c.author_color)}<div class="bubble"><b>${esc(c.author_name)}</b><br>${esc(c.body)}</div></div>`).join('')
    + `<div style="display:flex;gap:8px;margin-top:10px"><input class="input" placeholder="Write a comment…" id="cmt-${id}"><button class="btn btn-primary btn-sm" data-sendcmt="${id}">Send</button></div>`;
}
document.addEventListener('click', async e => {
  const s = e.target.closest('[data-sendcmt]');
  if (!s) return;
  const id = s.dataset.sendcmt, input = document.getElementById('cmt-' + id);
  try {
    await api(`/projects/${id}/comments`, { method: 'POST', body: { body: input.value } });
    const d = await api(`/projects/${id}/comments`);
    renderComments(document.getElementById('comments-' + id), id, d.comments);
  } catch (err) { toast(err.message, true); }
});

/* ---------------- REQUESTS ---------------- */
let reqTab = 'incoming';
$$('#pageRequests .tabs button').forEach(b => b.onclick = () => {
  $$('#pageRequests .tabs button').forEach(x => x.classList.remove('on'));
  b.classList.add('on'); reqTab = b.dataset.rtab; loadRequests();
});
async function loadRequests() {
  const d = await api('/requests');
  const rows = reqTab === 'incoming' ? d.incoming : d.outgoing;
  const c = $('#requestsCard');
  if (!rows.length) { c.innerHTML = '<div class="empty"><div class="big">📮</div><p>No ' + reqTab + ' requests yet. Find a match in Explore!</p></div>'; return; }
  c.innerHTML = rows.map(r => {
    const other = reqTab === 'incoming' ? { name: r.from_name, color: r.from_color, id: r.from_user_id } : { name: r.to_name, color: r.to_color, id: r.to_user_id };
    let actions = '';
    if (reqTab === 'incoming' && r.status === 'pending')
      actions = `<button class="btn btn-primary btn-sm" data-req="${r.id}" data-act="accept">Accept</button><button class="btn btn-danger btn-sm" data-req="${r.id}" data-act="decline">Decline</button>`;
    if (reqTab === 'outgoing' && r.status === 'pending')
      actions = `<button class="btn btn-danger btn-sm" data-req="${r.id}" data-act="cancel">Cancel</button>`;
    if (r.status === 'accepted')
      actions = `<button class="btn btn-ghost btn-sm" data-chat="${other.id}" data-name="${esc(other.name)}">💬 Open chat</button><button class="btn btn-ghost btn-sm" data-req="${r.id}" data-act="complete">Mark completed</button>`;
    if (r.status === 'completed')
      actions = `<button class="btn btn-ghost btn-sm" data-review="${r.id}">⭐ Leave review</button>`;
    return `<div class="req-row">${avatar(other.name, other.color)}
      <div style="flex:1;min-width:200px"><b>${esc(other.name)}</b>
      ${r.message ? `<div class="meta" style="margin:4px 0">"${esc(r.message)}"</div>` : ''}
      <span class="badge badge-${r.status}">${r.status}</span> <span class="meta">${new Date(r.created_at + 'Z').toLocaleDateString()}</span></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">${actions}</div></div>`;
  }).join('');
  $$('#requestsCard [data-req]').forEach(b => b.onclick = () => reqAction(Number(b.dataset.req), b.dataset.act));
  $$('#requestsCard [data-chat]').forEach(b => b.onclick = () => { nav('chats'); setTimeout(() => openConversation(Number(b.dataset.chat)), 350); });
  $$('#requestsCard [data-review]').forEach(b => b.onclick = () => leaveReview(Number(b.dataset.review)));
}
async function reqAction(id, action) {
  try {
    await api(`/requests/${id}/${action}`, { method: 'POST' });
    const msgs = { accept: 'Request accepted ✓', decline: 'Request declined', complete: 'Swap marked completed 🎉', cancel: 'Request cancelled' };
    toast(msgs[action] || 'Done');
    loadRequests(); refreshBadges();
  } catch (e) { toast(e.message, true); }
}
async function leaveReview(requestId) {
  const rating = Number(prompt('Rating 1-5 stars?'));
  if (!rating) return;
  const comment = prompt('Short review:') || '';
  try {
    await api('/reviews', { method: 'POST', body: { request_id: requestId, rating, comment } });
    toast('⭐ Review posted — thank you!'); loadRequests();
  } catch (e) { toast(e.message, true); }
}

/* ---------------- MESSAGING (real DB records) ---------------- */
async function openMessaging() {
  await renderConvList();
  refreshBadges();
}
$('#convSearch').addEventListener('input', e => { convFilter = e.target.value.toLowerCase(); renderConvList(); });

async function renderConvList() {
  const d = await api('/chats');
  const items = d.chats.filter(c => !convFilter || c.name.toLowerCase().includes(convFilter));
  $('#convItems').innerHTML = items.map(c => `
    <div class="conv-item ${chatWith === c.id ? 'on' : ''}" data-conv="${c.id}">
      ${avatar(c.name, c.avatar_color)}
      <div class="cwrap">
        <div class="crow"><b>${esc(c.name)}</b><span class="ctime">${c.last_at ? fmtTime(c.last_at) : ''}</span></div>
        <div class="prev"><span class="online-dot ${c.is_online ? 'on' : ''}"></span>${esc(c.last_message || '')}</div>
      </div>
      ${c.unread ? `<span class="unread-pill">${c.unread}</span>` : ''}
    </div>`).join('') || '<div class="empty" style="padding:30px 14px"><div class="big">💬</div><p style="font-size:13px">No conversations yet.<br>Message someone from their profile!</p></div>';
  $$('#convItems [data-conv]').forEach(el => el.onclick = () => openConversation(Number(el.dataset.conv)));
}

function fmtTime(ts) {
  const d = new Date(ts.replace(' ', 'T') + 'Z');
  const today = new Date();
  if (d.toDateString() === today.toDateString()) return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}
function fmtDay(ts) {
  const d = new Date(ts.replace(' ', 'T') + 'Z'), today = new Date(), yest = new Date(Date.now() - 864e5);
  if (d.toDateString() === today.toDateString()) return 'Today';
  if (d.toDateString() === yest.toDateString()) return 'Yesterday';
  return d.toLocaleDateString([], { weekday: 'long', month: 'short', day: 'numeric' });
}

let lastMsgId = 0;
let chatUserName = '', chatUserColor = '#8B7CFF';
async function openConversation(uid) {
  const d = await api(`/chats/${uid}`);
  chatWith = uid;
  lastMsgId = 0;
  chatUserName = d.user.name;
  chatUserColor = d.user.avatar_color;
  $('#chatWindow').innerHTML = `
    <div class="chat-head">${avatar(d.user.name, d.user.avatar_color)}
      <div style="flex:1"><b>${esc(d.user.name)}</b>
        <div class="status" style="display:flex;align-items:center;gap:6px"><span class="online-dot ${d.is_online ? 'on' : ''}"></span>${d.is_online ? 'Online now' : 'Offline'}${d.user.city ? ' · ' + esc(d.user.city) : ''}</div>
      </div>
      <button class="btn btn-ghost btn-sm" data-profile="${uid}">View profile</button>
    </div>
    <div class="chat-msgs" id="chatMsgs"></div>
    <div class="chat-inputbar">
      <input class="input" id="dmInput" placeholder="Message ${esc(d.user.name.split(' ')[0])}…" autocomplete="off">
      <button class="send-btn" id="dmSend" title="Send">➤</button>
    </div>`;
  appendMessages(d.messages, true);
  $('#dmSend').onclick = sendDm;
  $('#dmInput').onkeydown = e => { if (e.key === 'Enter') sendDm(); };
  $('#dmInput').focus();
  renderConvList();
  refreshBadges();
}
function msgRow(m, showAvatarName, color) {
  const mine = m.sender_id === ME.id;
  return `<div class="msgrow ${mine ? 'me' : 'them'}" data-mid="${m.id}">
    ${mine ? '' : avatar(showAvatarName, color)}
    <div class="msg">${esc(m.body)}<span class="t">${new Date(m.created_at.replace(' ', 'T') + 'Z').toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span></div>
  </div>`;
}
function appendMessages(messages, initial) {
  const box = $('#chatMsgs');
  if (!box) return;
  let html = '', lastDay = '', lastSender = null;
  for (const m of messages) {
    if (m.id <= lastMsgId) continue;
    const day = fmtDay(m.created_at);
    if (day !== lastDay) { html += `<div class="day-sep"><span>${day}</span></div>`; lastDay = day; lastSender = null; }
    html += msgRow(m, chatUserName, chatUserColor);
    lastMsgId = m.id;
  }
  if (html) {
    box.insertAdjacentHTML('beforeend', html);
    box.scrollTop = box.scrollHeight;
  }
}
async function refreshConversation(silent) {
  if (!chatWith || !ME) return;
  try {
    const d = await api(`/chats/${chatWith}?after=${lastMsgId}`);
    if (d.messages && d.messages.length) appendMessages(d.messages);
    if (d.messages && d.messages.length) { renderConvList(); refreshBadges(); }
  } catch {}
}
async function sendDm() {
  const input = $('#dmInput');
  const body = input.value.trim();
  if (!body || !chatWith) return;
  input.value = '';
  try {
    const r = await api(`/chats/${chatWith}/messages`, { method: 'POST', body: { body } });
    appendMessages([r.message]);
    renderConvList();
  } catch (e) { toast(e.message, true); }
}

/* ---------------- DASHBOARD ---------------- */
async function loadDashboard() {
  const [s, m] = await Promise.all([api('/stats'), api('/matches')]);
  $('#statRow').innerHTML = [
    ['Completed swaps', s.completed], ['Pending requests', s.pending],
    ['Followers', s.followers], ['Following', s.following],
    ['My projects', s.projects], ['My rating', s.rating ? '⭐ ' + s.rating : '—']
  ].map(([l, n]) => `<div class="stat"><div class="n">${n}</div><div class="l">${l}</div></div>`).join('');
  $('#dashMatches').innerHTML = m.matches.map(personCard).join('')
    || '<div class="empty"><div class="big">🧩</div><p>No complementary matches yet — they appear as members add skills.</p></div>';
}

/* ---------------- MY PROFILE ---------------- */
async function loadProfile() {
  const d = await api('/auth/me');
  const u = d.user;
  $('#pfName').value = u.name; $('#pfCity').value = u.city || ''; $('#pfBio').value = u.bio || '';
  skillsDraft = [
    ...u.skills.offers.map(s => ({ kind: 'offer', name: s.name, level: s.level })),
    ...u.skills.wants.map(s => ({ kind: 'want', name: s.name, level: s.level }))
  ];
  renderSkills();
}
function renderSkills() {
  const row = (s, i) => `<div class="skl-row">
      <input class="input" value="${esc(s.name)}" oninput="skillsDraft[${i}].name=this.value" placeholder="e.g. Python Programming">
      <select class="input" onchange="skillsDraft[${i}].level=this.value">
        ${['beginner', 'intermediate', 'advanced'].map(l => `<option ${s.level === l ? 'selected' : ''}>${l}</option>`).join('')}
      </select>
      <button class="btn btn-danger btn-sm" onclick="skillsDraft.splice(${i},1);renderSkills()">✕</button>
    </div>`;
  $('#offerEditor').innerHTML = skillsDraft.map((s, i) => ({ s, i })).filter(x => x.s.kind === 'offer').map(row).join('')
    || '<p class="meta" style="margin-bottom:10px">No teaching skills yet — add one!</p>';
  $('#wantEditor').innerHTML = skillsDraft.map((s, i) => ({ s, i })).filter(x => x.s.kind === 'want').map(row).join('')
    || '<p class="meta" style="margin-bottom:10px">No learning interests yet — add one!</p>';
}
$('#btnAddOffer').onclick = () => { skillsDraft.push({ kind: 'offer', name: '', level: 'intermediate' }); renderSkills(); };
$('#btnAddWant').onclick = () => { skillsDraft.push({ kind: 'want', name: '', level: 'beginner' }); renderSkills(); };
$('#btnSaveSkills').onclick = async () => {
  try {
    await api('/auth/profile', { method: 'PUT', body: { skills: skillsDraft.filter(s => s.name.trim()) } });
    toast('✅ Skills saved — matches updated!'); loadProfile();
  } catch (e) { toast(e.message, true); }
};
$('#btnSaveProfile').onclick = async () => {
  try {
    const d = await api('/auth/profile', { method: 'PUT', body: { name: $('#pfName').value, city: $('#pfCity').value, bio: $('#pfBio').value } });
    ME = d.user;
    $('#navAvatar').textContent = ME.name[0].toUpperCase();
    $('#navAvatar').style.background = ME.avatar_color;
    $('#menuName').textContent = ME.name; $('#menuName2').textContent = ME.name;
    toast('✅ Profile saved!');
  } catch (e) { toast(e.message, true); }
};

/* ---------------- ADMIN (server-authorised; the API returns 403 to normal users) ---------------- */
async function loadAdmin() {
  if (!ME.is_admin && ME.role !== 'admin') { nav('home'); toast('Admin access only', true); return; }
  const d = await api('/admin/summary');
  const o = d.overview;
  const kpi = (label, n, hint) => `<div class="stat"><div class="n">${n}</div><div class="l">${label}${hint ? ' · ' + hint : ''}</div></div>`;
  $('#adminStats').innerHTML = [
    kpi('Registered users', o.users_total, o.users_7d + ' in 7d'),
    kpi('Online now', o.online_now, 'last ' + Math.round(o.online_window_seconds / 60) + ' min'),
    kpi('Active today', o.active_today),
    kpi('Admins', o.admins, o.banned + ' banned'),
    kpi('Swap requests', o.requests_total),
    kpi('Pending', o.requests_pending, o.requests_accepted + ' accepted'),
    kpi('Declined', o.requests_declined),
    kpi('Completed', o.requests_completed),
    kpi('Projects', o.projects),
    kpi('Messages', o.messages),
    kpi('Logins today', o.logins_today),
    kpi('Failed logins 7d', o.logins_failed_7d)
  ].join('');

  $('#adminRecent').innerHTML = `<tr><th>User</th><th>Email</th><th>Joined (UTC)</th></tr>` +
    (d.recent_users.map(x => `<tr><td><b>${esc(x.name)}</b>${x.is_admin ? ' <span class="badge badge-completed">admin</span>' : ''}</td>
       <td>${esc(x.email)}</td><td>${esc(x.created_at)}</td></tr>`).join('') || '<tr><td>No users yet</td></tr>');

  $('#adminLogins').innerHTML = `<tr><th>Time (UTC)</th><th>User</th><th>Event</th><th>Result</th></tr>` +
    (d.login_history.map(h => `<tr><td>${esc(h.created_at)}</td><td>${esc(h.user_name || h.email)}</td>
       <td>${esc(h.event)}</td><td><span class="badge ${h.success ? 'badge-completed' : 'badge-declined'}">${h.success ? 'ok' : 'failed'}</span></td></tr>`).join('')
      || '<tr><td colspan="4">No events yet</td></tr>');

  $('#adminUsers').innerHTML = `<tr><th>Member</th><th>Email</th><th>City</th><th>Role</th><th>Skills</th><th>Projects</th><th>Logins</th><th>Joined</th><th>Actions</th></tr>` +
    d.users.map(x => `<tr>
      <td><b>${esc(x.name)}</b>${x.banned ? ' <span class="badge badge-declined">banned</span>' : ''}${x.is_admin ? ' <span class="badge badge-completed">admin</span>' : ''}${x.online ? ' <span class="badge badge-accepted">online</span>' : ''}</td>
      <td>${esc(x.email)}</td><td>${esc(x.city || '—')}</td><td>${esc(x.role)}</td>
      <td>${x.offers} / ${x.wants}</td><td>${x.projects}</td><td>${x.logins}</td>
      <td>${esc(x.created_at)}</td>
      <td style="display:flex;gap:6px;flex-wrap:wrap">
        <button class="btn btn-ghost btn-sm" data-verify="${x.id}">Verify</button>
        ${x.is_admin ? '' : `<button class="btn ${x.banned ? 'btn-ghost' : 'btn-danger'} btn-sm" data-ban="${x.id}">${x.banned ? 'Unban' : 'Ban'}</button>`}
      </td></tr>`).join('');

  const p = await api('/admin/projects');
  $('#adminProjects').innerHTML = `<tr><th>Project</th><th>By</th><th>Tools</th><th>GitHub</th><th>Actions</th></tr>` +
    p.projects.map(x => `<tr><td><b>${esc(x.title)}</b></td><td>${esc(x.author_name)}</td><td>${esc(x.tools || '—')}</td>
      <td>${x.github_url ? `<a href="${esc(x.github_url)}" target="_blank" rel="noopener">link</a>` : '—'}</td>
      <td><button class="btn btn-danger btn-sm" data-delproj="${x.id}">Delete</button></td></tr>`).join('');

  $$('#adminUsers [data-ban]').forEach(b => b.onclick = async () => {
    try { const r = await api(`/admin/users/${b.dataset.ban}/ban`, { method: 'POST' }); toast(r.banned ? 'User banned' : 'User unbanned'); loadAdmin(); }
    catch (e) { toast(e.message, true); }
  });
  $$('#adminUsers [data-verify]').forEach(b => b.onclick = async () => {
    try { await api(`/admin/users/${b.dataset.verify}/verify`, { method: 'POST' }); toast('Verification toggled'); loadAdmin(); }
    catch (e) { toast(e.message, true); }
  });
  $$('#adminProjects [data-delproj]').forEach(b => b.onclick = async () => {
    try { await api(`/admin/projects/${b.dataset.delproj}`, { method: 'DELETE' }); toast('Project deleted'); loadAdmin(); }
    catch (e) { toast(e.message, true); }
  });
}

/* ---------------- BOOT ---------------- */
initTheme();
(async function boot() {
  try {
    const d = await api('/auth/bootstrap');
    if (d.user) { enterApp(d.user); }
    else showAuth();
    const hash = location.hash.replace('#', '');
    if (d.user && ['home', 'explore', 'feed', 'requests', 'chats', 'dashboard', 'profile', 'admin'].includes(hash)) nav(hash);
  } catch { showAuth(); }
})();
