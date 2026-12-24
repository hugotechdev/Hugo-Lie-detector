'use strict';

const $ = id => document.getElementById(id);
let registrationOpened = false;
let auth = null,
  csrf = '',
  lang = localStorage.getItem('tia-language') || 'sw',
  screen = 'dashboard',
  selected = null,
  cases = [],
  activeChat = null,
  activeInterview = null,
  activeResult = null,
  activeCustomer = null,
  preferredFocus = 'all',
  renderVersion = 0,
  recorder = null,
  stream = null,
  recorded = null;
const L = (en, sw) => (lang === 'sw' ? sw : en);
const WEB_VERSION = '5.3.0';
let webUpdateVersion = null,
  versionCheckRunning = false;
function newerWebVersion(next, current) {
  const valid = v => typeof v === 'string' && /^\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(v);
  if (!valid(next) || !valid(current)) return false;
  const a = next.split('.').map(Number),
    b = current.split('.').map(Number);
  for (let i = 0; i < 3; i++) {
    if (a[i] !== b[i]) return a[i] > b[i];
  }
  return false;
}
function refreshUpdateNotice() {
  const banner = $('webUpdate');
  if (!banner) return;
  banner.hidden = !webUpdateVersion;
  if (!webUpdateVersion) return;
  $('webUpdateText').textContent = L('New update available', 'Sasisho jipya linapatikana');
  $('webUpdateReload').textContent = L('Refresh', 'Sasisha');
}
async function checkWebUpdate() {
  if (versionCheckRunning) return;
  versionCheckRunning = true;
  try {
    const response = await fetch('/health', {
      cache: 'no-store',
      credentials: 'same-origin'
    });
    if (!response.ok) return;
    const data = await response.json();
    if (data.status !== 'ok') return;
    webUpdateVersion = newerWebVersion(data.version, WEB_VERSION) ? data.version : null;
    refreshUpdateNotice();
  } catch (_) {
    /* offline: preserve current notice */
  } finally {
    versionCheckRunning = false;
  }
}
function applyWebUpdate() {
  if (stream || liveSession || recorded || studioActive?.hasUnsaved()) {
    toast(L('Save or finish your recording first.', 'Maliza au hifadhi rekodi kwanza.'), true);
    return;
  }
  if (
    confirm(
      L(
        'Refresh to the new version? Save any unsaved work first.',
        'Sasisha toleo? Hifadhi kazi ambayo haijahifadhiwa kwanza.'
      )
    )
  )
    window.location.reload();
}
const nav = [
  ['dashboard', '', 'Home', 'Mwanzo'],
  ['chat', '', 'AI Assistant', 'Msaidizi wa AI'],
  ['cases', '', 'My Cases', 'Kesi zangu'],
  ['interviews', '', 'Interviews', 'Mahojiano'],
  ['evidence', '', 'Evidence', 'Ushahidi'],
  ['analysis', '', 'AI Analysis', 'Akili ya AI'],
  ['reports', '', 'Reports', 'Ripoti'],
  ['knowledge', '', 'Knowledge Base', 'Maarifa'],
  ['account', '', 'Account', 'Akaunti'],
  ['admin', '', 'Administration', 'Usimamizi'],
  ['commercial', '', 'Customers', 'Wateja'],
  ['team', '', 'Organization', 'Taasisi']
];
const titleFor = v => {
  const n = nav.find(x => x[0] === v);
  return n ? L(n[2], n[3]) : v;
};
const el = (tag, cls, text) => {
  const x = document.createElement(tag);
  if (cls) x.className = cls;
  if (text !== undefined && text !== null) x.textContent = String(text);
  return x;
};
const add = (parent, ...children) => {
  for (const c of children.flat()) {
    if (c !== undefined && c !== null) parent.append(typeof c === 'string' ? document.createTextNode(c) : c);
  }
  return parent;
};
const h = (tag, text, cls) => el(tag, cls, text);
const box = (cls, ...items) => add(el('div', cls), ...items);
const p = (text, cls = '') => el('p', cls, text);
const tag = (text, cls = '') => el('span', 'tag ' + cls, text);
const muted = text => p(text, 'muted small');
const empty = text => p(text, 'empty');
const notice = (text, good = false) => el('div', 'notice' + (good ? ' good' : ''), text);
function btn(text, fn, cls = 'outline') {
  const b = el('button', cls, text);
  b.type = 'button';
  b.addEventListener('click', () => act(fn, b));
  return b;
}
function toast(text, bad = false) {
  const t = el('div', 'toast' + (bad ? ' error' : ''), text);
  $('notifications').append(t);
  setTimeout(() => t.remove(), 4800);
}
async function act(fn, b) {
  if (b) b.disabled = true;
  try {
    await fn();
  } catch (e) {
    toast(e.message || String(e), true);
  } finally {
    if (b) b.disabled = false;
  }
}
// Server messages meant for people carry "English / Kiswahili"; show the reader's half.
function oneLanguage(message) {
  const halves = String(message).split(' / ');
  return halves.length === 2 ? halves[lang === 'sw' ? 1 : 0] : message;
}
async function api(path, method = 'GET', body = undefined) {
  const headers = {
    'X-CSRF-Token': csrf
  };
  if (body !== undefined && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }
  const r = await fetch(path, {
    method,
    headers,
    body,
    credentials: 'same-origin'
  });
  if (r.status === 401 && path != '/api/auth/login') {
    showLogin();
    throw Error(L('Session expired', 'Muda wa kuingia umeisha'));
  }
  if (r.status === 204) return null;
  const out = await r.json().catch(() => ({
    detail: 'Invalid server response'
  }));
  if (!r.ok)
    throw Error(
      typeof out.detail === 'string'
        ? oneLanguage(out.detail)
        : Array.isArray(out.detail)
          ? out.detail.map(x => x.msg).join('; ')
          : 'Request failed'
    );
  return out;
}
function field(name, label, type = 'text', opts = {}) {
  const input = el(type === 'textarea' ? 'textarea' : type === 'select' ? 'select' : 'input');
  input.name = name;
  if (!['textarea', 'select'].includes(type)) input.type = type;
  if (opts.required) input.required = true;
  if (opts.value !== undefined) {
    if (type === 'checkbox') input.checked = opts.value;
    else input.value = opts.value;
  }
  if (opts.placeholder) input.placeholder = opts.placeholder;
  if (opts.max) input.maxLength = opts.max;
  if (opts.accept) input.accept = opts.accept;
  if (type === 'select') {
    for (const option of opts.options || []) {
      const o = el('option', '', Array.isArray(option) ? option[1] : option);
      o.value = Array.isArray(option) ? option[0] : option;
      input.append(o);
    }
    if (opts.value !== undefined) input.value = opts.value;
  }
  const lab = el('label', type === 'checkbox' ? 'check' : '');
  if (type === 'checkbox') add(lab, input, el('span', '', label));
  else add(lab, el('span', '', label), input);
  return lab;
}
function form(fields, label, handler) {
  const f = el('form', 'form');
  add(f, ...fields);
  const b = el('button', 'primary', label);
  b.type = 'submit';
  f.append(box('form-actions', b));
  f.addEventListener('submit', e => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(f));
    for (const i of f.querySelectorAll('input[type=checkbox]')) data[i.name] = i.checked;
    act(() => handler(data, f), b);
  });
  return f;
}
function modal(title, body) {
  $('dialogTitle').textContent = title;
  $('dialogBody').replaceChildren(body);
  if (!$('dialog').open) $('dialog').showModal();
}
function closeModal() {
  if ($('dialog').open) $('dialog').close();
  $('dialogBody').replaceChildren();
}
function heading(name, sub = '', actions = []) {
  return box('heading', box('stack-tight', h('h1', name), sub ? p(sub) : null), box('row', actions));
}
// Adjacent standalone controls belong together, rather than each occupying a grid row.
function groupPanelActions(items) {
  const out = [],
    pending = [];
  const flush = () => {
    if (pending.length) out.push(pending.length === 1 ? pending[0] : box('row action-row', ...pending));
    pending.length = 0;
  };
  for (const item of items.flat(Infinity)) {
    if (item == null) continue;
    const cls = String(item.className || '').split(/\s+/);
    if (
      String(item.tagName || '').toLowerCase() === 'button' &&
      cls.some(c => ['primary', 'outline', 'danger', 'text-button'].includes(c))
    )
      pending.push(item);
    else {
      flush();
      out.push(item);
    }
  }
  flush();
  return out;
}
function panel(name, ...items) {
  return box('panel', h('h2', name), ...groupPanelActions(items));
}
function metric(label, value) {
  // Words need more room than figures.
  return box('metric', h('span', label), h('strong', value, /^\D{6,}/.test(String(value)) ? 'as-words' : ''));
}
function listItem(title, sub = '', content = '', actions = [], icon = 'cases') {
  return box(
    'list-item',
    add(el('span', 'list-icon'), navGlyph(icon)),
    box('list-body', h('h3', title), content ? p(content) : null, sub ? h('small', sub) : null),
    actions.length ? box('row', actions) : null
  );
}
// Findings carry both languages and the exact words they rest on.
const say = (x, key) => (lang === 'sw' && x[key + '_sw']) || x[key];
const quoted = x =>
  x.quotes?.length
    ? box(
        'quotes',
        x.quotes.map(q => el('q', '', q))
      )
    : null;
function table(headers, rows) {
  const t = el('table');
  t.append(
    add(
      el('thead'),
      add(
        el('tr'),
        headers.map(x => h('th', x))
      )
    )
  );
  const body = el('tbody');
  for (const row of rows)
    body.append(
      add(
        el('tr'),
        row.map(x => add(el('td'), x instanceof Node ? x : String(x ?? '')))
      )
    );
  t.append(body);
  return box('table-wrap', t);
}
function selectCase() {
  const s = el('select', 'case-select');
  s.setAttribute('aria-label', L('Select case', 'Chagua kesi'));
  s.append(add(el('option'), L('Select case…', 'Chagua kesi…')));
  s.firstChild.value = '';
  for (const c of cases) {
    const o = el('option', '', c.title);
    o.value = c.id;
    s.append(o);
  }
  s.value = selected || '';
  s.onchange = () => {
    stopRecording();
    selected = s.value || null;
    activeResult = null;
    activeInterview = null;
    render();
  };
  return s;
}
function needCase() {
  return panel(
    L('Select a case', 'Chagua kesi'),
    empty(L('Choose an investigation or create a new one.', 'Chagua uchunguzi au anzisha kesi mpya.')),
    writeBtn(L('New case', 'Kesi mpya'), newCase, 'primary')
  );
}
function readonly() {
  return auth?.role === 'viewer';
}
function canReview() {
  return !readonly() || auth?.org_role === 'reviewer';
}
function reviewBtn(text, fn) {
  return canReview() ? btn(text, fn) : null;
}
function writeBtn(text, fn, cls = 'outline') {
  return readonly() ? null : btn(text, fn, cls);
}
function showLogin() {
  stopRecording();
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  auth = null;
  csrf = '';
  selected = null;
  activeResult = null;
  activeChat = null;
  activeInterview = null;
  cases = [];
  renderVersion++;
  $('login').hidden = false;
  $('workspace').hidden = true;
  $('view').replaceChildren();
  $('loginForm').reset();
  $('loginError').hidden = true;
  $('otpDetails').open = false;
  passwordVisibility(false);
  drawer(false);
  closeModal();
  translateLogin();
  if (!registrationOpened && ['?demo=1', '?register=1'].includes(window.location?.search)) {
    registrationOpened = true;
    setTimeout(accessRequest, 0);
  }
}
function passwordVisibility(show = false) {
  $('loginPassword').type = show ? 'text' : 'password';
  $('passwordToggle').textContent = show ? L('Hide', 'Ficha') : L('Show', 'Onyesha');
  $('passwordToggle').setAttribute('aria-pressed', String(show));
}
function translateLogin() {
  $('loginPublicLink').textContent = L('More info', 'Maelezo zaidi');
  $('loginDownload').textContent = L('Download app', 'Pakua app');
  $('registerLink').textContent = L('Request a demo', 'Omba demo');
  document.documentElement.lang = lang;
  $('loginHeading').textContent = L('Sign in', 'Ingia');
  $('userLabel').textContent = L('Username', 'Jina la mtumiaji');
  $('passLabel').textContent = L('Password', 'Nenosiri');
  $('otpSummary').textContent = L('Authenticator code (if enabled)', 'Namba ya uthibitishaji (ikiwa imewashwa)');
  $('otpLabel').textContent = L('6-digit authenticator code', 'Namba 6 za authenticator');
  $('signIn').textContent = L('Sign in', 'Ingia');
  $('loginLanguage').textContent = lang === 'sw' ? 'English' : 'Kiswahili';
  $('loginLanguage').setAttribute('aria-label', L('Switch to Kiswahili', 'Badili lugha kuwa English'));
  passwordVisibility($('loginPassword').type === 'text');
}
function drawer(open) {
  if (open) $('sidebar').classList.add('open');
  else $('sidebar').classList.remove('open');
  $('drawerScrim').hidden = !open;
  $('menu').setAttribute('aria-expanded', String(open));
  $('bottomMenu')?.setAttribute('aria-expanded', String(open));
}
function toggleDrawer() {
  drawer($('drawerScrim').hidden);
}
async function start() {
  auth = await api('/api/auth/me');
  csrf = auth.csrf;
  lang = auth.language || lang;
  localStorage.setItem('tia-language', lang);
  if (auth.terms_required) return termsGate();
  $('login').hidden = true;
  $('workspace').hidden = false;
  $('userName').textContent = auth.username;
  $('userAvatar').textContent = Array.from(auth.username.trim()).slice(0, 2).join('').toUpperCase();
  $('topUser').textContent = auth.username.toUpperCase();
  $('userRole').textContent = auth.org_role || auth.role;
  await refreshCases();
  screen = 'dashboard';
  render();
}
async function termsText() {
  const doc = new DOMParser().parseFromString(await (await fetch('/terms')).text(), 'text/html');
  return document.importNode(doc.querySelector('[data-terms="' + lang + '"]'), true);
}
async function termsGate() {
  const text = await termsText();
  text.hidden = false;
  text.className = 'terms-text';
  text.tabIndex = 0;
  modal(
    L('Terms of use', 'Masharti ya matumizi'),
    box(
      'stack',
      text,
      form(
        [
          field('agree', L('I have read and accept these terms', 'Nimesoma na nakubali masharti haya'), 'checkbox', {
            required: true
          })
        ],
        L('Accept and continue', 'Kubali na endelea'),
        async () => {
          await api('/api/auth/terms', 'POST', {
            version: auth.terms_version
          });
          auth.terms_required = false;
          closeModal();
          await start();
        }
      )
    )
  );
}
$('dialog').addEventListener('close', () => {
  // Closing without accepting signs the customer out.
  if (auth?.terms_required)
    api('/api/auth/logout', 'POST', {})
      .catch(() => {})
      .then(showLogin);
});
async function refreshCases() {
  cases = await api('/cases');
  if (selected && !cases.some(c => c.id === selected)) {
    selected = null;
    activeResult = null;
  }
}
function navButton(n, mobile = false) {
  const b = btn(
    '',
    () => {
      if (n[0] === 'commercial') activeCustomer = null;
      go(n[0], n[0] === 'cases');
    },
    mobile ? '' : 'nav-item'
  );
  add(b, navGlyph(n[0]), h('span', mobile && n[0] === 'cases' ? L('Cases', 'Kesi') : L(n[2], n[3])));
  if (screen === n[0]) b.classList.add('active');
  b.setAttribute('aria-current', screen === n[0] ? 'page' : 'false');
  return b;
}
function navigation() {
  const n = $('navigation');
  n.replaceChildren();
  n.append(h('div', L('Workspace', 'Sehemu ya kazi'), 'nav-group'));
  n.append(navButton(nav[0]));
  if (!readonly()) n.append(add(btn('', newCase, 'nav-item'), navGlyph('new'), h('span', L('New Case', 'Kesi mpya'))));
  for (const item of [nav[2], nav[3], nav[4], nav[5], nav[6], nav[7], nav[1]]) n.append(navButton(item));
  n.append(h('div', L('System', 'Mfumo'), 'nav-group'));
  n.append(navButton(nav[8]));
  if (auth.role === 'admin') n.append(navButton(nav[9]), navButton(nav[10]));
  if (auth.organization_id) n.append(navButton(nav[11]));
  n.append(
    add(
      btn(
        '',
        async () => {
          await api('/api/auth/logout', 'POST', {});
          showLogin();
        },
        'nav-item mobile-logout'
      ),
      navGlyph('logout'),
      h('span', L('Log out', 'Ondoka'))
    )
  );
  const menuButton = add(btn('', toggleDrawer), navGlyph('menu'), h('span', L('Menu', 'Menyu')));
  menuButton.id = 'bottomMenu';
  menuButton.setAttribute('aria-controls', 'sidebar');
  menuButton.setAttribute('aria-expanded', String(!$('drawerScrim').hidden));
  $('bottomNav').replaceChildren(...[nav[0], nav[3], nav[2], nav[6]].map(x => navButton(x, true)), menuButton);
  $('breadcrumb').textContent = screen === 'dashboard' ? 'HUGO Interview Intelligence' : titleFor(screen);
  $('logout').textContent = L('Log out', 'Ondoka');
  $('language').textContent = lang === 'sw' ? 'SW / EN' : 'EN / SW';
  document.documentElement.lang = lang;
}
function go(v, resetCase = false) {
  if (
    (stream || liveSession || recorded || studioActive?.hasUnsaved()) &&
    !confirm(
      L(
        'Leave this session? Live text may be lost. Unsent recordings stay on this device.',
        'Ondoka kwenye kipindi? Maandishi live yanaweza kupotea. Rekodi ambazo hazijatumwa zitabaki kwenye kifaa hiki.'
      )
    )
  )
    return;
  stopRecording();
  if (resetCase) {
    selected = null;
    activeInterview = null;
  }
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  screen = v;
  drawer(false);
  render();
  window.scrollTo(0, 0);
}
async function render() {
  if (!auth) return;
  if (studioActive?.hasUnsaved()) {
    toast(L('Finish and save the interview before changing screens.', 'Maliza na hifadhi mahojiano kwanza.'), true);
    return;
  }
  if (stream || liveSession || studioActive) stopRecording();
  const version = ++renderVersion;
  navigation();
  $('view').replaceChildren(empty(L('Loading…', 'Inapakia…')));
  try {
    const content = await views[screen]();
    if (version === renderVersion && auth)
      $('view').replaceChildren(...(Array.isArray(content) ? content : [content]).filter(Boolean));
  } catch (e) {
    if (version === renderVersion && auth) $('view').replaceChildren(notice(e.message));
  }
}
const docAccept = '.pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md';
const priorityOptions = () => [
  ['normal', L('Normal', 'Kawaida')],
  ['high', L('High', 'Muhimu')],
  ['urgent', L('Urgent', 'Haraka')]
];
async function newCase() {
  const fields = [
    field('title', L('Case title', 'Jina la kesi'), 'text', {
      required: true,
      max: 150
    }),
    field('priority', L('Priority', 'Kipaumbele'), 'select', {
      options: priorityOptions()
    }),
    field(
      'description',
      L('Case background (up to 100,000 characters)', 'Maelezo ya kesi (hadi herufi 100,000)'),
      'textarea',
      {
        max: 100000
      }
    ),
    field('objective', L('Investigation objective', 'Lengo la uchunguzi'), 'textarea', {
      max: 10000
    })
  ];
  if (auth.organization_id && auth.org_role === 'org_admin') {
    const w = await api('/api/workspace');
    const b = field('branch_id', L('Branch', 'Tawi'), 'select', {
      options: [['', L('Head office', 'Makao makuu')], ...w.branches.map(x => [x.id, x.name])]
    });
    const d = field('department_id', L('Department', 'Kitengo'), 'select', {
      options: [['', '—']]
    });
    const bs = b.querySelector('select'),
      ds = d.querySelector('select');
    bs.onchange = () => {
      ds.replaceChildren();
      for (const [id, name] of [
        ['', '—'],
        ...w.departments.filter(x => x.branch_id === bs.value).map(x => [x.id, x.name])
      ]) {
        const o = el('option', '', name);
        o.value = id;
        ds.append(o);
      }
    };
    fields.push(b, d);
  }
  const fInput = field(
    'documents',
    L('Supporting documents (optional, 20 MB each)', 'Nyaraka (hiari, MB 20 kila moja)'),
    'file',
    {
      accept: docAccept
    }
  );
  fInput.querySelector('input').multiple = true;
  fields.push(fInput);
  modal(
    L('New investigation', 'Uchunguzi mpya'),
    form(fields, L('Create case', 'Unda kesi'), async (data, f) => {
      const files = Array.from(f.elements.documents.files || []);
      delete data.documents;
      if (files.length > 10 || files.some(x => x.size > 20 * 1024 * 1024))
        throw Error(L('Up to 10 files, 20 MB each', 'Hadi faili 10, MB 20 kila moja'));
      const c = await api('/cases', 'POST', data);
      let failures = [];
      for (const file of files) {
        try {
          const fd = new FormData();
          fd.append('file', file);
          await api('/cases/' + c.id + '/evidence', 'POST', fd);
        } catch (e) {
          failures.push(file.name);
        }
      }
      await refreshCases();
      selected = c.id;
      activeResult = null;
      closeModal();
      go('cases');
      toast(
        failures.length
          ? L('Case created. Retry failed uploads in Evidence: ', 'Kesi imeundwa. Pakia tena faili: ') +
              failures.join(', ')
          : L('Case created', 'Kesi imeundwa'),
        failures.length > 0
      );
    })
  );
}
function glyph(kind) {
  const shapes = {
    audio: '<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11v1a7 7 0 0 0 14 0v-1M12 19v3m-4 0h8"/>',
    video: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
    case: '<path d="M3 7h7l2 3h9v10H3zM3 7V4h7l3 3h8v3"/>',
    upload: '<path d="M12 16V4m-5 5 5-5 5 5M4 15v5h16v-5"/>',
    report: '<path d="M5 3h10l4 4v14H5zM14 3v5h5M8 12h8m-8 4h8"/>',
    pause: '<path d="M8 5v14M16 5v14" stroke-width="3.4"/>',
    play: '<path d="M8 5v14l11-7z"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/>',
    mark: '<path d="M6 3h12v18l-6-5-6 5z"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8.5v.1"/>',
    next: '<path d="m9 5 7 7-7 7"/>',
    words: '<path d="M4 10v4m4-7v10m4-13v16m4-13v10m4-7v4"/>',
    ai: '<path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z"/>'
  };
  // Static authored icon markup; no user-supplied content.
  const x = el('span', 'focus-icon');
  x.innerHTML =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    shapes[kind] +
    '</svg>';
  return x;
}
function setButton(button, icon, text) {
  button.replaceChildren(glyph(icon), h('span', text));
}
function navGlyph(kind) {
  const map = {
    dashboard: '<path d="m3 10 9-7 9 7v10H3zM9 20v-7h6v7"/>',
    interviews: '<rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11v1a7 7 0 0 0 14 0v-1M12 19v3m-4 0h8"/>',
    cases: '<path d="M3 7h7l2 3h9v10H3zM3 7V4h7l3 3h8v3"/>',
    reports: '<path d="M5 3h10l4 4v14H5zM14 3v5h5M8 12h8m-8 4h8"/>',
    chat: '<path d="M4 4h16v13h-10l-6 4zM8 8h8m-8 4h6"/>',
    new: '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M12 8v8m-4-4h8"/>',
    evidence: '<path d="M4 6h16v14H4zM7 6V3h10v3M8 11h8m-8 4h5"/>',
    analysis: '<path d="M4 20V4m0 16h16M8 16l4-6 4 3 4-7"/>',
    knowledge: '<path d="M12 5c-3-2-6-2-9-1v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1zm0 0v15"/>',
    account: '<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
    admin: '<path d="M12 3 4 6v6c0 5 4 8 8 10 4-2 8-5 8-10V6zM9 12l2 2 4-4"/>',
    commercial: '<path d="M3 21V5l8-2v18M11 9h10v12H3M7 8v0m0 4v0m0 4v0m8-3v0m0 4v0"/>',
    team: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-1a6 6 0 0 1 12 0v1M16 5a3 3 0 0 1 0 6M18 14a6 6 0 0 1 3 5v1"/>',
    logout: '<path d="M10 4H4v16h6m4-12 4 4-4 4m-5-4h11"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>'
  };
  const x = el('span', 'nav-icon');
  x.innerHTML =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    (map[kind] || map.menu) +
    '</svg>';
  return x;
}
function quickInterview(mode = 'audio', fixedCase = null) {
  if (readonly()) return;
  const options = [
    ['', L('Create a new case', 'Unda kesi mpya')],
    ...cases.filter(c => c.state !== 'closed').map(c => [c.id, c.title])
  ];
  const caseField = field('case_id', L('Case', 'Kesi'), 'select', {
    options,
    value: fixedCase || ''
  });
  const title = field('title', L('Interview title', 'Jina la mahojiano'), 'text', {
    required: true,
    max: 150,
    placeholder: L('e.g. Missing stock', 'Mf. Bidhaa zilizopotea')
  });
  const f = form(
    [
      caseField,
      title,
      field('objective', L('What should be clarified?', 'Unataka kufahamu nini?'), 'textarea', {
        required: true,
        max: 2000,
        placeholder: L('Describe the purpose of the interview', 'Eleza lengo la mahojiano')
      }),
      field('interviewee', L('Who is being interviewed?', 'Nani anahojiwa?'), 'text', {
        required: true,
        max: 100,
        placeholder: L('Full name', 'Jina kamili')
      }),
      field(
        'interviewers',
        L('Interviewers (up to 3, separated by commas)', 'Wahojaji (hadi 3, tenganisha kwa koma)'),
        'text',
        {
          required: true,
          max: 300,
          value: auth.username
        }
      ),
      fold(
        L('Add context / evidence (optional)', 'Ongeza maelezo / ushahidi (hiari)'),
        field('context', L('Context / known evidence', 'Muktadha / ushahidi'), 'textarea', {
          max: 100000
        })
      ),
      field('mode', L('Recording mode', 'Aina ya rekodi'), 'select', {
        options: [
          ['audio', L('Audio', 'Sauti')],
          ['video', 'Video']
        ],
        value: mode
      })
    ],
    L('Continue to recording', 'Endelea kurekodi'),
    async data => {
      const names = data.interviewers
        .split(',')
        .map(x => x.trim())
        .filter(Boolean);
      if (names.length > 3) throw Error(L('Enter up to three interviewers.', 'Weka wahojaji wasiozidi watatu.'));
      const r = await api('/api/interviews/quick', 'POST', {
        ...data,
        interviewers: names,
        case_id: data.case_id || null
      });
      await refreshCases();
      selected = r.case_id;
      activeInterview = r.id;
      activeResult = null;
      closeModal();
      go('interviews');
    }
  );
  modal(mode === 'video' ? L('Video interview', 'Mahojiano ya video') : L('Audio interview', 'Mahojiano ya sauti'), f);
}
function launchTile(kind, en, sw, subEn, subSw, fn, cls = '') {
  return add(
    btn('', fn, 'launch-tile ' + cls),
    glyph(kind),
    box('launch-copy', h('strong', L(en, sw)), h('small', L(subEn, subSw))),
    h('span', '›', 'launch-arrow')
  );
}
function fold(title, contents, open = false) {
  const d = el('details', 'focus-fold');
  d.open = open;
  return add(d, h('summary', title), box('fold-body', contents));
}
async function dashboard() {
  if (!selected && cases.length) selected = cases[0].id;
  const list = cases.length
    ? box(
        'focus-cases',
        cases.slice(0, 4).map(c =>
          add(
            btn('', () => changeCase(c), 'focus-case'),
            glyph('case'),
            box('launch-copy', h('strong', c.title), h('small', (c.created_at || '').slice(0, 10))),
            tag(c.state === 'closed' ? L('Closed', 'Imefungwa') : L('Open', 'Wazi'), c.state === 'closed' ? '' : 'ok'),
            h('span', '›', 'launch-arrow')
          )
        )
      )
    : empty(L('No cases yet', 'Hakuna kesi bado'));
  return [
    heading(L('Home', 'Mwanzo')),
    await recoveryPanel(),
    box(
      'home-actions',
      readonly()
        ? null
        : box(
            'record-launch',
            launchTile('audio', 'Record audio', 'Rekodi sauti', '', '', () => quickInterview('audio'), 'record-audio'),
            launchTile('video', 'Record video', 'Rekodi video', '', '', () => quickInterview('video'), 'record-video')
          ),
      box(
        'quick-launch',
        readonly() ? null : launchTile('case', 'New case', 'Kesi mpya', '', '', newCase),
        launchTile(
          'upload',
          readonly() ? 'Evidence' : 'Upload evidence',
          readonly() ? 'Ushahidi' : 'Pakia ushahidi',
          '',
          '',
          () => go('evidence')
        ),
        launchTile('report', 'Reports', 'Ripoti', '', '', () => go('reports')),
        launchTile('ai', 'AI Assistant', 'Msaidizi wa AI', '', '', () => go('chat')),
        auth.role === 'admin' && !auth.organization_id
          ? launchTile('case', 'Customers', 'Wateja', '', '', () => {
              activeCustomer = null;
              go('commercial');
            })
          : null
      )
    ),
    box(
      'home-lower',
      box(
        'panel focus-recent',
        box(
          'premium-title',
          h('h2', L('Recent cases', 'Kesi za karibuni')),
          btn(
            L('View all', 'Ona zote'),
            () => {
              selected = null;
              go('cases');
            },
            'text-button'
          )
        ),
        list
      ),
      box(
        'panel focus-recent home-interviews',
        h('h2', L('Interviews', 'Mahojiano')),
        launchTile('audio', 'Open sessions', 'Fungua vipindi', '', '', () => go('interviews'))
      )
    ),
    p(
      L(
        'Review evidence before drawing conclusions. AI does not establish lying or guilt.',
        'Hakiki ushahidi kabla ya hitimisho. AI haithibitishi uongo au hatia.'
      ),
      'premium-disclaimer'
    )
  ];
}
async function shareModal(cid) {
  const rows = await api('/cases/' + cid + '/access');
  modal(
    L('Case access', 'Ruhusa ya kesi'),
    box(
      'stack',
      p(
        L(
          'Grant read-only access to a Viewer or Reviewer within this workspace. Organization managers retain their scoped access.',
          'Mpe Viewer au Reviewer ruhusa ya kusoma ndani ya taasisi hii. Wasimamizi wana ruhusa kulingana na maeneo yao.'
        )
      ),
      rows.map(r =>
        listItem(r.username, r.created_at.slice(0, 10), '', [
          btn(
            L('Revoke', 'Ondoa ruhusa'),
            async () => {
              await api('/cases/' + cid + '/access/' + r.user_id, 'DELETE');
              shareModal(cid);
            },
            'danger'
          )
        ])
      ),
      form(
        [
          field('username', L('Viewer username', 'Jina la Viewer'), 'text', {
            required: true
          })
        ],
        L('Grant read access', 'Ruhusu kusoma'),
        async data => {
          await api('/cases/' + cid + '/access', 'POST', data);
          shareModal(cid);
        }
      )
    )
  );
}
async function draftModal(cid, eid) {
  const drafts = await api('/cases/' + cid + '/evidence/' + eid + '/drafts');
  const rows = drafts.map(d => {
    const review = btn(L('Review and add', 'Hakiki na ongeza'), () => {
      const fields = [
        field('text', L('Exact statement', 'Kauli halisi'), 'textarea', {
          value: d.text,
          required: true,
          max: 5000
        }),
        field('source', L('Evidence reference', 'Rejea ya ushahidi'), 'text', {
          value: d.source,
          required: true,
          max: 300
        }),
        field('speaker', L('Speaker', 'Mhusika'), 'text'),
        field('event_date', L('Date', 'Tarehe'), 'date')
      ];
      modal(
        L('Review draft', 'Hakiki kauli ya awali'),
        form(fields, L('Add as unverified', 'Ongeza ikiwa haijahakikiwa'), async data => {
          await api('/cases/' + cid + '/claims', 'POST', data);
          activeResult = null;
          closeModal();
          toast(L('Draft added as statement', 'Kauli imeongezwa'));
          render();
        })
      );
    });
    return box('module', p(d.text), muted(d.source), review);
  });
  modal(
    L('Draft statements from evidence', 'Kauli za awali kutoka ushahidi'),
    box(
      'stack',
      notice(
        L(
          'Extracted text is not verified. Review each exact quote before adding it.',
          'Maandishi yaliyotolewa hayajahakikiwa. Hakiki kila nukuu kabla ya kuongeza.'
        )
      ),
      rows.length ? rows : empty(L('No extractable statements.', 'Hakuna kauli za kutoa.'))
    )
  );
}
async function investigations() {
  const controls = heading(titleFor('cases'), L('Manage your own case records.', 'Simamia kumbukumbu zako za kesi.'), [
    selectCase(),
    writeBtn('+ ' + L('New case', 'Kesi mpya'), newCase, 'primary')
  ]);
  if (!selected)
    return [
      controls,
      panel(
        L('Your investigations', 'Uchunguzi wako'),
        cases.length
          ? box(
              'stack',
              cases.map(c =>
                listItem(c.title, c.state, (c.description || '').slice(0, 180), [
                  btn(L('Open', 'Fungua'), () => changeCase(c))
                ])
              )
            )
          : empty(L('No cases available.', 'Hakuna kesi.'))
      )
    ];
  const cid = selected;
  const r = await api('/cases/' + cid + '/report');
  const c = r.case;
  const actions = [
    writeBtn(L('Share read-only', 'Shiriki kusoma tu'), () => shareModal(cid)),
    writeBtn(L('Edit case', 'Hariri kesi'), () =>
      modal(
        L('Edit case', 'Hariri kesi'),
        form(
          [
            field('title', L('Title', 'Jina'), 'text', {
              value: c.title,
              required: true
            }),
            field('description', L('Case background', 'Maelezo ya kesi'), 'textarea', {
              value: c.description || '',
              max: 100000
            }),
            field('objective', L('Objective', 'Lengo'), 'textarea', {
              value: c.objective || '',
              max: 10000
            }),
            field('priority', L('Priority', 'Kipaumbele'), 'select', {
              options: priorityOptions(),
              value: c.priority || 'normal'
            }),
            field('state', L('Status', 'Hali'), 'select', {
              value: c.state,
              options: [
                ['open', L('Open', 'Wazi')],
                ['closed', L('Closed', 'Imefungwa')]
              ]
            })
          ],
          L('Save', 'Hifadhi'),
          async data => {
            await api('/cases/' + cid, 'PATCH', data);
            closeModal();
            await refreshCases();
            render();
          }
        )
      )
    ),
    writeBtn(
      L('Delete case', 'Futa kesi'),
      async () => {
        if (confirm(L('Delete this case and its records permanently?', 'Ufute kesi na taarifa zake kabisa?'))) {
          await api('/cases/' + cid, 'DELETE');
          selected = null;
          activeResult = null;
          await refreshCases();
          render();
        }
      },
      'danger'
    )
  ];
  const addStatement = writeBtn(
    '+ ' + L('Add statement', 'Ongeza kauli'),
    () =>
      modal(
        L('New statement', 'Kauli mpya'),
        form(
          [
            field('text', L('Exact statement', 'Kauli halisi'), 'textarea', {
              required: true,
              max: 5000
            }),
            field('source', L('Source', 'Chanzo'), 'text', {
              required: true,
              max: 300
            }),
            field('speaker', L('Speaker label (optional)', 'Mhusika (hiari)'), 'text', {
              max: 150
            }),
            field('event_date', L('Event date (optional)', 'Tarehe ya tukio (hiari)'), 'date')
          ],
          L('Save statement', 'Hifadhi kauli'),
          async data => {
            await api('/cases/' + cid + '/claims', 'POST', data);
            activeResult = null;
            closeModal();
            render();
          }
        )
      ),
    'primary'
  );
  const statements = r.claims.map(cl =>
    listItem(
      cl.text,
      [cl.source, cl.speaker, cl.event_date, cl.review_status].filter(Boolean).join(' · '),
      cl.reviewed_reason || '',
      [
        reviewBtn(L('Review', 'Hakiki'), () =>
          reviewModal('/cases/' + cid + '/claims/' + cl.id + '/review', cl.review_status, [
            'unverified',
            'supported',
            'contradicted'
          ])
        ),
        writeBtn(
          L('Remove', 'Ondoa'),
          async () => {
            if (confirm(L('Remove this statement?', 'Ondoa kauli hii?'))) {
              await api('/cases/' + cid + '/claims/' + cl.id, 'DELETE');
              activeResult = null;
              render();
            }
          },
          'danger'
        )
      ].filter(Boolean),
      'reports'
    )
  );
  return [
    controls,
    panel(
      c.title,
      fold(
        L('Case background', 'Maelezo ya kesi'),
        [
          p(c.description || L('No description.', 'Hakuna maelezo.'), 'result-text'),
          h('h3', L('Objective', 'Lengo')),
          p(c.objective || '—', 'result-text')
        ],
        (c.description || '').length < 1000
      ),
      box(
        'row',
        tag(c.state, 'ok'),
        tag(c.priority || 'normal'),
        actions,
        writeBtn(L('Upload documents', 'Pakia nyaraka'), () => go('evidence')),
        ['org_admin', 'branch_manager', 'department_manager'].includes(auth.org_role)
          ? btn(L('Assign case', 'Pangia kesi'), () => assignModal(c))
          : null
      )
    ),
    box(
      'metrics',
      metric(L('Statements', 'Kauli'), r.metrics.statements),
      metric(L('Evidence', 'Ushahidi'), r.metrics.evidence),
      metric(L('Potential conflicts', 'Tofauti zinazowezekana'), r.metrics.potential_conflicts)
    ),
    panel(
      L('Statements & sources', 'Kauli na vyanzo'),
      box('row', addStatement),
      statements.length ? box('stack', statements) : empty(L('Add the first statement.', 'Ongeza kauli ya kwanza.'))
    ),
    box(
      'row',
      btn(L('Open AI analysis', 'Fungua uchambuzi wa AI'), () => go('analysis'), 'primary'),
      btn(L('Evidence', 'Ushahidi'), () => go('evidence')),
      btn(L('Reports', 'Ripoti'), () => go('reports'))
    )
  ];
}
function reviewModal(path, status, options) {
  modal(
    L('Human review', 'Ukaguzi wa binadamu'),
    form(
      [
        field('status', L('Status', 'Hali'), 'select', {
          value: status,
          options
        }),
        field('reason', L('Reason and supporting source', 'Sababu na chanzo'), 'textarea', {
          required: true,
          max: 2000
        })
      ],
      L('Save review', 'Hifadhi uhakiki'),
      async data => {
        await api(path, 'POST', data);
        activeResult = null;
        closeModal();
        render();
      }
    )
  );
}
function consentCard(cid, c) {
  return panel(
    L('Privacy & consent', 'Faragha na ridhaa'),
    muted(
      L(
        'Record informed permission before recording or sending data to external AI.',
        'Hifadhi ridhaa kabla ya kurekodi au kutuma data kwa AI ya nje.'
      )
    ),
    box(
      'row',
      tag('Media: ' + (c.media ? 'Granted' : 'Not granted'), c.media ? 'ok' : 'warn'),
      tag('External AI: ' + (c.external_ai ? 'Granted' : 'Not granted'), c.external_ai ? 'ok' : 'warn')
    ),
    writeBtn(L('Manage consent', 'Simamia ridhaa'), () =>
      modal(
        L('Record consent decision', 'Hifadhi uamuzi wa ridhaa'),
        form(
          [
            field('scope', L('Scope', 'Eneo'), 'select', {
              options: [
                ['media', L('Recording / media', 'Rekodi / media')],
                ['external_ai', L('External AI processing', 'AI ya nje')]
              ]
            }),
            field(
              'granted',
              L('Permission granted (uncheck to withdraw)', 'Ridhaa imetolewa (ondoa tiki kuifuta)'),
              'checkbox',
              {
                value: false
              }
            ),
            field(
              'statement',
              L('Who consented, scope and explanation', 'Nani ameridhia, upeo wa ridhaa na maelezo'),
              'textarea',
              {
                required: true,
                max: 2000
              }
            )
          ],
          L('Save decision', 'Hifadhi uamuzi'),
          async data => {
            await api('/cases/' + cid + '/consents', 'POST', data);
            closeModal();
            render();
          }
        )
      )
    ),
    c.history.length ? muted(L('Recorded decisions: ', 'Maamuzi yaliyohifadhiwa: ') + c.history.length) : null
  );
}
function interviewConsent(cid, c) {
  if (readonly() || c.media) return consentCard(cid, c);
  return panel(
    L('Recording permission', 'Ridhaa ya kurekodi'),
    muted(
      L('Get permission from every participant before recording.', 'Pata ridhaa ya kila mshiriki kabla ya kurekodi.')
    ),
    btn(
      L('Record consent & continue', 'Hifadhi ridhaa na endelea'),
      () =>
        modal(
          L('Recording permission', 'Ridhaa ya kurekodi'),
          form(
            [
              field(
                'media',
                L('Everyone has agreed to audio/video recording', 'Kila mshiriki ameridhia kurekodi sauti/video'),
                'checkbox',
                {
                  required: true
                }
              ),
              field(
                'external',
                L(
                  'Everyone has separately agreed to external AI transcription/processing (optional)',
                  'Kila mshiriki ameridhia pia AI ya nje (hiari)'
                ),
                'checkbox'
              ),
              field(
                'statement',
                L('Who consented and what was explained?', 'Nani ameridhia na ameelezwa nini?'),
                'textarea',
                {
                  required: true,
                  max: 2000
                }
              )
            ],
            L('Save permission', 'Hifadhi ridhaa'),
            async data => {
              if (!data.media) throw Error(L('Recording permission is required', 'Ridhaa ya kurekodi inahitajika'));
              await api('/cases/' + cid + '/consents', 'POST', {
                scope: 'media',
                granted: true,
                statement: data.statement
              });
              if (data.external)
                await api('/cases/' + cid + '/consents', 'POST', {
                  scope: 'external_ai',
                  granted: true,
                  statement: data.statement
                });
              closeModal();
              render();
            }
          )
        ),
      'primary'
    ),
    fold(L('Manage existing decisions', 'Simamia maamuzi yaliyopo'), consentCard(cid, c))
  );
}
// Recordings are written to this device every second and removed once the server confirms them,
// so a phone call, a closed app or a lost connection does not lose an answer.
const clipStore = (() => {
  let opened = null;
  function open() {
    if (!window.indexedDB) return Promise.reject(Error('No device storage'));
    opened =
      opened ||
      new Promise((resolve, reject) => {
        const q = window.indexedDB.open('hii-recordings', 1);
        q.onupgradeneeded = () => {
          q.result.createObjectStore('clips', {
            keyPath: 'id'
          });
          q.result
            .createObjectStore('parts', {
              autoIncrement: true
            })
            .createIndex('clip', 'clip');
        };
        q.onsuccess = () => resolve(q.result);
        q.onerror = () => {
          opened = null;
          reject(q.error);
        };
      });
    return opened;
  }
  async function run(mode, work) {
    const db = await open();
    return new Promise((resolve, reject) => {
      const t = db.transaction(['clips', 'parts'], mode),
        out = work(t.objectStore('clips'), t.objectStore('parts'));
      t.oncomplete = () => resolve(out?.result);
      t.onerror = t.onabort = () => reject(t.error);
    });
  }
  return {
    begin: clip => run('readwrite', clips => clips.put(clip)),
    part: (id, blob) =>
      run('readwrite', (_, parts) =>
        parts.add({
          clip: id,
          blob
        })
      ),
    remove: id =>
      run('readwrite', (clips, parts) => {
        clips.delete(id);
        parts.index('clip').openKeyCursor(IDBKeyRange.only(id)).onsuccess = e => {
          const cursor = e.target.result;
          if (!cursor) return;
          parts.delete(cursor.primaryKey);
          cursor.continue();
        };
      }),
    async list(user) {
      if (!window.indexedDB) return [];
      const clips = (await run('readonly', c => c.getAll())).filter(c => c.user === user);
      const out = [];
      for (const c of clips) {
        const parts = await run('readonly', (_, q) => q.index('clip').getAll(IDBKeyRange.only(c.id)));
        if (parts.length)
          out.push({
            ...c,
            file: new File(
              parts.map(x => x.blob),
              c.name,
              {
                type: c.mime
              }
            )
          });
        else if (!activeClips.has(c.id)) this.remove(c.id).catch(() => {});
      }
      return out;
    }
  };
})();
const activeClips = new Set();
function clipName(mime, video) {
  return (
    'interview-' +
    Date.now() +
    '.' +
    (mime.includes('mp4') ? (video ? 'mp4' : 'm4a') : mime.includes('ogg') ? 'ogg' : 'webm')
  );
}
async function sendStoredClip(c) {
  const f = new FormData();
  f.append('file', c.file);
  const e = await api(
    '/cases/' +
      c.cid +
      '/evidence' +
      (c.interview
        ? '?interview_id=' + encodeURIComponent(c.interview) + '&recording_role=' + encodeURIComponent(c.role)
        : ''),
    'POST',
    f
  );
  if (c.interview)
    await api('/cases/' + c.cid + '/interviews/' + c.interview + '/studio-events', 'POST', {
      id: c.id,
      kind: 'clip',
      at_seconds: c.at,
      evidence_id: e.id
    });
  await clipStore.remove(c.id);
}
async function recoveryPanel() {
  const waiting = (await clipStore.list(auth.id).catch(() => [])).filter(c => !activeClips.has(c.id));
  if (!waiting.length) return null;
  return panel(
    L('Recordings not yet sent', 'Rekodi ambazo hazijatumwa'),
    muted(
      L(
        'These are stored only on this device. Send them to the case.',
        'Hizi zipo kwenye kifaa hiki tu. Zitume kwenye kesi.'
      )
    ),
    btn(
      L('Send all', 'Tuma zote'),
      async () => {
        for (const c of waiting) await sendStoredClip(c);
        toast(L('Recordings saved', 'Rekodi zimehifadhiwa'));
        render();
      },
      'primary'
    ),
    box(
      'stack',
      waiting.map(c =>
        listItem(
          c.title,
          new Date(c.created).toLocaleString() + ' · ' + Math.max(1, Math.round(c.file.size / 1024)) + ' KB',
          '',
          [
            btn(L('Send', 'Tuma'), async () => {
              await sendStoredClip(c);
              toast(L('Recording saved', 'Rekodi imehifadhiwa'));
              render();
            }),
            btn(
              L('Delete', 'Futa'),
              async () => {
                if (
                  !confirm(
                    L(
                      'Delete this recording from the device? It cannot be recovered.',
                      'Futa rekodi hii kwenye kifaa? Haitaweza kurudishwa.'
                    )
                  )
                )
                  return;
                await clipStore.remove(c.id);
                render();
              },
              'danger'
            )
          ],
          'interviews'
        )
      )
    )
  );
}
let recordingEpoch = 0,
  audioMeterContext = null,
  meterTimer = null,
  recordingTimer = null;
function stopMeter() {
  if (meterTimer !== null) clearInterval(meterTimer);
  meterTimer = null;
  if (recordingTimer !== null) clearTimeout(recordingTimer);
  recordingTimer = null;
  if (audioMeterContext) {
    audioMeterContext.close().catch(() => {});
    audioMeterContext = null;
  }
}
let liveSession = null;
function stopRecording() {
  if (studioActive) studioActive.abort();
  if (liveSession) liveSession.abort();
  recordingEpoch++;
  stopMeter();
  if (recorder && recorder.state !== 'inactive') {
    recorder.ondataavailable = null;
    recorder.onstop = null;
    recorder.stop();
  }
  if (stream) stream.getTracks().forEach(x => x.stop());
  recorder = null;
  stream = null;
  recorded = null;
  activeClips.clear();
}
function recorderPanel(cid, c) {
  if (!c.media || readonly()) return null;
  const info = muted(
    L(
      'Use the phone microphone or an external microphone selected by your device. Maximum 90 seconds per clip.',
      'Tumia maikrofoni ya simu au ya nje iliyochaguliwa na kifaa. Hadi sekunde 90 kwa kipande.'
    )
  );
  const preview = el('video', 'interview-preview');
  preview.autoplay = true;
  preview.muted = true;
  preview.playsInline = true;
  preview.hidden = true;
  const live = muted(L('Audio level: waiting', 'Kiwango cha sauti: inasubiri'));
  const startBtn = btn(L('Start audio', 'Anza sauti'), () => begin(false), 'primary');
  const videoBtn = btn(L('Start video', 'Anza video'), () => begin(true), 'outline');
  const stopBtn = btn(L('Stop', 'Simamisha'), () => {
    if (recorder && recorder.state === 'recording') recorder.stop();
  });
  stopBtn.disabled = true;
  let storedId = null;
  async function saveClip() {
    if (!recorded) return;
    const data = new FormData();
    data.append('file', recorded);
    await api('/cases/' + cid + '/evidence', 'POST', data);
    recorded = null;
    if (storedId) {
      clipStore.remove(storedId).catch(() => {});
      activeClips.delete(storedId);
    }
    toast(L('Recording saved', 'Rekodi imehifadhiwa'));
    await render();
  }
  const uploadBtn = btn(L('Save recording', 'Hifadhi rekodi'), () => saveClip(), 'primary');
  uploadBtn.disabled = true;
  async function begin(video) {
    if (recorder && recorder.state === 'recording') throw Error(L('Already recording', 'Rekodi inaendelea'));
    if (!navigator.mediaDevices || !window.MediaRecorder)
      throw Error(L('Recording unavailable. Use file upload instead.', 'Rekodi haipatikani. Pakia faili badala yake.'));
    if (!confirm(L('Confirm permission from everyone being recorded.', 'Thibitisha ridhaa ya kila anayerekodiwa.')))
      return;
    const epoch = ++recordingEpoch,
      viewVersion = renderVersion;
    const incoming = await navigator.mediaDevices.getUserMedia({
      audio: true,
      video: video
        ? {
            width: {
              ideal: 640
            },
            height: {
              ideal: 480
            }
          }
        : false
    });
    if (epoch !== recordingEpoch || viewVersion !== renderVersion || selected !== cid) {
      incoming.getTracks().forEach(t => t.stop());
      return;
    }
    stream = incoming;
    recorded = null;
    try {
      recorder = new MediaRecorder(stream, {
        videoBitsPerSecond: 700000,
        audioBitsPerSecond: 64000
      });
      const parts = [];
      const mime = recorder.mimeType || 'audio/webm';
      let bytes = 0;
      if (storedId) {
        // Starting again replaces the previous unsaved take.
        clipStore.remove(storedId).catch(() => {});
        activeClips.delete(storedId);
      }
      const id = (storedId = crypto.randomUUID());
      activeClips.add(id);
      clipStore
        .begin({
          id,
          user: auth.id,
          cid,
          interview: null,
          title: cases.find(x => x.id === cid)?.title || L('Recording', 'Rekodi'),
          role: 'answer',
          at: 0,
          name: clipName(mime, video),
          mime,
          created: Date.now()
        })
        .catch(() => {});
      recorder.ondataavailable = e => {
        if (e.data.size) {
          parts.push(e.data);
          clipStore.part(id, e.data).catch(() => {});
          bytes += e.data.size;
        }
        if (bytes > 17 * 1024 * 1024 && recorder?.state === 'recording') recorder.stop();
      };
      recorder.onstop = () => {
        const ext = mime.includes('mp4') ? (video ? 'mp4' : 'm4a') : mime.includes('ogg') ? 'ogg' : 'webm';
        recorded = new File(parts, 'recording-' + Date.now() + '.' + ext, {
          type: mime
        });
        stream?.getTracks().forEach(x => x.stop());
        stream = null;
        stopMeter();
        preview.srcObject = null;
        preview.hidden = true;
        live.textContent = L('Audio level: stopped', 'Kiwango cha sauti: kimesimama');
        info.textContent =
          recorded.size <= 20 * 1024 * 1024
            ? L('Recording ready to save.', 'Rekodi iko tayari kuhifadhiwa.')
            : L('Recording exceeds 20 MB; record a shorter clip.', 'Rekodi imezidi MB 20; rekodi kipande kifupi.');
        startBtn.disabled = false;
        videoBtn.disabled = false;
        stopBtn.disabled = true;
        uploadBtn.disabled = recorded.size > 20 * 1024 * 1024;
      };
      recorder.start(1000);
      recordingTimer = setTimeout(() => {
        if (recorder?.state === 'recording') recorder.stop();
      }, 90000);
      if (video) {
        preview.srcObject = stream;
        preview.hidden = false;
        preview.play().catch(() => {});
      }
      try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) {
          audioMeterContext = new AudioCtx();
          const analyser = audioMeterContext.createAnalyser();
          analyser.fftSize = 1024;
          audioMeterContext.createMediaStreamSource(stream).connect(analyser);
          const data = new Float32Array(analyser.fftSize);
          meterTimer = setInterval(() => {
            analyser.getFloatTimeDomainData(data);
            const rms = Math.sqrt(data.reduce((sum, v) => sum + v * v, 0) / data.length);
            live.textContent =
              L('Live input level: ', 'Kiwango cha sauti sasa: ') +
              Math.round(20 * Math.log10(Math.max(rms, 0.000001))) +
              ' dBFS';
          }, 350);
        }
      } catch (_) {
        live.textContent = L(
          'Live level unavailable; recording continues.',
          'Kipimo cha moja kwa moja hakipatikani; rekodi inaendelea.'
        );
      }
      info.textContent = L('● Recording in progress', '● Inarekodi');
      startBtn.disabled = true;
      videoBtn.disabled = true;
      stopBtn.disabled = false;
      uploadBtn.disabled = true;
    } catch (e) {
      stopRecording();
      throw e;
    }
  }
  return panel(
    L('Record interview', 'Rekodi mahojiano'),
    box('record-status', glyph('audio'), box('stack-tight', info, live)),
    box('media-actions', startBtn, videoBtn, stopBtn, uploadBtn),
    preview
  );
}
async function evidenceView() {
  const hdr = heading(
    titleFor('evidence'),
    L('Source documents, recordings and review.', 'Nyaraka, rekodi na uhakiki.'),
    [selectCase()]
  );
  if (!selected) return [hdr, needCase()];
  const cid = selected;
  const [ev, c] = await Promise.all([api('/cases/' + cid + '/evidence'), api('/cases/' + cid + '/consents')]);
  const f = readonly()
    ? null
    : form(
        [
          field('file', L('Evidence file (up to 20 MB)', 'Faili la ushahidi (hadi MB 20)'), 'file', {
            required: true,
            accept:
              '.txt,.md,.csv,.json,.pdf,.doc,.docx,.xls,.xlsx,.png,.jpg,.jpeg,.mp3,.wav,.m4a,.ogg,.webm,.mp4,.mov,.mkv'
          })
        ],
        L('Upload evidence', 'Pakia ushahidi'),
        async (_, f) => {
          const fd = new FormData();
          fd.append('file', f.elements.file.files[0]);
          await api('/cases/' + cid + '/evidence', 'POST', fd);
          activeResult = null;
          toast(L('File uploaded', 'Faili limepakiwa'));
          render();
        }
      );
  const list = ev.map(e =>
    listItem(
      e.filename,
      e.status + ' · ' + e.extraction,
      e.sha256.slice(0, 20) + '…',
      [
        btn(L('View', 'Tazama'), async () => {
          const detail = await api('/cases/' + cid + '/evidence/' + e.id);
          modal(
            detail.filename,
            box(
              'stack',
              tag(detail.status),
              p(detail.content || L('No extracted text.', 'Hakuna maandishi yaliyotolewa.'), 'result-text'),
              muted('SHA-256: ' + detail.sha256),
              btn(L('Download original', 'Pakua asili'), () =>
                download('/cases/' + cid + '/evidence/' + e.id + '/download', detail.filename, {
                  kind: 'evidence',
                  case_id: cid,
                  item_id: e.id
                })
              )
            )
          );
        }),
        writeBtn(L('Extract drafts', 'Toa kauli za awali'), () => draftModal(cid, e.id)),
        reviewBtn(L('Review', 'Hakiki'), () =>
          reviewModal('/cases/' + cid + '/evidence/' + e.id + '/review', e.status, [
            'unverified',
            'verified',
            'corroborated',
            'contradicted',
            'insufficient'
          ])
        ),
        (e.mime.startsWith('audio/') || e.mime.startsWith('video/')) && c.media
          ? btn(L('Media studio', 'Studio ya media'), () => modal(e.filename, box('stack', recordingActions(cid, e))))
          : null,
        e.mime.startsWith('video/')
          ? btn(L('View frames', 'Tazama fremu'), async () => {
              const r = await api('/cases/' + cid + '/evidence/' + e.id + '/frames');
              modal(
                L('Sampled video frames', 'Fremu za video'),
                box(
                  'stack',
                  notice(r.notice),
                  r.frames.map(f => {
                    const img = el('img', 'video-frame');
                    img.src = 'data:image/jpeg;base64,' + f.jpeg_base64;
                    img.alt = L('Sample frame', 'Fremu') + ' ' + f.at_seconds + ' s';
                    return box('stack-tight', img, muted(f.at_seconds + ' s'));
                  })
                )
              );
            })
          : null,
        e.mime.startsWith('audio/') || e.mime.startsWith('video/')
          ? writeBtn(L('Audio signals', 'Vipimo vya sauti'), async () => {
              const r = await api('/cases/' + cid + '/evidence/' + e.id + '/acoustics', 'POST', {});
              modal(
                L('Local acoustic analysis', 'Uchambuzi wa sauti'),
                box(
                  'stack',
                  notice(L(r.notice, 'Frequency na mabadiliko ya sauti si uthibitisho wa uongo, hisia au nia.')),
                  box(
                    'metrics',
                    metric(L('Seconds decoded', 'Sekunde'), r.decoded_seconds),
                    metric('RMS dBFS', r.rms_dbfs),
                    metric(L('Periodic frequency (Hz)', 'Marudio (Hz)'), r.periodic_hz_median ?? '—')
                  ),
                  muted(L('Clipped samples: ', 'Sampuli zilizokatwa: ') + r.clipped_percent + '%'),
                  table(
                    [L('Time (s)', 'Muda (s)'), 'dBFS', 'Hz'],
                    r.windows.map(w => [w.start_s, w.rms_dbfs, w.periodic_hz ?? '—'])
                  )
                )
              );
            })
          : null,
        e.mime.startsWith('audio/') || e.mime.startsWith('video/')
          ? writeBtn(L('Transcribe', 'Andika sauti'), async () => {
              if (
                !confirm(L('Send this recording to the configured AI provider?', 'Tuma rekodi kwa mtoa huduma wa AI?'))
              )
                return;
              const r = await api('/cases/' + cid + '/evidence/' + e.id + '/transcribe', 'POST', {
                language: lang
              });
              modal(L('Unreviewed transcript', 'Maandishi hayajahakikiwa'), p(r.transcript, 'result-text'));
              render();
            })
          : null,
        writeBtn(
          L('Remove', 'Ondoa'),
          async () => {
            if (confirm(L('Delete this evidence?', 'Futa ushahidi huu?'))) {
              await api('/cases/' + cid + '/evidence/' + e.id, 'DELETE');
              activeResult = null;
              render();
            }
          },
          'danger'
        )
      ].filter(Boolean),
      'evidence'
    )
  );
  return [
    hdr,
    box(
      'two',
      consentCard(cid, c),
      panel(
        L('Upload evidence', 'Pakia ushahidi'),
        f || muted(L('Read-only account', 'Akaunti ya kusoma tu')),
        muted(
          L(
            'Text, PDF, Word, Excel, images, audio and video. Hashes do not establish authenticity.',
            'Maandishi, PDF, Word, Excel, picha, sauti na video. Hash si uthibitisho wa uhalisi.'
          )
        )
      )
    ),
    recorderPanel(cid, c),
    panel(
      L('Evidence library', 'Maktaba ya ushahidi'),
      list.length ? box('stack', list) : empty(L('No files yet.', 'Hakuna faili bado.'))
    )
  ].filter(Boolean);
}
const inApp = () => !!window.HugoApp?.postMessage;
async function download(path, filename, ticket) {
  if (inApp()) {
    // Phone app: open a short-lived link in the phone's own browser, which can save files.
    const r = await api('/api/downloads', 'POST', ticket);
    window.HugoApp.postMessage(r.path);
    return;
  }
  const r = await fetch(path, {
    credentials: 'same-origin'
  });
  if (!r.ok) throw Error(L('Download failed', 'Imeshindwa kupakua'));
  const u = URL.createObjectURL(await r.blob());
  const a = el('a');
  a.href = u;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(u), 1000);
}
function audioReport(r) {
  return box(
    'stack',
    notice(L(r.notice, 'Vipimo vya sauti si ushahidi wa uongo, hisia au nia.')),
    box(
      'metrics',
      metric(L('Decoded seconds', 'Sekunde'), r.decoded_seconds),
      metric('RMS dBFS', r.rms_dbfs),
      metric(L('Periodic Hz', 'Marudio Hz'), r.periodic_hz_median ?? '—')
    ),
    muted(L('Clipped: ', 'Sampuli zilizokatwa: ') + r.clipped_percent + '%'),
    table(
      [L('Second', 'Sekunde'), 'dBFS', L('Period Hz', 'Marudio Hz'), L('Centroid Hz', 'Centroid Hz')],
      r.windows.map(w => [w.start_s, w.rms_dbfs, w.periodic_hz ?? '—', w.spectral_centroid_hz ?? '—'])
    )
  );
}
function visualReport(r) {
  return box(
    'stack',
    notice(r.notice),
    box(
      'row',
      tag('Face model: ' + (r.models.face_used ? 'used' : 'not configured'), r.models.face_used ? 'ok' : 'warn'),
      tag('Pose model: ' + (r.models.pose_used ? 'used' : 'not configured'), r.models.pose_used ? 'ok' : 'warn')
    ),
    r.model_errors.map(x => notice(x)),
    table(
      [
        L('Time (s)', 'Muda (s)'),
        L('Frame change %', 'Mabadiliko %'),
        L('Dark pixels %', 'Pixels nyeusi %'),
        L('Lip opening ratio', 'Uwiano wa midomo'),
        L('Eye opening ratio', 'Uwiano wa macho'),
        L('Pose landmarks', 'Viashirio vya mwili')
      ],
      r.frames.map(f => [
        f.at_seconds,
        f.frame_change_percent ?? '—',
        f.dark_pixel_percent,
        f.face?.lip_open_ratio ?? '—',
        f.face?.eye_open_ratio ?? '—',
        f.pose ? JSON.stringify(f.pose) : '—'
      ])
    )
  );
}
function recordingActions(cid, e) {
  const path = '/cases/' + cid + '/evidence/' + e.id;
  return [
    btn(L('Play', 'Cheza'), () => {
      const player = el(e.mime.startsWith('video/') ? 'video' : 'audio', 'interview-preview');
      player.controls = true;
      player.preload = 'metadata';
      player.src = path + '/play';
      modal(e.filename, player);
    }),
    writeBtn(L('Audio signals', 'Vipimo vya sauti'), async () =>
      modal(L('Audio signal measurements', 'Vipimo vya sauti'), audioReport(await api(path + '/acoustics', 'POST', {})))
    ),
    e.mime.startsWith('video/')
      ? writeBtn(L('Video observations', 'Uchambuzi wa video'), async () =>
          modal(L('Video observations', 'Uchambuzi wa video'), visualReport(await api(path + '/vision', 'POST', {})))
        )
      : null,
    btn(L('Saved observations', 'Vipimo vilivyohifadhiwa'), async () => {
      const rr = await api(path + '/observations');
      modal(
        e.filename,
        box(
          'stack',
          rr.length
            ? rr.map(x =>
                box(
                  'module',
                  muted(x.created_at),
                  x.kind === 'audio'
                    ? audioReport(x.result)
                    : x.kind === 'video'
                      ? visualReport(x.result)
                      : p(x.result.text, 'result-text')
                )
              )
            : empty(L('No analysis saved', 'Hakuna uchambuzi uliohifadhiwa'))
        )
      );
    })
  ].filter(Boolean);
}
function liveTranscriptionPanel(cid, i, c, answerForm, studio = null) {
  if (readonly()) return null;
  if (!c.media || !c.external_ai)
    return panel(
      L('Live Streaming Transcription', 'Maandishi ya moja kwa moja'),
      notice(
        L(
          'Record both media and external AI consent to enable streaming.',
          'Hifadhi ridhaa za kurekodi na AI ya nje ili kuruhusu streaming.'
        )
      )
    );
  const status = studio?.status || muted(L('Not connected', 'Haijaunganishwa'));
  const drafts = box('stack live-transcript-feed');
  const language = field('live_language', L('Expected language', 'Lugha inayotarajiwa'), 'select', {
    options: [
      ['both', 'Kiswahili + English'],
      ['sw', 'Kiswahili'],
      ['en', 'English']
    ],
    value: 'both'
  });
  const start = btn(L('Start live transcription', 'Anza maandishi live'), async () => begin(), 'primary');
  const commit = btn(L('End answer segment', 'Maliza kipande cha jibu'), () => {
    if (liveSession?.socket?.readyState === WebSocket.OPEN)
      liveSession.socket.send(
        JSON.stringify({
          type: 'commit'
        })
      );
  });
  const stop = btn(L('Stop & finalize', 'Simamisha na kamilisha'), () => liveSession?.finish(), 'outline');
  commit.disabled = true;
  stop.disabled = true;
  const items = new Map();
  let sequence = 0;
  const display = () => {
    const ordered = [...items.values()].sort(
      (a, b) => (a.order ?? 100000 + a.arrival) - (b.order ?? 100000 + b.arrival)
    );
    drafts.replaceChildren(
      ...ordered.map(seg =>
        box(
          'module',
          box(
            'row',
            tag(
              seg.final
                ? L('Ready for review', 'Inahitaji uhakiki')
                : seg.failed
                  ? L('Failed', 'Imeshindwa')
                  : L('Live draft', 'Rasimu live'),
              seg.final ? 'ok' : 'warn'
            ),
            muted(seg.order !== undefined ? '#' + (seg.order + 1) : '')
          ),
          p(seg.text || L('Waiting for speech…', 'Inasubiri maneno…'), 'result-text'),
          seg.final && seg.text && answerForm
            ? btn(L('Use as answer draft', 'Tumia kama rasimu ya jibu'), () => {
                const input = answerForm.querySelector('textarea[name="answer"]');
                if (input) {
                  input.value = seg.text.slice(0, 5000);
                  input.focus();
                }
              })
            : null
        )
      )
    );
  };
  async function begin() {
    if (liveSession) throw Error(L('Live transcription is already active.', 'Maandishi live yanaendelea.'));
    if (!navigator.mediaDevices || !window.AudioContext || !window.AudioWorkletNode || !window.WebSocket)
      throw Error(
        L('Audio streaming is unavailable in this browser.', 'Streaming ya sauti haipatikani kwenye browser hii.')
      );
    if (
      !studio?.auto &&
      !confirm(
        L(
          'Confirm every participant permits sending microphone audio to the external transcription provider. Drafts remain unverified.',
          'Thibitisha washiriki wote wameruhusu sauti ya maikrofoni kutumwa kwa AI ya nje. Maandishi ni rasimu.'
        )
      )
    )
      return;
    const shared = !!(stream && stream.getAudioTracks().some(t => t.readyState === 'live'));
    const session = {
      shared,
      socket: null,
      mic: null,
      context: null,
      node: null,
      source: null,
      timer: null,
      closed: false,
      stopping: false
    };
    liveSession = session;
    items.clear();
    sequence = 0;
    display();
    start.disabled = true;
    status.textContent = L('Connecting…', 'Inaunganisha…');
    function cleanup(message) {
      if (session.closed) return;
      session.closed = true;
      clearTimeout(session.timer);
      if (session.node) {
        session.node.port.onmessage = null;
        try {
          session.node.disconnect();
        } catch (_) {}
      }
      if (session.source)
        try {
          session.source.disconnect();
        } catch (_) {}
      if (session.context) session.context.close().catch(() => {});
      if (session.mic && !session.shared) session.mic.getTracks().forEach(t => t.stop());
      if (session.socket && session.socket.readyState < 2) session.socket.close();
      if (liveSession === session) liveSession = null;
      start.disabled = false;
      commit.disabled = true;
      stop.disabled = true;
      status.textContent = message;
    }
    session.abort = () => cleanup(L('Stopped; review any draft text.', 'Imesimama; hakiki rasimu iliyobaki.'));
    function sendStop() {
      if (session.closed || session.stopSent) return;
      session.stopSent = true;
      clearTimeout(session.timer);
      if (session.socket?.readyState === WebSocket.OPEN) {
        session.socket.send(
          JSON.stringify({
            type: 'stop'
          })
        );
        status.textContent = L('Finishing transcription…', 'Inakamilisha maandishi…');
        session.timer = setTimeout(
          () =>
            cleanup(L('Final response timed out; review drafts.', 'Muda wa majibu ya mwisho umeisha; hakiki rasimu.')),
          20000
        );
      } else cleanup(L('Disconnected', 'Muunganisho umekatika'));
    }
    session.finish = () => {
      if (session.closed || session.stopping) return;
      session.stopping = true;
      clearTimeout(session.timer);
      commit.disabled = true;
      stop.disabled = true;
      if (session.node) {
        session.node.port.postMessage({
          type: 'flush'
        });
        session.timer = setTimeout(sendStop, 500);
      } else sendStop();
    };
    try {
      session.mic = shared
        ? stream
        : await navigator.mediaDevices.getUserMedia({
            audio: true,
            video: false
          });
      if (session.closed || liveSession !== session) {
        if (!shared) session.mic.getTracks().forEach(t => t.stop());
        return;
      }
      session.context = new AudioContext();
      await session.context.resume();
      await session.context.audioWorklet.addModule('/assets/live-pcm.js?v=5.3.0');
      if (session.closed) return;
      const url = new URL(
        '/cases/' + encodeURIComponent(cid) + '/interviews/' + encodeURIComponent(i) + '/live-transcription',
        location.href
      );
      url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
      session.socket = new WebSocket(url.toString());
      const ws = session.socket;
      ws.binaryType = 'arraybuffer';
      session.timer = setTimeout(() => cleanup(L('Connection timed out', 'Muda wa kuunganisha umekwisha')), 35000);
      ws.onopen = () =>
        ws.send(
          JSON.stringify({
            type: 'start',
            csrf,
            language: language.querySelector('select').value
          })
        );
      ws.onmessage = e => {
        let msg;
        try {
          msg = JSON.parse(e.data);
        } catch (_) {
          return;
        }
        if (msg.type === 'ready') {
          clearTimeout(session.timer);
          if (session.stopping || session.closed) return;
          try {
            session.source = session.context.createMediaStreamSource(session.mic);
            session.node = new AudioWorkletNode(session.context, 'hld-pcm');
            const mutedGain = session.context.createGain();
            mutedGain.gain.value = 0;
            session.source.connect(session.node).connect(mutedGain).connect(session.context.destination);
            session.node.port.onmessage = ev => {
              if (session.closed || ws.readyState !== WebSocket.OPEN) return;
              if (ev.data?.type === 'flushed') {
                clearTimeout(session.timer);
                sendStop();
                return;
              }
              if (ev.data instanceof ArrayBuffer) {
                if (ws.bufferedAmount > 480000) {
                  cleanup(
                    L(
                      'Network too slow; stopped to prevent data loss.',
                      'Mtandao ni wa polepole; streaming imesimamishwa.'
                    )
                  );
                  return;
                }
                ws.send(ev.data);
              }
            };
            session.timer = setTimeout(() => session.finish(), Math.max(1, msg.max_seconds - 1) * 1000);
            status.textContent = L('● Live — drafts are unverified', '● Live — maandishi ni rasimu');
            commit.disabled = false;
            stop.disabled = false;
          } catch (_) {
            cleanup(L('Browser audio setup failed', 'Usanidi wa sauti umeshindwa'));
          }
        } else if (msg.type === 'finished') {
          cleanup(
            L(
              'Final segments received. Review before saving.',
              'Vipande vya mwisho vimepokelewa. Hakiki kabla ya kuhifadhi.'
            )
          );
          studio?.onFinished?.();
        } else if (msg.type === 'finishing') {
          status.textContent = L('Finalizing…', 'Inakamilisha…');
        } else if (msg.type === 'error') {
          cleanup(oneLanguage(msg.message));
        } else if (msg.item_id && ['committed', 'delta', 'completed', 'failed'].includes(msg.type)) {
          const seg = items.get(msg.item_id) || {
            arrival: sequence++,
            text: '',
            final: false,
            failed: false
          };
          if (msg.type === 'committed') seg.order = msg.sequence;
          else if (msg.type === 'delta' && !seg.final) seg.text = (seg.text + msg.delta).slice(0, 30000);
          else if (msg.type === 'completed') {
            seg.text = msg.transcript;
            seg.final = true;
          } else if (msg.type === 'failed') seg.failed = true;
          items.set(msg.item_id, seg);
          display();
          if (studio?.onSegment) Promise.resolve(studio.onSegment(seg)).catch(() => {});
        }
      };
      ws.onerror = () => cleanup(L('Live service connection failed', 'Kuunganisha huduma ya live kumeshindwa'));
      ws.onclose = () => cleanup(L('Connection closed; review any drafts', 'Muunganisho umefungwa; hakiki rasimu'));
    } catch (e) {
      cleanup(L('Microphone or browser unavailable', 'Maikrofoni au browser haipatikani'));
      throw e;
    }
  }
  if (studio) {
    const node = box('stack', drafts);
    node.studioStart = begin;
    return node;
  }
  return panel(
    L('Live Streaming Transcription', 'Maandishi ya moja kwa moja'),
    muted(
      L(
        'Live text is a draft. Start recording first to retain the original clip. Max 5 minutes live / 90 seconds per shared clip.',
        'Maandishi live ni rasimu. Anza kurekodi kwanza ili kuhifadhi faili. Dakika 5 live / sekunde 90 kwa kipande kinachoshirikiwa.'
      )
    ),
    language,
    status,
    box('row', start, commit, stop),
    drafts
  );
}
/* V5 focused interview studio. Live measurements are never used as deception scores. */
let studioActive = null;
window.addEventListener('beforeunload', e => {
  if (studioActive?.hasUnsaved()) {
    e.preventDefault();
    e.returnValue = '';
  }
});
function studioReportPanel(r, cid) {
  const m = r.counts,
    lookup = new Map(r.claims.map(x => [x.id, x])),
    clips = new Map(r.recordings.map(x => [x.id, x]));
  const signalEvents = r.events.filter(x => x.kind === 'signal_sample');
  const measured = [
    ['dbfs', 'dBFS'],
    ['periodic_hz', 'Hz'],
    ['face_movement', L('Face movement', 'Mwendo wa uso')],
    ['eye_open_ratio', L('Eye openness', 'Uwazi wa macho')],
    ['blinks_per_minute', L('Blinks a minute', 'Kupepesa kwa dakika')],
    ['body_movement', L('Body movement %', 'Mwendo wa mwili %')],
    // Recordings made before version 5.3
    ['frame_change', L('Picture change %', 'Mabadiliko ya picha %')],
    ['lip_open_ratio', L('Lips', 'Midomo')],
    ['head_displacement', L('Head', 'Kichwa')],
    ['pose_displacement', L('Posture', 'Mkao')]
  ].filter(([key]) => signalEvents.some(e => key in e.measurements));
  const timeLabel = s => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
  const playback = (e, offset = 0) => {
    const player = el(e.mime.startsWith('video/') ? 'video' : 'audio', 'interview-preview');
    player.controls = true;
    player.src = '/cases/' + cid + '/evidence/' + e.id + '/play';
    player.addEventListener('loadedmetadata', () => {
      player.currentTime = Math.min(offset, player.duration || offset);
    });
    modal(e.filename, player);
  };
  const clipEvents = r.events.filter(x => x.kind === 'clip').sort((a, b) => a.at_seconds - b.at_seconds);
  const eventRow = e => {
    const clip = [...clipEvents].reverse().find(x => x.at_seconds <= e.at_seconds && clips.has(x.evidence_id));
    return box(
      'studio-event',
      muted(timeLabel(e.at_seconds) + ' · ' + e.kind),
      p(e.text || JSON.stringify(e.measurements)),
      clip && e.kind !== 'signal_sample'
        ? btn(L('Play moment', 'Cheza sehemu'), () =>
            playback(clips.get(clip.evidence_id), e.at_seconds - clip.at_seconds)
          )
        : null
    );
  };
  const result = box(
    'studio-report stack',
    h('h2', L('Interview analysis report', 'Ripoti ya mahojiano')),
    h('h3', r.interview.title),
    muted(r.interview.objective),
    box(
      'studio-counts',
      metric(L('Supported', 'Unaoungwa mkono'), m.supported),
      metric(L('Reviewed conflict', 'Ukaguzi: mgongano'), m.contradicted),
      metric(L('Potential conflicts', 'Tofauti zinazowezekana'), m.potential_conflicts),
      metric(L('Unverified', 'Haijahakikiwa'), m.unverified)
    ),
    notice(
      L(
        'Human review required. Voice and visual measurements do not establish lying.',
        'Uhakiki wa binadamu unahitajika. Sauti na mienendo havithibitishi uongo.'
      )
    ),
    h('h3', L('Key findings', 'Matokeo muhimu')),
    r.conflicts.length
      ? r.conflicts.map(x => box('studio-finding', p(say(x, 'finding')), quoted(x), p(say(x, 'question'), 'muted')))
      : muted(L('No conflict matched the limited local rules.', 'Hakuna mgongano uliotambuliwa na kanuni za sasa.')),
    fold(
      L('Reviewed questions & answers', 'Maswali na majibu yaliyohakikiwa'),
      box(
        'stack',
        r.turns.map(x => box('module', h('h3', x.question), p(x.answer)))
      ),
      true
    ),
    fold(
      L('Transcript drafts & marked moments', 'Rasimu na alama za muda'),
      box('stack', r.events.filter(e => e.kind === 'draft' || e.kind === 'mark').map(eventRow))
    ),
    fold(
      L('Signal measurements', 'Vipimo vya sauti na video'),
      box(
        'stack',
        muted(signalEvents.length + ' ' + L('saved samples', 'sampuli zilizohifadhiwa')),
        table(
          [L('Time', 'Muda'), ...measured.map(x => x[1])],
          signalEvents.map(e => [timeLabel(e.at_seconds), ...measured.map(([key]) => e.measurements[key] ?? '—')])
        )
      )
    ),
    fold(
      L('Recordings', 'Rekodi'),
      box(
        'stack',
        r.recordings.map(e =>
          listItem(e.filename, e.recording_role, '', [
            btn(L('Play', 'Cheza'), () => playback(e)),
            ...recordingActions(cid, e).slice(1)
          ])
        )
      )
    ),
    fold(
      L('Possible source matches', 'Vyanzo vinavyoweza kulingana'),
      box(
        'stack',
        muted(
          L(
            'Text matches are retrieval hints; verify source and context.',
            'Ulinganifu wa maandishi ni dokezo; hakiki chanzo na muktadha.'
          )
        ),
        (r.source_matches || []).map(x =>
          box(
            'module',
            p(x.filename),
            muted(lookup.get(x.claim_id)?.text || x.claim_id),
            btn(L('Open source', 'Fungua chanzo'), () =>
              download('/cases/' + cid + '/evidence/' + x.evidence_id + '/download', x.filename)
            )
          )
        )
      )
    ),
    fold(
      L('Case source documents', 'Nyaraka za kesi'),
      box(
        'stack',
        r.evidence.map(e =>
          listItem(e.filename, e.status, '', [
            btn(L('Open source', 'Fungua chanzo'), () =>
              download('/cases/' + cid + '/evidence/' + e.id + '/download', e.filename, {
                kind: 'evidence',
                case_id: cid,
                item_id: e.id
              })
            )
          ])
        )
      )
    ),
    box(
      'row',
      inApp()
        ? null
        : btn(
            L('Print / save PDF', 'Chapisha / hifadhi PDF'),
            () => {
              const root = $('view');
              root.classList.add('studio-print');
              window.print();
              root.classList.remove('studio-print');
            },
            'primary'
          ),
      btn(L('Download Word', 'Pakua Word'), () =>
        download('/cases/' + cid + '/interviews/' + r.interview.id + '/studio-report.docx', 'interview-report.docx', {
          kind: 'interview_report',
          case_id: cid,
          item_id: r.interview.id
        })
      ),
      btn(L('Export data', 'Pakua data'), async () => {
        if (inApp())
          return download('', '', {
            kind: 'interview_data',
            case_id: cid,
            item_id: r.interview.id
          });
        const a = el('a'),
          url = URL.createObjectURL(
            new Blob([JSON.stringify(r, null, 2)], {
              type: 'application/json'
            })
          );
        a.href = url;
        a.download = 'interview-report.json';
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      })
    )
  );
  return result;
}
function focusedStudio(cid, detail, c, cap, answerForm, drawClips, initial, onRecorded) {
  const base = '/cases/' + cid + '/interviews/' + detail.id,
    videoMode = detail.mode === 'video';
  const root = box('studio-v5 ' + (videoMode ? 'with-camera' : 'sound-only')),
    status = h('span', L('Ready', 'Tayari'), 'studio-state'),
    timer = h('strong', '00:00', 'studio-timer'),
    video = el('video', 'studio-camera'),
    overlay = el('canvas', 'studio-overlay'),
    latest = p(L('Transcript will appear here', 'Maandishi yataonekana hapa'), 'studio-caption'),
    service = muted(''),
    saveState = muted(''),
    notes = box('studio-updates'),
    question = box('studio-next'),
    conflict = box('studio-alert'),
    counts = box('studio-counts'),
    reportSlot = box('studio-report-slot'),
    quality = p('', 'studio-quality'),
    levels = p('', 'muted small');
  video.autoplay = true;
  video.playsInline = true;
  video.muted = true;
  const cameraHint = box(
    'studio-camera-hint',
    glyph('video'),
    muted(L('Preview your camera before recording', 'Angalia kamera kabla ya kurekodi'))
  );
  const cameraLabel = muted(L('Rear camera', 'Kamera ya nyuma')),
    cameraError = muted('');
  cameraError.setAttribute('role', 'status');
  let facing = 'environment',
    previewStream = null,
    previewEpoch = 0,
    previewDevice = null,
    previewPending = false,
    preparing = false;
  const pill = box(
    'studio-pill',
    el('span', 'studio-dot'),
    h('span', 'REC', 'studio-pill-state'),
    h('strong', '00:00')
  );
  const camera = box('studio-video', cameraHint, video, overlay, pill, cameraLabel);
  const previewBtn = btn(L('Preview camera', 'Angalia kamera'), async () => previewCamera(facing), 'outline');
  const flip = btn(
    L('Switch camera', 'Badili kamera'),
    async () => previewCamera(facing === 'environment' ? 'user' : 'environment', true),
    'outline'
  );
  const cameraTools = box('studio-camera-tools', previewBtn, flip, cameraError);
  function stopPreview() {
    previewEpoch++;
    previewStream?.getTracks().forEach(t => t.stop());
    previewStream = null;
    previewPending = false;
  }
  function labelCamera(mode, known = true) {
    cameraLabel.textContent = known
      ? mode === 'user'
        ? L('Front camera', 'Kamera ya mbele')
        : L('Rear camera', 'Kamera ya nyuma')
      : L('Camera ready', 'Kamera tayari');
  }
  function constraints(mode, strict = false, device = null) {
    return {
      width: {
        ideal: 1280
      },
      height: {
        ideal: 720
      },
      ...(device
        ? {
            deviceId: {
              exact: device
            }
          }
        : {
            facingMode: strict
              ? {
                  exact: mode
                }
              : {
                  ideal: mode
                }
          })
    };
  }
  async function previewCamera(mode, strict = false) {
    if (running || ending || preparing || previewPending || !alive()) return;
    if (!navigator.mediaDevices?.getUserMedia) throw Error(L('Camera unavailable', 'Kamera haipatikani'));
    const previous = facing,
      hadPreview = !!previewStream;
    stopPreview();
    video.srcObject = null;
    cameraHint.hidden = false;
    previewPending = true;
    const epoch = previewEpoch;
    studioActive = {
      abort: () => {
        stopPreview();
        video.srcObject = null;
        studioActive = null;
      },
      hasUnsaved: () => false
    };
    cameraError.textContent = L('Opening camera…', 'Inafungua kamera…');
    try {
      const incoming = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: constraints(mode, strict)
      });
      if (epoch !== previewEpoch || !alive()) {
        incoming.getTracks().forEach(t => t.stop());
        return;
      }
      previewStream = incoming;
      const settings = incoming.getVideoTracks()[0]?.getSettings?.() || {};
      facing = settings.facingMode || mode;
      previewDevice = settings.deviceId || null;
      labelCamera(facing, !!settings.facingMode || strict);
      video.srcObject = incoming;
      video.play().catch(() => {});
      cameraHint.hidden = true;
      status.textContent = L('Preview', 'Muonekano');
      previewBtn.textContent = L('Refresh preview', 'Onyesha tena');
      cameraError.textContent = '';
    } catch (e) {
      if (epoch !== previewEpoch) return;
      cameraError.textContent = strict
        ? L('Other camera unavailable on this device.', 'Kamera nyingine haipatikani kwenye kifaa hiki.')
        : L('Camera unavailable. Check camera permission.', 'Kamera haipatikani. Kagua ruhusa ya kamera.');
      if (hadPreview && strict) {
        previewPending = false;
        await previewCamera(previous, false);
        cameraError.textContent = L('Could not switch camera.', 'Imeshindikana kubadili kamera.');
      }
    } finally {
      if (epoch === previewEpoch) previewPending = false;
    }
  }
  const role = field('studio_role', L('Recording type', 'Aina ya rekodi'), 'select', {
    options: [
      ['answer', L('Interview', 'Mahojiano')],
      ['baseline', L('Reference sample (optional)', 'Sampuli ya rejea (hiari)')]
    ],
    value: 'answer'
  });
  let clipRole = 'answer';
  const rows = {
    voice: signalRow('voice', L('Voice', 'Sauti')),
    ...(videoMode
      ? {
          face: signalRow('face', L('Face movement', 'Mwendo wa uso'), 25),
          eyes: signalRow('eyes', L('Eyes / blinks', 'Macho / kupepesa')),
          body: signalRow('body', L('Body movement', 'Mwendo wa mwili'), 12)
        }
      : {})
  };
  const signals = box(
    'studio-signals',
    ...Object.values(rows),
    videoMode
      ? muted(
          L(
            'Movement only. It does not show whether someone is telling the truth.',
            'Ni mwendo tu. Hauonyeshi kama mtu anasema kweli.'
          )
        )
      : null
  );
  const meter = videoMode ? cameraMeter(video, overlay, !!cap?.face_on_device) : null;
  let running = false,
    ending = false,
    paused = false,
    started = 0,
    pauseAt = 0,
    pauseTotal = 0,
    clipAt = 0,
    cutTimer = null,
    tickTimer = null,
    ctx = null,
    analyser = null,
    currentSignals = {},
    questions = initial.suggestions || [],
    questionAt = 0,
    loud = [],
    queue = Promise.resolve(),
    failed = [],
    eventPending = [],
    lastSample = -10,
    activeRec = null,
    finishedClip = null,
    wake = null;
  const offset = r => r.events.reduce((n, e) => Math.max(n, e.at_seconds), 0);
  let baseTime = 0;
  const elapsed = () =>
    baseTime + (started ? ((paused ? pauseAt : performance.now()) - started - pauseTotal) / 1000 : 0);
  const periodic = (data, rate) => {
    const a = Array.from(data.filter((_, i) => i % 4 === 0)),
      mean = a.reduce((s, v) => s + v, 0) / a.length;
    for (let i = 0; i < a.length; i++) a[i] -= mean;
    let best = 0,
      lagBest = 0;
    const scores = [];
    for (
      let lag = Math.max(2, Math.floor(rate / 4 / 450));
      lag <= Math.min(a.length / 2, Math.ceil(rate / 4 / 75));
      lag++
    ) {
      let xy = 0,
        xx = 0,
        yy = 0;
      for (let j = 0; j < a.length - lag; j++) {
        const x = a[j],
          y = a[j + lag];
        xy += x * y;
        xx += x * x;
        yy += y * y;
      }
      scores[lag] = xy / Math.sqrt(xx * yy || 1);
      if (scores[lag] > best) {
        best = scores[lag];
        lagBest = lag;
      }
    }
    if (best < 0.75) return null;
    const peak = scores.findIndex(
      (v, i) => i > 0 && v >= Math.max(0.75, best * 0.92) && v >= (scores[i - 1] ?? -1) && v >= (scores[i + 1] ?? -1)
    );
    return Math.round(rate / 4 / (peak > 0 ? peak : lagBest));
  };
  const alive = () => root.isConnected && screen === 'interviews' && selected === cid && activeInterview === detail.id;
  function writeEvent(kind, text = '', measurements = {}, evidence_id = '', at = elapsed()) {
    const data = {
      id: crypto.randomUUID(),
      kind,
      at_seconds: Math.max(0, Math.round(at * 10) / 10),
      text,
      measurements,
      evidence_id
    };
    eventPending.push(data);
    return api(base + '/studio-events', 'POST', data)
      .then(() => {
        eventPending = eventPending.filter(x => x !== data);
      })
      .catch(() => {
        retry.hidden = false;
        saveState.textContent = L(
          'Timeline save failed; retry after recording.',
          'Timeline haijahifadhiwa; jaribu tena.'
        );
      });
  }
  const savedDrafts = new Set();
  async function transcript(seg) {
    if (!alive()) return;
    latest.textContent = seg.text || L('Listening…', 'Inasikiliza…');
    if (seg.final && seg.text && !savedDrafts.has(seg)) {
      savedDrafts.add(seg);
      writeEvent('draft', seg.text.slice(0, 5000));
      if (answerForm) {
        const a = answerForm.querySelector('[name="answer"]');
        if (!a.value) a.value = seg.text.slice(0, 5000);
      }
      const q = await api(base + '/draft-questions', 'POST', {
        text: seg.text.slice(0, 5000),
        language: lang
      }).catch(() => null);
      if (q && alive()) {
        drawNext(q);
        drawConflict(q.conflicts);
      }
    }
  }
  const live = c.external_ai
    ? liveTranscriptionPanel(cid, detail.id, c, answerForm, {
        onSegment: transcript,
        auto: true,
        status: service,
        onFinished: () => {
          if (running && !paused && !ending && alive())
            setTimeout(() => {
              if (running && !paused && !liveSession) live.studioStart().catch(e => (service.textContent = e.message));
            }, 250);
        }
      })
    : null;
  function showState(kind) {
    root.dataset.state = kind;
    status.textContent = {
      ready: L('Ready', 'Tayari'),
      recording: L('Recording', 'Inarekodi'),
      paused: L('Paused', 'Imesitishwa'),
      ended: L('Finished', 'Imekamilika')
    }[kind];
    pill.hidden = kind !== 'recording' && kind !== 'paused';
    pill.children[1].textContent = kind === 'paused' ? L('Paused', 'Imesitishwa') : 'REC';
    if (kind === 'recording') conflict.replaceChildren();
  }
  // Two things that were said do not fit together. The words are a draft and the speaker is not confirmed yet.
  function drawConflict(found) {
    if (!found?.length) return;
    const x = found[0];
    const open = btn('', () =>
      modal(
        L('These statements may not agree', 'Kauli hizi huenda hazikubaliani'),
        box(
          'stack',
          p(say(x, 'finding')),
          quoted(x),
          box('module', muted(L('You can ask', 'Unaweza kuuliza')), p(say(x, 'question'))),
          muted(
            L(
              'These are draft words. Confirm the speaker and the wording after recording.',
              'Haya ni maneno ya rasimu. Thibitisha msemaji na maneno baada ya kurekodi.'
            )
          )
        )
      )
    );
    open.className = 'studio-conflict';
    open.append(
      glyph('info'),
      h(
        'span',
        L('Statements may not agree. See the earlier answer', 'Kauli huenda hazikubaliani. Angalia jibu la awali')
      ),
      glyph('next')
    );
    conflict.replaceChildren(open);
    writeEvent('mark', L('Statements may not agree: ', 'Kauli huenda hazikubaliani: ') + x.quotes.join(' / '));
  }
  function drawNext(r) {
    if (r) {
      questions = r.suggestions || [];
      questionAt = 0;
    }
    const q = questions[questionAt];
    const move = () => {
      questionAt = (questionAt + 1) % Math.max(1, questions.length);
      drawNext();
    };
    question.replaceChildren(
      h('span', L('Suggested question', 'Swali linalopendekezwa'), 'studio-label'),
      p(q ? q.question : L('No suggestion now.', 'Hakuna pendekezo kwa sasa.'), 'studio-question')
    );
    if (!q) return;
    add(
      question,
      box(
        'row',
        btn(
          L('Asked', 'Nimeuliza'),
          async () => {
            if (running) writeEvent('mark', L('Asked: ', 'Swali: ') + q.question);
            const input = answerForm?.querySelector('[name="question"]');
            if (input) input.value = q.question;
            questions.splice(questionAt, 1);
            questionAt = Math.min(questionAt, Math.max(0, questions.length - 1));
            drawNext();
          },
          'primary'
        ),
        questions.length > 1 ? btn(L('Another question', 'Swali lingine'), move) : null
      )
    );
  }
  // Plain words for the person holding the phone; the figures stay in the report.
  function drawQuality(db) {
    loud.push(db);
    if (loud.length < 14) return;
    const top = Math.max(...loud);
    loud = [];
    const [kind, text] =
      top < -52
        ? [
            'bad',
            L('No sound is reaching the phone. Check the microphone.', 'Hakuna sauti inayofika. Kagua maikrofoni.')
          ]
        : top < -36
          ? ['low', L('The sound is low. Move the phone closer.', 'Sauti ni ndogo. Sogeza simu karibu.')]
          : top > -4
            ? [
                'low',
                L(
                  'The sound is too loud. Move the phone back a little.',
                  'Sauti ni kubwa mno. Sogeza simu nyuma kidogo.'
                )
              ]
            : ['good', L('The sound is clear', 'Sauti inasikika vizuri')];
    quality.dataset.level = kind;
    quality.textContent = text;
  }
  drawNext(initial);
  async function refresh() {
    if (!alive()) return;
    const r = await api(base + '/studio-report');
    if (!alive()) return;
    const m = r.counts;
    counts.replaceChildren(
      metric(L('Supported', 'Unaungwa mkono'), m.supported),
      metric(L('Conflicts to review', 'Tofauti'), m.potential_conflicts),
      metric(L('Unverified', 'Haijahakikiwa'), m.unverified)
    );
    notes.replaceChildren();
    add(
      notes,
      h('h3', L('Live updates', 'Taarifa live')),
      r.conflicts.length
        ? r.conflicts
            .slice(-3)
            .map(x => box('studio-finding', p(say(x, 'finding')), quoted(x), muted(say(x, 'question'))))
        : muted(L('No rule-based conflict identified.', 'Hakuna tofauti iliyobainika kwa kanuni.')),
      (r.source_matches || [])
        .slice(-3)
        .map(x => muted(L('Possible document match: ', 'Chanzo kinachoweza kulingana: ') + x.filename))
    );
    return r;
  }
  function enqueueClip(file, at, id) {
    queue = queue.then(async () => {
      saveState.textContent = L('Saving recording…', 'Inahifadhi rekodi…');
      try {
        const f = new FormData();
        f.append('file', file);
        const e = await api(
          '/cases/' + cid + '/evidence?interview_id=' + detail.id + '&recording_role=' + encodeURIComponent(clipRole),
          'POST',
          f
        );
        await writeEvent('clip', '', {}, e.id, at);
        activeClips.delete(id);
        clipStore.remove(id).catch(() => {});
        saveState.textContent = L('Recording saved', 'Rekodi imehifadhiwa');
      } catch (e) {
        failed.push({
          file,
          at,
          id
        });
        retry.hidden = false;
        saveState.textContent = L('Recording not saved — retry required', 'Rekodi haijahifadhiwa — jaribu tena');
      }
    });
    return queue;
  }
  function openClip() {
    if (!running || !stream) return;
    const r = new MediaRecorder(stream, {
        videoBitsPerSecond: 700000,
        audioBitsPerSecond: 64000
      }),
      parts = [];
    activeRec = r;
    recorder = r;
    clipAt = elapsed();
    const at = clipAt,
      id = crypto.randomUUID(),
      name = clipName(r.mimeType || 'audio/webm', videoMode);
    let bytes = 0;
    activeClips.add(id);
    clipStore
      .begin({
        id,
        user: auth.id,
        cid,
        interview: detail.id,
        title: detail.title,
        role: clipRole,
        at: Math.max(0, Math.round(at * 10) / 10),
        name,
        mime: r.mimeType || 'audio/webm',
        created: Date.now()
      })
      .catch(() => {
        service.textContent = L(
          'This device cannot keep a backup copy. Stay on this screen until the recording is saved.',
          'Kifaa hiki hakiwezi kuweka nakala. Baki kwenye ukurasa huu hadi rekodi ihifadhiwe.'
        );
      });
    r.ondataavailable = e => {
      if (e.data.size) {
        parts.push(e.data);
        clipStore.part(id, e.data).catch(() => {});
        bytes += e.data.size;
      }
      if (bytes > 16 * 1024 * 1024 && r.state !== 'inactive') r.stop();
    };
    finishedClip = new Promise(resolve => {
      r.onstop = () => {
        const mime = r.mimeType || parts[0]?.type || 'audio/webm';
        if (parts.length)
          enqueueClip(
            new File(parts, name, {
              type: mime
            }),
            at,
            id
          );
        else activeClips.delete(id);
        if (running && !ending && !paused) {
          try {
            openClip();
          } catch (e) {
            ending = true;
            running = false;
            cleanup();
            saveState.textContent = e.message;
          }
        }
        resolve();
      };
    });
    r.start(1000);
    cutTimer = setTimeout(() => {
      if (r.state !== 'inactive') r.stop();
    }, 60000);
  }
  function tick() {
    if (!running || paused) return;
    const secs = elapsed();
    timer.textContent = pill.lastChild.textContent = clockText(secs);
    if (analyser) {
      const data = new Float32Array(analyser.fftSize);
      analyser.getFloatTimeDomainData(data);
      const rms = Math.sqrt(data.reduce((sum, v) => sum + v * v, 0) / data.length);
      const db = Math.round(20 * Math.log10(Math.max(rms, 0.000001)));
      const hz = db > -55 ? periodic(data, ctx.sampleRate) : null;
      drawQuality(db);
      levels.textContent = db + ' dBFS' + (hz ? ' · ' + hz + ' Hz' : '');
      currentSignals.dbfs = db;
      if (hz !== null) currentSignals.periodic_hz = hz;
      else delete currentSignals.periodic_hz;
      rows.voice.push(Math.max(0, Math.min(1, (db + 60) / 50)));
    }
    if (meter) {
      const m = meter.read(),
        why =
          m.state === 'missing'
            ? L('Not available here', 'Haipatikani hapa')
            : m.state === 'loading'
              ? L('Getting ready…', 'Inaandaliwa…')
              : m.visible
                ? ''
                : L('Face not visible', 'Uso hauonekani');
      rows.face.push(m.face, why);
      rows.eyes.push(
        m.eyes,
        why || (m.blinks === null ? '' : L(m.blinks + ' blinks a minute', 'Mara ' + m.blinks + ' kwa dakika'))
      );
      rows.body.push(m.body, m.shaking ? L('The phone is moving', 'Simu inatikisika') : '');
    }
    if (secs - lastSample >= 15 && Object.keys(currentSignals).length) {
      lastSample = secs;
      const seen = meter?.sample() || {};
      writeEvent(
        'signal_sample',
        '',
        Object.fromEntries(
          Object.entries({ ...currentSignals, ...seen }).map(([k, v]) => [k, Math.round(v * 1000) / 1000])
        )
      );
    }
  }
  function cleanup() {
    stopPreview();
    meter?.stop();
    document.body?.classList.remove('studio-recording');
    clearInterval(tickTimer);
    clearTimeout(cutTimer);
    wake?.release?.().catch(() => {});
    wake = null;
    if (ctx) ctx.close().catch(() => {});
    ctx = null;
    stream?.getTracks().forEach(t => t.stop());
    stream = null;
    video.srcObject = null;
    cameraHint.hidden = false;
    cameraTools.hidden = false;
    recorder = null;
    studioActive = null;
  }
  const start = btn(L('Start recording', 'Anza kurekodi'), async () => begin(), 'primary'),
    pause = btn(L('Pause', 'Sitisha'), async () => {
      if (!running) return;
      if (!paused) {
        paused = true;
        pauseAt = performance.now();
        clearTimeout(cutTimer);
        if (activeRec?.state !== 'inactive') activeRec.stop();
        await finishedClip;
        liveSession?.finish();
        stream?.getTracks().forEach(t => (t.enabled = false));
        showState('paused');
        quality.textContent = '';
        meter?.hold(true);
        setButton(pause, 'play', L('Resume', 'Endelea'));
      } else {
        pauseTotal += performance.now() - pauseAt;
        paused = false;
        stream?.getTracks().forEach(t => (t.enabled = true));
        openClip();
        if (live && cap?.live_transcription_configured && !liveSession) live.studioStart().catch(() => {});
        showState('recording');
        meter?.hold(false);
        setButton(pause, 'pause', L('Pause', 'Sitisha'));
      }
    }),
    end = btn(L('End interview', 'Maliza'), async () => finish(), 'danger'),
    mark = btn(L('Mark', 'Weka alama'), async () => {
      await writeEvent('mark', L('User-marked moment', 'Alama ya mtumiaji'));
      toast(L('Marked at ', 'Alama imewekwa ') + clockText(elapsed()));
    }),
    retry = btn(L('Retry unsaved data', 'Jaribu kuhifadhi tena'), async () => {
      for (const x of failed.splice(0)) enqueueClip(x.file, x.at, x.id);
      await queue;
      for (const x of [...eventPending]) {
        try {
          await api(base + '/studio-events', 'POST', x);
          eventPending = eventPending.filter(e => e !== x);
        } catch (_) {}
      }
      if (!failed.length && !eventPending.length) {
        retry.hidden = true;
        saveState.textContent = L('All queued data saved', 'Data zote zimehifadhiwa');
        if (!running) studioActive = null;
      }
    });
  setButton(start, videoMode ? 'video' : 'audio', L('Start recording', 'Anza kurekodi'));
  setButton(pause, 'pause', L('Pause', 'Sitisha'));
  setButton(end, 'stop', L('End interview', 'Maliza'));
  setButton(mark, 'mark', L('Mark', 'Weka alama'));
  const done = box('studio-done');
  const controls = box('studio-controls', start, pause, end, mark);
  pause.hidden = end.hidden = mark.hidden = retry.hidden = true;
  async function begin() {
    if (running || ending || preparing || previewPending || !alive()) return;
    if (
      !confirm(
        L(
          'Confirm every participant consents to this recording and local visual measurements. If external AI consent was given, microphone audio will also be sent to the configured transcription provider.',
          'Thibitisha ridhaa ya kila mshiriki kwa rekodi na vipimo vya picha. Ikiwa ridhaa ya AI ya nje ipo, sauti itatumwa kwa huduma ya transcription.'
        )
      )
    )
      return;
    if (!navigator.mediaDevices || !window.MediaRecorder)
      throw Error(L('Camera or recording unavailable', 'Kamera au rekodi haipatikani'));
    preparing = true;
    try {
      clipRole = role.querySelector('select').value;
      const old = await api(base + '/studio-report');
      if (failed.length || eventPending.length)
        throw Error(L('Save queued data first', 'Hifadhi data zilizobaki kwanza'));
      baseTime = offset(old) + (old.events.length ? 1 : 0);
      stopPreview();
      video.srcObject = null;
      cameraHint.hidden = false;
      const acquired = await navigator.mediaDevices.getUserMedia({
        audio: true,
        video: videoMode ? constraints(facing, false, previewDevice) : false
      });
      if (!alive()) {
        acquired.getTracks().forEach(t => t.stop());
        return;
      }
      stream = acquired;
      running = true;
      paused = false;
      ending = false;
      document.body?.classList.add('studio-recording');
      started = performance.now();
      pauseTotal = 0;
      lastSample = baseTime - 15;
      studioActive = {
        abort: () => {
          running = false;
          ending = true;
          clearTimeout(cutTimer);
          if (activeRec?.state !== 'inactive') {
            activeRec.onstop = null;
            activeRec.ondataavailable = null;
            activeRec.stop();
          }
          activeClips.clear();
          cleanup();
        },
        suspend: () => {
          // The app left the screen: stop capture at once, keep and send what was recorded.
          const capture = stream;
          finish()
            .then(() =>
              toast(
                L(
                  'Recording ended because the app left the screen.',
                  'Rekodi ilikamilishwa kwa sababu app iliondoka kwenye skrini.'
                )
              )
            )
            .catch(() => {});
          capture?.getTracks().forEach(t => t.stop());
        },
        hasUnsaved: () => failed.length || eventPending.length || running || ending
      };
      try {
        if (videoMode) {
          cameraHint.hidden = true;
          cameraTools.hidden = true;
          const actual = stream.getVideoTracks()[0]?.getSettings?.().facingMode;
          labelCamera(actual || facing, !!actual);
          video.srcObject = stream;
          video.play().catch(() => {});
          meter.start();
        }
        for (const row of Object.values(rows)) row.clear();
        const AC = window.AudioContext || window.webkitAudioContext;
        if (AC) {
          ctx = new AC();
          await ctx.resume();
          analyser = ctx.createAnalyser();
          analyser.fftSize = 1024;
          ctx.createMediaStreamSource(stream).connect(analyser);
        }
        openClip();
        navigator.wakeLock
          ?.request('screen')
          .then(x => {
            if (running) wake = x;
            else x.release();
          })
          .catch(() => {});
        tickTimer = setInterval(tick, 150);
        showState('recording');
        done.replaceChildren();
        advanced.hidden = true;
        start.hidden = true;
        pause.hidden = end.hidden = mark.hidden = false;
        window.scrollTo(0, 0);
        if (live && cap.live_transcription_configured) {
          service.textContent = L('Connecting transcription…', 'Inaunganisha transcript…');
          live.studioStart().catch(e => (service.textContent = e.message));
        } else service.textContent = '';
      } catch (e) {
        running = false;
        cleanup();
        throw e;
      }
    } finally {
      preparing = false;
    }
  }
  async function finish() {
    if (!running || ending) return;
    ending = true;
    running = false;
    clearTimeout(cutTimer);
    if (activeRec && activeRec.state !== 'inactive') activeRec.stop();
    if (finishedClip) await finishedClip;
    if (liveSession) {
      liveSession.finish();
      const t = Date.now();
      while (liveSession && Date.now() - t < 22000) await new Promise(r => setTimeout(r, 250));
      if (liveSession) liveSession.abort();
    }
    await writeEvent('mark', L('Recording ended', 'Rekodi imekamilika'));
    await queue;
    cleanup();
    ending = false;
    showState('ended');
    quality.textContent = '';
    service.textContent = '';
    pause.hidden = end.hidden = mark.hidden = true;
    advanced.hidden = false;
    start.hidden = false;
    setButton(start, videoMode ? 'video' : 'audio', L('New recording', 'Rekodi mpya'));
    if (failed.length || eventPending.length) {
      studioActive = {
        abort: () => {
          activeClips.clear();
          studioActive = null;
        },
        hasUnsaved: () => true
      };
      saveState.textContent = L(
        'Some data not saved. Retry before leaving.',
        'Baadhi ya data haijahifadhiwa. Jaribu tena.'
      );
    }
    await refresh();
    drawClips(await api(base));
    done.replaceChildren(
      h(
        'h2',
        failed.length
          ? L('Recording not sent yet', 'Rekodi bado haijatumwa')
          : L('Recording saved', 'Rekodi imehifadhiwa')
      ),
      p(
        clockText(elapsed()) +
          ' · ' +
          (failed.length
            ? L(
                'It is safe on this device. Send it again when the network is back.',
                'Ipo salama kwenye kifaa hiki. Itume tena mtandao ukirudi.'
              )
            : L('Next, check who said what.', 'Hatua inayofuata: hakiki nani amesema nini.'))
      )
    );
    if (!failed.length) onRecorded?.();
  }
  refresh().catch(() => {});
  const words = live && cap.live_transcription_configured;
  const reviewFold = fold(
    L('Write an answer by hand', 'Andika jibu kwa mkono'),
    box('stack', words ? live : null, answerForm)
  );
  const advanced = fold(L('Recording options', 'Chaguo za rekodi'), role);
  const updates = fold(L('Statements so far', 'Kauli hadi sasa'), box('stack', counts, notes));
  const reportButton = btn(L('Open report', 'Fungua ripoti'), async () => {
    reportSlot.replaceChildren(studioReportPanel(await api(base + '/studio-report'), cid));
    reportSlot.scrollIntoView({ block: 'start', behavior: 'smooth' });
  });
  const head = box('studio-head', box('studio-status', el('span', 'studio-dot'), status), timer);
  showState('ready');
  add(
    root,
    box(
      'studio-main',
      box(
        'studio-stage',
        head,
        h('h2', detail.title, 'studio-title'),
        videoMode ? camera : null,
        videoMode ? cameraTools : null,
        quality,
        signals,
        box('studio-save', saveState, retry)
      ),
      done
    ),
    box(
      'studio-side',
      question,
      words
        ? box(
            'studio-words',
            glyph('words'),
            box('', h('span', L('Live words (draft)', 'Maneno ya sasa (rasimu)'), 'studio-label'), latest, service)
          )
        : null,
      conflict,
      box('studio-more', updates, reviewFold, advanced, fold(L('Sound figures', 'Namba za sauti'), levels)),
      reportButton
    ),
    controls,
    reportSlot
  );
  root.studioRefresh = async r => {
    drawNext(r);
    await refresh();
  };
  return root;
}
async function interviews() {
  const hdr = heading(L('Interviews', 'Mahojiano'), '', [
    selectCase(),
    writeBtn('+ ' + L('New interview', 'Mahojiano mapya'), () => quickInterview('audio', selected), 'primary')
  ]);
  const waiting = await recoveryPanel();
  if (!selected)
    return [
      hdr,
      waiting,
      readonly()
        ? needCase()
        : panel(
            L('Start an interview', 'Anza mahojiano'),
            box(
              'record-launch',
              launchTile(
                'audio',
                'Record audio',
                'Rekodi sauti',
                '',
                '',
                () => quickInterview('audio'),
                'record-audio'
              ),
              launchTile('video', 'Record video', 'Rekodi video', '', '', () => quickInterview('video'), 'record-video')
            )
          )
    ];
  const cid = selected;
  const [inv, c] = await Promise.all([api('/cases/' + cid + '/interviews'), api('/cases/' + cid + '/consents')]);
  const ls = panel(
    L('Interview sessions', 'Vipindi vya mahojiano'),
    inv.length
      ? box(
          'stack',
          inv.map(x =>
            listItem(x.title, x.mode + ' · ' + x.created_at.slice(0, 10), x.objective || '', [
              btn(L('Open', 'Fungua'), () => {
                stopRecording();
                activeInterview = x.id;
                render();
              })
            ])
          )
        )
      : empty(L('No interviews yet.', 'Hakuna mahojiano bado.'))
  );
  if (!activeInterview || !inv.some(x => x.id === activeInterview)) return [hdr, waiting, ls];
  const invId = activeInterview,
    base = '/cases/' + cid + '/interviews/' + invId;
  const [detail, suggestions, cap] = await Promise.all([
    api(base),
    api(base + '/suggestions?language=' + lang),
    api('/api/capabilities')
  ]);
  const turnList = box('stack'),
    suggestionList = box('stack');
  function drawTurns(ddd) {
    turnList.replaceChildren(
      ...ddd.turns.map(t => box('module', h('h3', t.question), p(t.answer), muted('Claim: ' + t.claim_id)))
    );
  }
  let answerForm = null;
  function drawSuggestions(result) {
    suggestionList.replaceChildren(
      muted(result.notice),
      ...result.suggestions.map(x =>
        box(
          'module',
          h('h3', x.question),
          muted(x.reason),
          readonly()
            ? null
            : btn(L('Use question', 'Tumia swali'), () => {
                const q = answerForm?.querySelector('textarea[name="question"]');
                if (q) {
                  q.value = x.question;
                  q.focus();
                }
              })
        )
      )
    );
  }
  if (!readonly())
    answerForm = form(
      [
        field('question', L('Question', 'Swali'), 'textarea', {
          required: true,
          max: 1000
        }),
        field('answer', L('Answer (reviewed text)', 'Jibu (maandishi yaliyohakikiwa)'), 'textarea', {
          required: true,
          max: 5000
        }),
        fold(
          L('Speaker and date (optional)', 'Mhusika na tarehe (hiari)'),
          box(
            'stack',
            field('speaker', L('Speaker label', 'Mhusika'), 'text'),
            field('event_date', L('Event date', 'Tarehe ya tukio'), 'date')
          )
        )
      ],
      L('Save answer & update suggestions', 'Hifadhi jibu na sasisha maswali'),
      async (data, f) => {
        await api(base + '/turns', 'POST', data);
        activeResult = null;
        f.reset();
        const [d, r] = await Promise.all([api(base), api(base + '/suggestions?language=' + lang)]);
        drawTurns(d);
        drawSuggestions(r);
        if (capture?.studioRefresh) await capture.studioRefresh(r);
      }
    );
  drawTurns(detail);
  drawSuggestions(suggestions);
  const clipsList = box('stack');
  function drawClips(current) {
    clipsList.replaceChildren(
      ...(current.recordings?.length
        ? current.recordings.map(e =>
            listItem(e.filename, e.recording_role, e.created_at.slice(0, 19), recordingActions(cid, e))
          )
        : [empty(L('No recordings linked to this interview.', 'Hakuna rekodi zilizounganishwa na mahojiano haya.'))])
    );
  }
  drawClips(detail);
  const clips = box(
    'stack',
    clipsList,
    c.media
      ? btn(L('Compare reference and answers', 'Linganisha rejea na majibu'), async () => {
          const r = await api(base + '/comparison');
          modal(
            L('Recording comparison', 'Ulinganifu wa rekodi'),
            box(
              'stack',
              notice(r.notice),
              table(
                [L('File', 'Faili'), L('Type', 'Aina'), 'dBFS', 'Hz', L('Seconds', 'Sekunde'), 'Δ dBFS', 'Δ Hz'],
                r.clips.map(x => [
                  x.filename,
                  x.recording_role,
                  x.rms_dbfs,
                  x.periodic_hz ?? '—',
                  x.decoded_seconds,
                  x.delta_dbfs ?? '—',
                  x.delta_hz ?? '—'
                ])
              )
            )
          );
        })
      : null
  );
  const external = c.external_ai
    ? writeBtn(L('Request external AI questions', 'Omba maswali ya AI ya nje'), async () => {
        if (
          !confirm(
            L(
              'Send reviewed interview context to the configured provider?',
              'Tuma muktadha wa mahojiano kwa AI ya nje?'
            )
          )
        )
          return;
        const r = await api(base + '/ai-questions', 'POST', {
          language: lang
        });
        if (r.suggestions.length) drawSuggestions(r);
        else toast(r.notice, true);
      })
    : null;
  const back = btn(
    '‹ ' + L('All sessions', 'Vipindi vyote'),
    () => {
      if (studioActive?.hasUnsaved()) {
        toast(L('Finish and save first.', 'Maliza na hifadhi kwanza.'), true);
        return;
      }
      activeInterview = null;
      go('interviews');
    },
    'text-button'
  );
  const context = box(
    'session-context',
    box(
      'stack-tight',
      back,
      h('h1', detail.title),
      muted(
        (cases.find(x => x.id === cid)?.title || '') + ' · ' + (detail.mode === 'video' ? 'Video' : L('Audio', 'Sauti'))
      )
    )
  );
  const briefing = fold(
    L('Interview objective & context', 'Lengo na muktadha'),
    box('stack', p(detail.objective || L('Not specified', 'Halijawekwa')), p(detail.context || '—'))
  );
  const consent = interviewConsent(cid, c);
  const capture =
    readonly() || !c.media
      ? null
      : focusedStudio(cid, detail, c, cap, answerForm, drawClips, suggestions, () => {
          talk?.prepare().catch(e => toast(e.message, true));
          talk?.scrollIntoView({ block: 'start', behavior: 'smooth' });
        });
  const people = capture ? participantsPanel(base, detail, cap, () => talk?.refresh()) : null;
  const talk = c.media
    ? conversationPanel(cid, detail, async () => {
        const [d, r] = await Promise.all([api(base), api(base + '/suggestions?language=' + lang)]);
        drawTurns(d);
        drawSuggestions(r);
        activeResult = null;
        await capture?.studioRefresh(r);
      })
    : null;
  const review = box(
    'stack focus-review',
    panel(L('AI Copilot', 'Msaidizi wa AI'), suggestionList, external),
    panel(L('Review answer', 'Hakiki jibu'), answerForm, fold(L('Saved answers', 'Majibu yaliyohifadhiwa'), turnList))
  );
  const setup = box(
    'session-setup',
    context,
    fold(L('Case details & consent', 'Maelezo na ridhaa'), box('stack', briefing, c.media ? consent : null)),
    c.media ? null : consent
  );
  const extras = box(
    'session-extra',
    capture ? fold(L('Saved answers', 'Majibu yaliyohifadhiwa'), turnList) : null,
    fold(
      L('Interview recordings', 'Rekodi za mahojiano'),
      box(
        'stack',
        clips,
        btn(L('Review recording and audio features', 'Hakiki rekodi na vipimo vya sauti'), () => go('evidence'))
      )
    ),
    fold(L('Other sessions', 'Vipindi vingine'), ls)
  );
  return box(
    'studio-session',
    setup,
    people,
    capture,
    talk,
    capture ? null : fold(L('Manual interview notes', 'Maelezo ya mahojiano'), review),
    extras
  );
}
function analysisResult(r) {
  const b = r.baseline;
  const refs = Object.entries(r.references || {});
  const provider = r.provider || {};
  return box(
    'stack',
    box(
      'metrics',
      metric(L('Statements', 'Kauli'), b.counts.statements),
      metric(L('Potential conflicts', 'Tofauti zinazowezekana'), b.counts.potential_conflicts),
      metric(L('Evidence', 'Ushahidi'), b.counts.evidence)
    ),
    notice(b.assessment),
    panel(
      L('Potential inconsistencies', 'Tofauti zinazohitaji ufafanuzi'),
      b.conflicts.length
        ? b.conflicts.map(c => box('module', h('h3', say(c, 'finding')), quoted(c), p(say(c, 'question'), 'muted')))
        : empty(
            L(
              'No conflict matched the current limited rules. This does not prove consistency.',
              'Hakuna tofauti iliyotambuliwa na sheria za sasa; si uthibitisho wa ulinganifu.'
            )
          )
    ),
    panel(
      L('Specialist modules', 'Vitengo vya uchambuzi'),
      box(
        'module-grid',
        r.modules.map(m =>
          box(
            'module',
            h('h3', m.label),
            p(m.observation),
            p(m.next_step, 'muted small'),
            (m.findings || []).map(f =>
              box(
                'module',
                p(f.quote || f.detail),
                f.quote ? muted(f.detail) : null,
                muted(f.claim_id || f.evidence_id || (f.claim_ids || []).join(' · '))
              )
            )
          )
        )
      )
    ),
    panel(
      L('External AI', 'AI ya nje'),
      tag(provider.mode || r.mode, provider.mode === 'provider' ? 'ok' : 'warn'),
      provider.suggestions
        ? Object.entries(provider.suggestions).map(([k, list]) =>
            box(
              'stack',
              h('h3', k.replaceAll('_', ' ')),
              list.map(x => box('module', p(x.text), muted(x.refs.join(' · '))))
            )
          )
        : p(provider.message || L('Unavailable', 'Haipatikani')),
      provider.notice ? notice(provider.notice) : null
    ),
    panel(
      L('References', 'Marejeo'),
      refs.length
        ? refs.map(([id, ref]) =>
            box(
              'module',
              h('h3', ref.source || ref.kind),
              muted(id + ' · ' + ref.kind + (ref.status ? ' · ' + ref.status : '')),
              ref.quote ? p(ref.quote) : null,
              ref.reference ? muted(ref.reference) : null
            )
          )
        : empty(L('No references', 'Hakuna marejeo'))
    ),
    panel(
      L('Limitations', 'Mipaka'),
      r.limitations.map(x => p('• ' + x)),
      muted('Engine: ' + r.engine_version + ' · Snapshot: ' + r.input_digest.slice(0, 16))
    )
  );
}
async function analysis() {
  const hdr = heading(
    titleFor('analysis'),
    L('Evidence-first analysis across specialist modules.', 'Uchambuzi wa ushahidi kwa vitengo maalumu.'),
    [selectCase()]
  );
  if (!selected) return [hdr, needCase()];
  const cid = selected;
  const c = await api('/cases/' + cid + '/consents');
  const history = await api('/cases/' + cid + '/analyses');
  const action = readonly()
    ? null
    : form(
        [
          field('focus', L('Analysis mode', 'Aina ya uchambuzi'), 'select', {
            options: [
              ['all', L('All specialist modules', 'Vitengo vyote')],
              ['investigation', 'Investigation'],
              ['psychology', 'Psychology'],
              ['spiritual', 'Spiritual reflection'],
              ['reasoning', 'Reasoning'],
              ['research', 'Research'],
              ['interview', 'Interview']
            ],
            value: preferredFocus
          }),
          field(
            'external',
            L('Request external AI (requires recorded consent)', 'Tumia AI ya nje (ridhaa inahitajika)'),
            'checkbox',
            {
              value: false
            }
          )
        ],
        L('Run analysis', 'Fanya uchambuzi'),
        async data => {
          if (data.external && !c.external_ai)
            throw Error(L('Record external AI consent in Evidence.', 'Hifadhi ridhaa ya AI ya nje kwenye Ushahidi.'));
          const r = await api('/cases/' + cid + '/analyse', 'POST', {
            ...data,
            language: lang
          });
          if (selected !== cid || screen !== 'analysis') return;
          activeResult = r;
          render();
        }
      );
  const hist = panel(
    L('Analysis history', 'Historia ya uchambuzi'),
    history.length
      ? history.map(x =>
          listItem(x.kind, x.created_at.slice(0, 19), x.result.engine_version || 'Legacy analysis', [
            btn(L('Open', 'Fungua'), () => {
              if (x.result.engine_version) {
                activeResult = x.result;
                render();
              } else modal(L('Legacy report', 'Ripoti ya awali'), p(JSON.stringify(x.result, null, 2), 'result-text'));
            })
          ])
        )
      : empty(L('No analysis yet.', 'Hakuna uchambuzi bado.'))
  );
  return [
    hdr,
    box(
      'two',
      panel(
        L('Central Intelligence Brain', 'Akili kuu ya mfumo'),
        action || muted(L('Read-only account', 'Akaunti ya kusoma tu')),
        tag(
          c.external_ai
            ? L('External consent recorded', 'Ridhaa ya nje ipo')
            : L('Local processing only', 'Uchambuzi wa ndani tu'),
          c.external_ai ? 'ok' : 'warn'
        ),
        muted(
          L(
            'Local rules and retrieval work without an API key. The model is optional.',
            'Sheria za ndani na retrieval hufanya kazi bila API key. Model ya nje ni hiari.'
          )
        )
      ),
      hist
    ),
    activeResult ? analysisResult(activeResult) : null
  ].filter(Boolean);
}
async function reports() {
  const hdr = heading(
    titleFor('reports'),
    L('Case findings and human review.', 'Matokeo ya kesi na ukaguzi wa binadamu.'),
    [selectCase()]
  );
  if (!selected) return [hdr, needCase()];
  const cid = selected;
  const [r, timeline] = await Promise.all([api('/cases/' + cid + '/report'), api('/cases/' + cid + '/timeline')]);
  return [
    hdr,
    panel(
      r.case.title,
      box(
        'row',
        btn(
          L('Export TXT', 'Pakua TXT'),
          () =>
            download('/cases/' + cid + '/report.txt', 'case-report.txt', {
              kind: 'case_report',
              case_id: cid
            }),
          'primary'
        ),
        inApp() ? null : btn(L('Print / Save PDF', 'Chapisha / PDF'), () => window.print())
      ),
      notice(r.assessment),
      box(
        'metrics',
        metric(L('Statements', 'Kauli'), r.metrics.statements),
        metric(L('Reviewed', 'Zimehakikiwa'), r.summary.reviewed),
        metric(L('Potential conflicts', 'Tofauti'), r.metrics.potential_conflicts)
      )
    ),
    panel(
      L('Case timeline', 'Mpangilio wa matukio'),
      notice(timeline.notice),
      table(
        [L('Reported date', 'Tarehe iliyodaiwa'), L('Speaker', 'Mhusika'), L('Claim', 'Kauli')],
        timeline.dated_claims.map(x => [x.date, x.speaker, x.text])
      ),
      muted(L('Undated claims: ', 'Kauli zisizo na tarehe: ') + timeline.undated_claims.length),
      h('h3', L('Evidence arrival log', 'Rekodi ya kupokea ushahidi')),
      table(
        [L('Source', 'Chanzo'), L('Uploaded', 'Ilipakiwa'), L('Status', 'Hali')],
        timeline.sources.map(x => [x.name, x.uploaded_at, x.status])
      )
    ),
    panel(
      L('Claims', 'Kauli'),
      r.claims.length
        ? table(
            [L('Statement', 'Kauli'), L('Source', 'Chanzo'), L('Review', 'Uhakiki')],
            r.claims.map(c => [c.text, c.source, c.review_status + ' ' + (c.reviewed_reason || '')])
          )
        : empty(L('No statements', 'Hakuna kauli'))
    ),
    panel(
      L('Potential inconsistencies', 'Tofauti zinazowezekana'),
      r.conflicts.length
        ? r.conflicts.map(c =>
            box(
              'module',
              p(say(c, 'finding')),
              quoted(c),
              p(say(c, 'question'), 'muted'),
              muted(c.claim_ids.join(' · '))
            )
          )
        : empty(L('None matched current rules.', 'Hakuna iliyotambuliwa na sheria za sasa.'))
    ),
    panel(
      L('Evidence', 'Ushahidi'),
      r.evidence.length
        ? r.evidence.map(e => listItem(e.filename, e.status, e.sha256))
        : empty(L('No evidence', 'Hakuna ushahidi'))
    ),
    r.latest_analysis
      ? panel(
          L('Last saved analysis', 'Uchambuzi wa mwisho'),
          r.latest_analysis.stale
            ? notice(
                L(
                  'Historical snapshot: case inputs changed. Run analysis again.',
                  'Matokeo ya awali: taarifa za kesi zimebadilika. Fanya uchambuzi tena.'
                )
              )
            : tag(L('Matches current record snapshot', 'Inalingana na rekodi za sasa'), 'ok'),
          muted(r.latest_analysis.created_at + ' · ' + (r.latest_analysis.result.engine_version || 'Legacy')),
          (r.latest_analysis.result.modules || []).map(m =>
            box('module', h('h3', m.label), p(m.observation), muted(m.next_step))
          ),
          btn(L('View full analysis', 'Tazama uchambuzi kamili'), () => {
            activeResult = r.latest_analysis.result.engine_version ? r.latest_analysis.result : null;
            go('analysis');
          })
        )
      : null,
    panel(
      L('Follow-up', 'Hatua zinazofuata'),
      r.follow_up.map(x => p('• ' + x)),
      notice(
        L(
          'No automated finding of guilt or truthfulness.',
          'Hakuna hitimisho la moja kwa moja la hatia au ukweli wa mtu.'
        )
      )
    )
  ];
}
function speakLocal(text) {
  if (!('speechSynthesis' in window))
    throw Error(L('Speech is not supported in this browser.', 'Sauti haipatikani kwenye browser hii.'));
  const voices = speechSynthesis
    .getVoices()
    .filter(v => v.localService && v.lang.toLowerCase().startsWith(lang === 'sw' ? 'sw' : 'en'));
  if (!voices.length)
    throw Error(
      L(
        'No local voice for this language is installed on this device.',
        'Hakuna sauti ya ndani ya lugha hii kwenye kifaa.'
      )
    );
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.voice = voices[0];
  u.lang = voices[0].lang;
  speechSynthesis.speak(u);
}
function dictationControl(input) {
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Speech)
    return muted(
      L('Voice dictation not available in this browser.', 'Kuandika kwa sauti hakupatikani kwenye browser hii.')
    );
  return btn(L('Dictate own question', 'Tamka swali lako'), () => {
    if (
      !confirm(
        L(
          'Use microphone for your own speech only? Your browser may process audio using an online service. Do not dictate sensitive personal data.',
          'Tumia kipaza sauti kwa sauti yako mwenyewe? Browser inaweza kutumia huduma ya mtandaoni. Usitamke data nyeti.'
        )
      )
    )
      return;
    const recognition = new Speech();
    recognition.lang = lang === 'sw' ? 'sw-TZ' : 'en-US';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognition.onresult = e => {
      input.value += (input.value ? ' ' : '') + e.results[0][0].transcript;
    };
    recognition.onerror = () => toast(L('Dictation unavailable.', 'Kuandika kwa sauti kumeshindikana.'), true);
    recognition.start();
  });
}
async function chat() {
  const ls = await api('/api/chats');
  if (activeChat && !ls.some(c => c.id === activeChat)) activeChat = null;
  const create = writeBtn(
    '+ ' + L('New chat', 'Mazungumzo mapya'),
    () =>
      modal(
        L('New conversation', 'Mazungumzo mapya'),
        form(
          [
            field('title', L('Title', 'Jina'), 'text', {
              required: true,
              value: L('New conversation', 'Mazungumzo mapya')
            }),
            field('case_id', L('Link case (optional)', 'Unganisha kesi (hiari)'), 'select', {
              options: [['', L('General knowledge', 'Maarifa ya jumla')], ...cases.map(c => [c.id, c.title])],
              value: selected || ''
            })
          ],
          L('Create', 'Unda'),
          async data => {
            const r = await api('/api/chats', 'POST', {
              title: data.title,
              case_id: data.case_id || null
            });
            activeChat = r.id;
            closeModal();
            render();
          }
        )
      ),
    'primary'
  );
  const sidebar = panel(
    L('Conversations', 'Mazungumzo'),
    create,
    ls.length
      ? ls.map(c =>
          listItem(
            c.title,
            c.case_id ? L('Case linked', 'Kesi imeunganishwa') : L('General', 'Jumla'),
            '',
            [
              btn(L('Open', 'Fungua'), () => {
                activeChat = c.id;
                render();
              }),
              writeBtn(
                '×',
                async () => {
                  if (confirm(L('Delete chat?', 'Futa mazungumzo?'))) {
                    await api('/api/chats/' + c.id, 'DELETE');
                    activeChat = null;
                    render();
                  }
                },
                'danger'
              )
            ].filter(Boolean),
            'chat'
          )
        )
      : empty(L('Start a conversation', 'Anza mazungumzo'))
  );
  if (!activeChat)
    return [
      heading(titleFor('chat'), L('Ask questions and review references.', 'Uliza maswali na hakiki marejeo.')),
      box(
        'two',
        sidebar,
        panel(
          L('Hugo AI', 'Hugo AI'),
          p(
            L(
              'Local knowledge retrieval is available. A live model requires configuration and case-linked external consent.',
              'Maarifa ya ndani yanapatikana. Model hai inahitaji usanidi na ridhaa ya nje iliyounganishwa na kesi.'
            )
          ),
          create ? btn(L('Start conversation', 'Anza mazungumzo'), () => create.click(), 'primary') : null
        )
      )
    ];
  const id = activeChat;
  const c = await api('/api/chats/' + id);
  const messages = c.messages.map(m =>
    box(
      'stack-tight',
      box(
        'row',
        muted(m.role === 'user' ? auth.username : 'Hugo AI'),
        m.role === 'assistant' ? btn(L('Listen', 'Sikiliza'), () => speakLocal(m.text), 'text-button') : null
      ),
      p(m.text, 'bubble ' + m.role)
    )
  );
  const sendForm = readonly()
    ? null
    : form(
        [
          field('text', L('Your question', 'Swali lako'), 'textarea', {
            required: true,
            max: 4000
          }),
          c.case_id
            ? field(
                'external',
                L('Use external AI with case consent', 'Tumia AI ya nje kwa ridhaa ya kesi'),
                'checkbox',
                {
                  value: false
                }
              )
            : null
        ],
        L('Send', 'Tuma'),
        async data => {
          await api('/api/chats/' + id + '/messages', 'POST', {
            text: data.text,
            external: !!data.external,
            language: lang
          });
          if (activeChat === id && screen === 'chat') render();
        }
      );
  if (sendForm) sendForm.append(dictationControl(sendForm.querySelector('textarea')));
  return [
    heading(
      titleFor('chat'),
      L('Knowledge retrieval and case-aware dialogue.', 'Maarifa na mazungumzo yenye muktadha wa kesi.')
    ),
    box(
      'two',
      sidebar,
      panel(
        c.title,
        tag(
          c.case_id ? L('Case memory enabled', 'Kumbukumbu ya kesi ipo') : L('General knowledge', 'Maarifa ya jumla')
        ),
        box('thread', messages.length ? messages : empty(L('Ask your first question.', 'Uliza swali lako la kwanza.'))),
        sendForm
      )
    )
  ];
}
async function revisionModal(source) {
  const old = await api('/api/knowledge/' + source.id);
  const versions = await api('/api/knowledge/' + source.id + '/versions');
  const fields = [
    field('title', L('Title', 'Jina'), 'text', {
      value: old.title,
      required: true
    }),
    field('domain', L('Domain', 'Taaluma'), 'text', {
      value: old.domain,
      required: true
    }),
    field('reference', L('Reference', 'Rejea'), 'text', {
      value: old.reference,
      required: true
    }),
    field('license', L('Rights / license', 'Haki / leseni'), 'text', {
      value: old.license,
      required: true
    }),
    field('content', L('Content', 'Maandishi'), 'textarea', {
      value: old.content,
      required: true,
      max: 150000
    })
  ];
  modal(
    L('Revise knowledge source', 'Sahihisha chanzo'),
    box(
      'stack',
      form(fields, L('Save revision for approval', 'Hifadhi toleo la kuhakiki'), async data => {
        await api('/api/knowledge/' + source.id, 'PUT', data);
        closeModal();
        render();
      }),
      h('h3', L('Previous versions', 'Matoleo ya awali')),
      versions.map(v =>
        listItem('v' + v.version, v.created_at.slice(0, 19), '', [
          btn(L('Restore as pending', 'Rudisha kwa uhakiki'), async () => {
            if (
              confirm(L('Restore this version and require renewed approval?', 'Rudisha toleo hili likihakikiwa tena?'))
            ) {
              await api('/api/knowledge/' + source.id + '/restore/' + v.id, 'POST', {});
              closeModal();
              render();
            }
          })
        ])
      )
    )
  );
}
async function knowledgeView() {
  const list = await api('/api/knowledge');
  const domainOptions = [
    'Investigation',
    'Psychology',
    'Spiritual',
    'Cognitive',
    'Behavioural',
    'Forensic',
    'Reasoning',
    'Linguistic',
    'Memory',
    'Ethics'
  ];
  const addSource =
    auth.role === 'admin'
      ? btn(
          '+ ' + L('Add source', 'Ongeza chanzo'),
          () =>
            modal(
              L('Add knowledge source', 'Ongeza chanzo cha maarifa'),
              form(
                [
                  field('title', L('Title', 'Jina'), 'text', {
                    required: true
                  }),
                  field('domain', L('Domain', 'Taaluma'), 'select', {
                    options: domainOptions
                  }),
                  field('reference', L('Reference / URL', 'Rejea / URL'), 'text', {
                    required: true
                  }),
                  field('license', L('Rights / license', 'Haki / leseni'), 'text', {
                    required: true
                  }),
                  field('content', L('Licensed text', 'Maandishi yaliyoidhinishwa'), 'textarea', {
                    required: true,
                    max: 150000
                  })
                ],
                L('Add pending source', 'Ongeza chanzo cha kuhakiki'),
                async data => {
                  await api('/api/knowledge', 'POST', data);
                  closeModal();
                  render();
                }
              )
            ),
          'primary'
        )
      : null;
  const results = box('stack');
  const searchForm = form(
    [
      field('q', L('Search knowledge', 'Tafuta maarifa'), 'text', {
        required: true,
        max: 2000
      })
    ],
    L('Search', 'Tafuta'),
    async data => {
      const res = await api('/api/knowledge/search/query?q=' + encodeURIComponent(data.q));
      results.replaceChildren(
        ...(res.length
          ? res.map(k =>
              box('module', h('h3', k.title), p(k.content), muted(k.reference + ' · ' + k.status + ' · ' + k.id))
            )
          : [empty(L('No matches', 'Hakuna matokeo'))])
      );
    }
  );
  return [
    heading(
      titleFor('knowledge'),
      L('Original starter notes and reviewed sources.', 'Maarifa ya kuanzia na vyanzo vilivyohakikiwa.'),
      [addSource]
    ),
    notice(
      L(
        'Starter notes are not expert-reviewed. Only approved or starter sources are retrieved.',
        'Maarifa ya kuanzia bado hayajahakikiwa na wataalamu. Retrieval hutumia vyanzo vilivyoidhinishwa au vya kuanzia.'
      )
    ),
    panel(L('Knowledge search', 'Tafuta maarifa'), searchForm, results),
    panel(
      L('Source registry', 'Orodha ya vyanzo'),
      list.map(s =>
        listItem(
          s.title,
          s.domain + ' · ' + s.status + ' · v' + s.version,
          s.reference,
          [
            btn(L('View', 'Tazama'), async () => {
              const r = await api('/api/knowledge/' + s.id);
              modal(
                r.title,
                box('stack', tag(r.status), p(r.content, 'result-text'), muted(r.license), muted(r.reference))
              );
            }),
            auth.role === 'admin' ? btn(L('Versions', 'Matoleo'), () => revisionModal(s)) : null,
            auth.role === 'admin'
              ? btn(L('Review', 'Hakiki'), () =>
                  modal(
                    L('Review source', 'Hakiki chanzo'),
                    form(
                      [
                        field('status', L('Status', 'Hali'), 'select', {
                          options: ['pending', 'approved', 'retired'],
                          value: s.status === 'starter' ? 'pending' : s.status
                        })
                      ],
                      L('Save', 'Hifadhi'),
                      async data => {
                        await api('/api/knowledge/' + s.id + '/status', 'POST', data);
                        closeModal();
                        render();
                      }
                    )
                  )
                )
              : null
          ].filter(Boolean),
          '▥'
        )
      )
    )
  ];
}
async function account() {
  return [
    heading(titleFor('account'), auth.username + ' · ' + auth.role),
    box(
      'two',
      panel(
        L('Preferences', 'Mipangilio'),
        box(
          'row',
          btn(L('Switch language', 'Badilisha lugha'), switchLanguage),
          btn(L('Light / dark theme', 'Mwonekano mweupe / mweusi'), () => {
            const root = document.documentElement;
            root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
            localStorage.setItem('tia-theme', root.dataset.theme);
          })
        ),
        p(
          L(
            'Install from your browser menu using Add to Home Screen or Install App.',
            'Sakinisha kupitia menyu ya browser kwa Add to Home Screen au Install App.'
          )
        )
      ),
      panel(
        L('Security', 'Usalama'),
        btn(L('Change password', 'Badili nenosiri'), () =>
          modal(
            L('Change password', 'Badili nenosiri'),
            form(
              [
                field('current_password', L('Current password', 'Nenosiri la sasa'), 'password', {
                  required: true,
                  max: 200
                }),
                field('password', L('New password (12+ characters)', 'Nenosiri jipya (herufi 12+)'), 'password', {
                  required: true,
                  max: 200
                })
              ],
              L('Save password', 'Hifadhi nenosiri'),
              async data => {
                await api('/api/auth/password', 'POST', data);
                closeModal();
                toast(L('Password changed', 'Nenosiri limebadilishwa'));
              }
            )
          )
        ),
        btn(
          L('Enable authenticator MFA', 'Washa MFA'),
          async () => {
            const r = await api('/api/auth/mfa/start', 'POST', {});
            modal(
              L('Set up authenticator', 'Weka uthibitishaji'),
              box(
                'stack',
                p(
                  L(
                    'Add this secret manually to your authenticator as a time-based code. Keep it private.',
                    'Weka siri hii kwenye authenticator ya TOTP. Itunze kwa faragha.'
                  )
                ),
                p(r.secret, 'result-text'),
                form(
                  [
                    field('code', L('6-digit code', 'Namba 6'), 'text', {
                      required: true,
                      max: 6
                    })
                  ],
                  L('Verify', 'Thibitisha'),
                  async data => {
                    await api('/api/auth/mfa/confirm', 'POST', data);
                    closeModal();
                    toast(L('MFA enabled', 'MFA imewashwa'));
                  }
                )
              )
            );
          },
          'outline'
        )
      )
    )
  ];
}
async function adminView() {
  if (auth.role !== 'admin') return notice(L('Administrator required', 'Msimamizi anahitajika'));
  const [sys, users, audit, evals, cap] = await Promise.all([
    api('/api/admin/system'),
    api('/api/admin/users'),
    api('/api/admin/audit'),
    api('/api/admin/evaluations'),
    api('/api/capabilities')
  ]);
  const create = btn(
    '+ ' + L('Create user', 'Unda mtumiaji'),
    () =>
      modal(
        L('New account', 'Akaunti mpya'),
        form(
          [
            field('username', L('Username', 'Jina la mtumiaji'), 'text', {
              required: true,
              max: 64
            }),
            field('password', L('Temporary password (12+)', 'Nenosiri la muda (12+)'), 'password', {
              required: true,
              max: 200
            }),
            field('role', L('Role', 'Jukumu'), 'select', {
              options: ['analyst', 'viewer', 'admin']
            })
          ],
          L('Create', 'Unda'),
          async data => {
            await api('/api/admin/users', 'POST', data);
            closeModal();
            render();
          }
        )
      ),
    'primary'
  );
  const ev = evals[0]?.result;
  const rows = users.map(u => {
    if (u.id === auth.id) return [u.username, u.role, u.active ? 'Active' : 'Disabled', tag('Current account')];
    const toggle = btn(u.active ? L('Disable', 'Zima') : L('Enable', 'Washa'), async () => {
      await api('/api/admin/users/' + u.id + '/toggle', 'POST', {});
      render();
    });
    const reset = btn(L('Reset password', 'Weka nenosiri jipya'), () =>
      modal(
        L('Reset account', 'Weka upya akaunti'),
        form(
          [
            field('password', L('New temporary password (12+)', 'Nenosiri jipya (12+)'), 'password', {
              required: true
            })
          ],
          L('Reset password and MFA', 'Weka upya nenosiri na MFA'),
          async data => {
            await api('/api/admin/users/' + u.id + '/reset', 'POST', data);
            closeModal();
            render();
          }
        )
      )
    );
    return [u.username, u.role, u.active ? 'Active' : 'Disabled', box('row', toggle, reset)];
  });
  return [
    heading(
      titleFor('admin'),
      L('Users, system configuration and engineering checks.', 'Watumiaji, usanidi wa mfumo na majaribio.')
    ),
    box(
      'metrics',
      metric(L('Engine', 'Injini'), sys.engine),
      metric(L('Database', 'Hifadhidata'), sys.database),
      metric(L('Provider', 'AI provider'), sys.provider_configured ? L('Configured', 'Imewekwa') : L('Local', 'Ndani'))
    ),
    panel(
      L('Model & modules', 'Model na vitengo'),
      p(sys.provider_model),
      box(
        'row',
        Object.values(sys.modules).map(m => tag(m, 'ok'))
      ),
      p(
        Object.entries(sys.media_tools)
          .map(([k, v]) => k + ': ' + (v ? 'available' : 'unavailable'))
          .join(' · '),
        'muted small'
      ),
      notice(
        L(
          'Provider configuration is not evidence of a successful live request.',
          'Usanidi wa provider si uthibitisho wa ombi hai lililofaulu.'
        )
      )
    ),
    panel(
      L('User management', 'Usimamizi wa watumiaji'),
      create,
      table([L('Username', 'Jina'), L('Role', 'Jukumu'), L('Status', 'Hali'), L('Actions', 'Vitendo')], rows)
    ),
    panel(
      L('Human Intelligence Research Lab', 'Maabara ya utafiti wa akili'),
      notice(
        L(
          'Engineering checks only; no scientifically validated lie classifier.',
          'Majaribio ya kiufundi tu; hakuna model iliyothibitishwa ya kutambua uongo.'
        )
      ),
      table(
        [L('Capability', 'Uwezo'), L('Configuration', 'Usanidi')],
        [
          ['Local audio', String(cap.local_audio)],
          ['Video frame motion', String(cap.vision.frame_motion)],
          ['Face landmarks', String(cap.vision.face_landmarks)],
          ['Pose landmarks', String(cap.vision.pose_landmarks)],
          ['External transcription', String(cap.external_transcription)],
          ['Live transcription (configured)', String(cap.live_transcription_configured)]
        ]
      ),
      btn(L('Open knowledge registry', 'Fungua maktaba ya maarifa'), () => go('knowledge'))
    ),
    panel(
      L('Regression evaluation', 'Majaribio ya regression'),
      btn(
        L('Run evaluation', 'Endesha majaribio'),
        async () => {
          await api('/api/admin/evaluate', 'POST', {});
          render();
        },
        'primary'
      ),
      ev
        ? box(
            'stack',
            p(ev.passed + '/' + ev.total + ' — ' + ev.scope),
            ev.results.map(r => listItem(r.name, r.passed ? 'PASS' : 'FAIL'))
          )
        : empty(L('No evaluation run yet.', 'Hakuna jaribio lililoendeshwa.'))
    ),
    panel(
      L('Audit activity', 'Historia ya shughuli'),
      audit.length
        ? table(
            [L('Action', 'Kitendo'), L('Subject', 'Rejea'), L('Date', 'Tarehe')],
            audit.slice(0, 50).map(a => [a.action, a.subject || '—', a.created_at.slice(0, 19)])
          )
        : empty(L('No audit events', 'Hakuna shughuli'))
    )
  ];
}
const views = {
  commercial: commercialView,
  team: teamView,
  dashboard,
  chat,
  cases: investigations,
  interviews,
  evidence: evidenceView,
  analysis,
  reports,
  knowledge: knowledgeView,
  account,
  admin: adminView
};
async function switchLanguage() {
  stopRecording();
  lang = lang === 'sw' ? 'en' : 'sw';
  refreshUpdateNotice();
  localStorage.setItem('tia-language', lang);
  if (auth) {
    await api('/api/auth/language', 'POST', {
      language: lang
    });
    render();
  } else translateLogin();
}
$('loginForm').addEventListener('submit', e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.currentTarget));
  act(async () => {
    const error = $('loginError');
    error.hidden = true;
    try {
      await api('/api/auth/login', 'POST', data);
      await start();
    } catch (err) {
      const message = err.message || String(err);
      if (message.includes('Authenticator code')) {
        $('otpDetails').open = true;
        error.textContent = L('Enter a valid authenticator code.', 'Weka namba sahihi ya uthibitishaji.');
        $('loginOtp').focus();
      } else
        error.textContent =
          message === 'Incorrect credentials'
            ? L('Incorrect username or password.', 'Jina la mtumiaji au nenosiri si sahihi.')
            : L('Unable to sign in. Please try again.', 'Imeshindikana kuingia. Jaribu tena.');
      error.hidden = false;
    }
  }, $('signIn'));
});
$('passwordToggle').onclick = () => passwordVisibility($('loginPassword').type === 'password');
$('drawerScrim').onclick = () => drawer(false);
window.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('drawerScrim').hidden) drawer(false);
});
$('loginLanguage').onclick = () => switchLanguage();
$('language').onclick = () => act(switchLanguage);
$('logout').onclick = () =>
  act(async () => {
    await api('/api/auth/logout', 'POST', {});
    showLogin();
  });
$('menu').onclick = toggleDrawer;
$('closeDialog').onclick = closeModal;
document.documentElement.dataset.theme = localStorage.getItem('tia-theme') || 'dark';
window.addEventListener('offline', () => {
  $('connection').textContent = '● Offline';
  toast(
    L(
      'Server connection lost. Private data is not cached.',
      'Muunganisho umekatika. Data binafsi haihifadhiwi kwenye cache.'
    ),
    true
  );
});
window.addEventListener('online', () => {
  $('connection').textContent = '● Online';
});
window.addEventListener('pagehide', () => {
  if (studioActive?.suspend) studioActive.suspend();
  else if (!studioActive && recorder?.state === 'recording') recorder.stop();
  else stopRecording();
});
if ('serviceWorker' in navigator)
  navigator.serviceWorker
    .register('/assets/sw.js', {
      scope: '/'
    })
    .catch(() => {});
start().catch(() => showLogin());
$('webUpdateReload').onclick = applyWebUpdate;
if (typeof window.setInterval === 'function') {
  checkWebUpdate();
  window.setInterval(checkWebUpdate, 60000);
  window.addEventListener('focus', checkWebUpdate);
  window.addEventListener('online', checkWebUpdate);
}
function registrationFields(v = {}) {
  return [
    field('name', L('Name / organization', 'Jina / taasisi'), 'text', {
      required: true,
      max: 150,
      value: v.organization || v.name || ''
    }),
    field('kind', L('Account type', 'Aina ya akaunti'), 'select', {
      options: [
        ['company', L('Company', 'Kampuni')],
        ['institution', L('Institution', 'Taasisi')],
        ['individual', L('Individual (one user)', 'Binafsi (mtumiaji mmoja)')]
      ],
      value: v.kind || 'company'
    }),
    field('contact', L('Email or phone', 'Barua pepe au simu'), 'text', {
      required: true,
      max: 150,
      value: v.contact || ''
    }),
    field('username', L('Admin username', 'Jina la admin'), 'text', {
      required: true,
      max: 64
    }),
    field('password', L('Password (12+ characters)', 'Nenosiri (herufi 12+)'), 'password', {
      required: true,
      max: 200
    })
  ];
}
function accessRequest() {
  const terms = box(
    'row',
    field('terms', L('I accept the terms of use', 'Nakubali masharti ya matumizi'), 'checkbox', {
      required: true
    }),
    add(
      Object.assign(el('a', 'text-link', L('Read the terms', 'Soma masharti')), {
        href: '/terms'
      })
    )
  );
  modal(
    L('Request a demo', 'Omba demo'),
    form(
      [
        field('kind', L('Who will use it?', 'Nani atatumia?'), 'select', {
          options: [
            ['company', L('Company', 'Kampuni')],
            ['institution', L('Institution', 'Taasisi')],
            ['individual', L('Individual professional', 'Mtu binafsi / mtaalamu')]
          ],
          value: 'company'
        }),
        field(
          'organization',
          L('Organization (leave blank if individual)', 'Taasisi (acha wazi kama ni binafsi)'),
          'text',
          {
            max: 150
          }
        ),
        field('name', L('Your full name', 'Jina lako kamili'), 'text', {
          required: true,
          max: 150
        }),
        field('contact', L('Phone / WhatsApp or email', 'Simu / WhatsApp au barua pepe'), 'text', {
          required: true,
          max: 150
        }),
        field('purpose', L('What will you use it for?', 'Utatumia kwa kazi gani?'), 'textarea', {
          required: true,
          max: 2000,
          placeholder: L(
            'e.g. Internal audit interviews at our branches',
            'Mf. Mahojiano ya ukaguzi wa ndani kwenye matawi yetu'
          )
        }),
        terms
      ],
      L('Send request', 'Tuma ombi'),
      async data => {
        await api('/api/access-requests', 'POST', data);
        modal(
          L('Request received', 'Ombi limepokelewa'),
          p(L('HUGO TECH will review it and contact you.', 'HUGO TECH italipitia na kuwasiliana nawe.'))
        );
      }
    )
  );
}
$('registerLink').onclick = accessRequest;
const planOptions = ['Personal', 'Professional', 'Business', 'Enterprise'];
const today = () => new Date().toISOString().slice(0, 10);
const daysLeft = o => (o.expires_on ? Math.round((Date.parse(o.expires_on) - Date.parse(today())) / 86400000) : null);
const kindName = k =>
  ({
    company: L('Company', 'Kampuni'),
    institution: L('Institution', 'Taasisi'),
    individual: L('Individual', 'Binafsi')
  })[k] || k;
const roleName = r =>
  ({
    org_admin: L('Administrator', 'Admin wa taasisi'),
    branch_manager: L('Branch manager', 'Meneja wa tawi'),
    department_manager: L('Department manager', 'Meneja wa kitengo'),
    investigator: L('Investigator', 'Mpelelezi'),
    analyst: L('Analyst', 'Mchambuzi'),
    reviewer: L('Reviewer', 'Mhakiki'),
    viewer: L('Viewer', 'Msomaji')
  })[r] || r;
const eventName = a =>
  ({
    login: L('Signed in', 'Ameingia'),
    logout: L('Signed out', 'Ametoka'),
    terms_accepted: L('Accepted the terms', 'Amekubali masharti'),
    case_created: L('Created a case', 'Ameunda kesi'),
    case_updated: L('Edited a case', 'Amehariri kesi'),
    case_deleted: L('Deleted a case', 'Amefuta kesi'),
    interview_created: L('Started an interview', 'Ameanza mahojiano'),
    evidence_uploaded: L('Uploaded a file', 'Amepakia faili'),
    report_read: L('Opened a report', 'Amefungua ripoti'),
    password_changed: L('Changed password', 'Amebadili nenosiri'),
    organization_registered: L('Account registered', 'Akaunti imesajiliwa'),
    member_created_by_platform: L('Added by HUGO TECH', 'Ameongezwa na HUGO TECH'),
    member_status_by_platform: L('Status changed by HUGO TECH', 'Hali imebadilishwa na HUGO TECH'),
    member_role_changed_by_platform: L('Role changed by HUGO TECH', 'Jukumu limebadilishwa na HUGO TECH'),
    password_reset_by_platform: L('Password reset by HUGO TECH', 'Nenosiri limewekwa upya na HUGO TECH')
  })[a] || a.replace(/_/g, ' ');
const money = (minor, currency) =>
  currency +
  ' ' +
  (currency === 'TZS' ? minor : minor / 100).toLocaleString('en-US', {
    maximumFractionDigits: 2
  });
const when = t =>
  t
    ? new Date(t).toLocaleString('en-GB', {
        dateStyle: 'medium',
        timeStyle: 'short'
      })
    : '—';
// Exact minor units from a typed amount, without floating point leftovers.
const minorUnits = (value, currency) => Math.round(Number(value || 0) * (currency === 'TZS' ? 1 : 100));
function subscriptionState(o) {
  const n = daysLeft(o);
  if (o.status === 'pending') return ['pending', L('Awaiting activation', 'Inasubiri kuwashwa'), 'warn'];
  if (o.status === 'suspended') return ['suspended', L('Suspended', 'Imesimamishwa'), 'bad'];
  if (n !== null && n < 0) return ['expired', L('Expired', 'Imeisha'), 'bad'];
  if (n !== null && n <= 14)
    return ['ending', n === 0 ? L('Ends today', 'Inaisha leo') : L(n + ' days left', 'Zimebaki siku ' + n), 'warn'];
  return ['active', L('Active', 'Hai'), 'ok'];
}
function openCustomer(id) {
  activeCustomer = id;
  go('commercial');
}
function renewModal(o) {
  modal(
    L('Renew subscription', 'Ongeza muda') + ' · ' + o.name,
    form(
      [
        field('months', L('Period', 'Muda'), 'select', {
          options: [
            [1, L('1 month', 'Mwezi 1')],
            [3, L('3 months', 'Miezi 3')],
            [6, L('6 months', 'Miezi 6')],
            [12, L('1 year', 'Mwaka 1')],
            [24, L('2 years', 'Miaka 2')]
          ],
          value: 1
        }),
        field('plan', L('Package', 'Kifurushi'), 'select', {
          options: planOptions,
          value: o.plan
        }),
        field(
          'amount',
          L('Amount paid (leave blank if free or unpaid)', 'Kiasi kilicholipwa (acha wazi kama ni bure au hajalipa)'),
          'number'
        ),
        field('currency', L('Currency', 'Sarafu'), 'select', {
          options: ['TZS', 'USD', 'EUR']
        }),
        field('reference', L('Payment reference', 'Rejea ya malipo'), 'text', {
          max: 120
        })
      ],
      L('Renew and activate', 'Ongeza muda na washa'),
      async data => {
        const r = await api('/api/commercial/organizations/' + o.id + '/renew', 'POST', {
          months: Number(data.months),
          plan: data.plan,
          amount_minor: minorUnits(data.amount, data.currency),
          currency: data.currency,
          reference: data.reference
        });
        closeModal();
        toast(L('Active until ', 'Itatumika hadi ') + r.expires_on);
        render();
      }
    )
  );
}
async function setCustomerStatus(o, status) {
  if (
    status === 'suspended' &&
    !confirm(
      L(
        'Suspend this customer? All their users will be signed out.',
        'Simamisha mteja huyu? Watumiaji wake wote wataondolewa kwenye mfumo.'
      )
    )
  )
    return;
  await api('/api/commercial/organizations/' + o.id, 'PATCH', {
    status,
    plan: o.plan,
    expires_on: o.expires_on || ''
  });
  render();
}
async function commercialView() {
  if (activeCustomer) return customerView(activeCustomer);
  const [rows, requests, income] = await Promise.all([
    api('/api/commercial/organizations'),
    api('/api/commercial/requests'),
    api('/api/commercial/revenue')
  ]);
  const newCustomer = (from = null) =>
    modal(
      L('New customer', 'Mteja mpya'),
      form(registrationFields(from || {}), L('Create', 'Unda'), async data => {
        const made = await api('/api/commercial/organizations', 'POST', data);
        if (from)
          await api('/api/commercial/requests/' + from.id, 'PATCH', {
            status: 'approved'
          });
        closeModal();
        toast(
          L('Customer created. Set the subscription to activate it.', 'Mteja ameundwa. Weka subscription ili kuiwasha.')
        );
        openCustomer(made.id);
      })
    );
  const create = btn(L('New customer', 'Mteja mpya'), () => newCustomer(), 'primary');
  const kinds = {
    company: kindName('company'),
    institution: kindName('institution'),
    individual: kindName('individual')
  };
  const states = {
    new: L('New', 'Jipya'),
    contacted: L('Contacted', 'Amewasiliwa'),
    approved: L('Approved', 'Limeidhinishwa'),
    declined: L('Declined', 'Limekataliwa')
  };
  const mark = (r, status) => async () => {
    await api('/api/commercial/requests/' + r.id, 'PATCH', {
      status
    });
    render();
  };
  const waiting = requests.filter(r => ['new', 'contacted'].includes(r.status)).length;
  const requestList = panel(
    L('Demo requests', 'Maombi ya demo') + (waiting ? ' (' + waiting + ')' : ''),
    requests.length
      ? box(
          'stack',
          requests.map(r =>
            listItem(
              (r.organization || r.name) + ' · ' + states[r.status],
              [r.organization ? r.name : null, kinds[r.kind], r.contact, r.created_at.slice(0, 10)]
                .filter(Boolean)
                .join(' · '),
              r.purpose,
              [
                ...(['new', 'contacted'].includes(r.status)
                  ? [
                      btn(L('Create account', 'Fungua akaunti'), () => newCustomer(r), 'primary'),
                      r.status === 'new' ? btn(L('Contacted', 'Nimewasiliana'), mark(r, 'contacted')) : null,
                      btn(L('Decline', 'Kataa'), mark(r, 'declined'))
                    ]
                  : []),
                btn(
                  L('Delete', 'Futa'),
                  async () => {
                    if (!confirm(L('Delete this request?', 'Futa ombi hili?'))) return;
                    await api('/api/commercial/requests/' + r.id, 'DELETE');
                    render();
                  },
                  'danger'
                )
              ].filter(Boolean),
              'account'
            )
          )
        )
      : empty(L('No requests yet.', 'Hakuna maombi bado.'))
  );
  const count = key => rows.filter(o => subscriptionState(o)[0] === key).length;
  const list = box('stack');
  const search = field('search', L('Search customers', 'Tafuta mteja'), 'text', {
    placeholder: L('Name or contact', 'Jina au mawasiliano')
  });
  const filter = field('filter', L('Show', 'Onyesha'), 'select', {
    options: [
      ['', L('All', 'Wote')],
      ['active', L('Active', 'Hai')],
      ['ending', L('Ending within 14 days', 'Zinaisha ndani ya siku 14')],
      ['expired', L('Expired', 'Zimeisha')],
      ['pending', L('Awaiting activation', 'Zinasubiri kuwashwa')],
      ['suspended', L('Suspended', 'Zimesimamishwa')]
    ]
  });
  function draw() {
    const q = String(search.querySelector('input')?.value || '').toLowerCase(),
      f = filter.querySelector('select')?.value || '';
    const found = rows.filter(
      o => (!f || subscriptionState(o)[0] === f) && (o.name + ' ' + o.contact).toLowerCase().includes(q)
    );
    list.replaceChildren(
      ...(found.length
        ? found.map(o => {
            const state = subscriptionState(o);
            return box(
              'customer-row',
              box('customer-name', h('strong', o.name), muted(kindName(o.kind) + ' · ' + o.contact)),
              box('customer-cell', h('span', L('Package', 'Kifurushi')), h('strong', o.plan)),
              box(
                'customer-cell',
                h('span', L('Subscription', 'Subscription')),
                tag(state[1], state[2]),
                h('small', o.expires_on ? L('until ', 'hadi ') + o.expires_on : L('no end date', 'haina mwisho'))
              ),
              box('customer-cell', h('span', L('Users', 'Watumiaji')), h('strong', o.enabled_users + ' / ' + o.users)),
              box(
                'customer-cell',
                h('span', L('Last sign-in', 'Aliingia mwisho')),
                h('strong', o.last_activity ? o.last_activity.slice(0, 10) : L('Never', 'Bado'))
              ),
              box(
                'row',
                btn(L('Manage', 'Simamia'), () => openCustomer(o.id), 'primary'),
                btn(L('Renew', 'Ongeza muda'), () => renewModal(o))
              )
            );
          })
        : [
            empty(
              rows.length
                ? L('No customer matches.', 'Hakuna mteja anayelingana.')
                : L('No customers yet.', 'Hakuna wateja bado.')
            )
          ])
    );
  }
  search.addEventListener('input', draw);
  filter.addEventListener('change', draw);
  draw();
  const paid = income.totals
    .filter(x => x.this_month)
    .map(x => money(x.this_month, x.currency))
    .join(' + ');
  return [
    heading(L('Customers', 'Wateja'), '', [create]),
    box(
      'metrics customer-metrics',
      metric(L('Customers', 'Wateja'), rows.length),
      metric(L('Active', 'Hai'), count('active') + count('ending')),
      metric(L('Ending soon', 'Zinaisha karibuni'), count('ending')),
      metric(L('Expired', 'Zimeisha'), count('expired')),
      metric(
        L('Users', 'Watumiaji'),
        rows.reduce((n, x) => n + x.users, 0)
      ),
      metric(L('Paid this month', 'Malipo mwezi huu'), paid || '0')
    ),
    waiting ? requestList : null,
    panel(L('Customer accounts', 'Akaunti za wateja'), box('customer-filter', search, filter), list),
    waiting ? null : requestList
  ];
}
async function customerView(id) {
  const path = '/api/commercial/organizations/' + id;
  let data;
  try {
    data = await api(path);
  } catch (e) {
    activeCustomer = null;
    throw e;
  }
  const o = data.organization,
    state = subscriptionState(o),
    n = daysLeft(o);
  const unit = (list, x) => list.find(y => y.id === x)?.name;
  const roles = [
    'org_admin',
    'branch_manager',
    'department_manager',
    'investigator',
    'analyst',
    'reviewer',
    'viewer'
  ].map(r => [r, roleName(r)]);
  const unitFields = (m = {}) => [
    field('org_role', L('Role', 'Jukumu'), 'select', {
      options: roles,
      value: m.org_role || 'investigator'
    }),
    ...(data.branches.length
      ? [
          field('branch_id', L('Branch', 'Tawi'), 'select', {
            options: [['', '—'], ...data.branches.map(x => [x.id, x.name])],
            value: m.branch_id || ''
          })
        ]
      : []),
    ...(data.departments.length
      ? [
          field('department_id', L('Department', 'Kitengo'), 'select', {
            options: [
              ['', '—'],
              ...data.departments.map(x => [x.id, x.name + ' (' + (unit(data.branches, x.branch_id) || '—') + ')'])
            ],
            value: m.department_id || ''
          })
        ]
      : [])
  ];
  const done = text => {
    closeModal();
    toast(text);
    render();
  };
  const addUser = () =>
    modal(
      L('Add user', 'Ongeza mtumiaji'),
      form(
        [
          field('username', L('Username', 'Jina la mtumiaji'), 'text', {
            required: true,
            max: 64
          }),
          field('password', L('Temporary password (12+)', 'Nenosiri la muda (12+)'), 'password', {
            required: true,
            max: 200
          }),
          ...unitFields()
        ],
        L('Add user', 'Ongeza mtumiaji'),
        async d => {
          await api(path + '/members', 'POST', d);
          done(L('User added', 'Mtumiaji ameongezwa'));
        }
      )
    );
  const changeRole = m =>
    modal(
      m.username,
      form(unitFields(m), L('Save', 'Hifadhi'), async d => {
        await api(path + '/members/' + m.id, 'PATCH', d);
        done(L('Role changed', 'Jukumu limebadilishwa'));
      })
    );
  const reset = m =>
    modal(
      m.username,
      form(
        [
          field('password', L('New password (12+)', 'Nenosiri jipya (12+)'), 'password', {
            required: true,
            max: 200
          })
        ],
        L('Reset password and MFA', 'Weka upya nenosiri na MFA'),
        async d => {
          await api(path + '/members/' + m.id + '/reset', 'POST', d);
          done(L('Password reset', 'Nenosiri limewekwa upya'));
        }
      )
    );
  const edit = () =>
    modal(
      L('Edit customer', 'Hariri mteja'),
      form(
        [
          field('name', L('Name', 'Jina'), 'text', {
            required: true,
            max: 150,
            value: o.name
          }),
          field('contact', L('Contact', 'Mawasiliano'), 'text', {
            required: true,
            max: 150,
            value: o.contact
          }),
          field('plan', L('Package', 'Kifurushi'), 'select', {
            options: planOptions,
            value: o.plan
          }),
          field(
            'expires_on',
            L('Subscription ends (blank: no end date)', 'Mwisho wa subscription (wazi: haina mwisho)'),
            'date',
            {
              value: o.expires_on || ''
            }
          )
        ],
        L('Save', 'Hifadhi'),
        async d => {
          await api(path, 'PATCH', {
            ...d,
            status: o.status
          });
          done(L('Saved', 'Imehifadhiwa'));
        }
      )
    );
  const pay = () =>
    modal(
      L('Record payment', 'Rekodi malipo'),
      form(
        [
          field('amount', L('Amount', 'Kiasi'), 'number', {
            required: true
          }),
          field('currency', L('Currency', 'Sarafu'), 'select', {
            options: ['TZS', 'USD', 'EUR']
          }),
          field('reference', L('Payment reference', 'Rejea ya malipo'), 'text', {
            required: true,
            max: 120
          }),
          field('paid_on', L('Payment date', 'Tarehe'), 'date', {
            required: true,
            value: today()
          })
        ],
        L('Record payment', 'Hifadhi malipo'),
        async d => {
          await api(path + '/payments', 'POST', {
            amount_minor: minorUnits(d.amount, d.currency),
            currency: d.currency,
            reference: d.reference,
            paid_on: d.paid_on
          });
          done(L('Payment recorded', 'Malipo yamehifadhiwa'));
        }
      )
    );
  const back = btn(
    '‹ ' + L('All customers', 'Wateja wote'),
    () => {
      activeCustomer = null;
      render();
    },
    'text-button'
  );
  const members = data.members.map(m =>
    box(
      'customer-row member-row',
      box(
        'customer-name',
        h('strong', m.username),
        muted(
          [roleName(m.org_role), unit(data.branches, m.branch_id), unit(data.departments, m.department_id)]
            .filter(Boolean)
            .join(' · ')
        )
      ),
      box(
        'customer-cell',
        h('span', L('Status', 'Hali')),
        tag(m.active ? L('Enabled', 'Anaruhusiwa') : L('Disabled', 'Amezimwa'), m.active ? 'ok' : 'bad')
      ),
      box('customer-cell', h('span', L('Last sign-in', 'Aliingia mwisho')), h('strong', when(m.last_login))),
      box(
        'customer-cell',
        h('span', L('Terms', 'Masharti')),
        h('strong', m.terms_accepted ? m.terms_accepted.slice(0, 10) : L('Not yet', 'Bado'))
      ),
      box(
        'row',
        btn(L('Role', 'Jukumu'), () => changeRole(m)),
        btn(L('Password', 'Nenosiri'), () => reset(m)),
        btn(
          m.active ? L('Disable', 'Zima') : L('Enable', 'Washa'),
          async () => {
            if (
              m.active &&
              !confirm(
                L(
                  'Disable this user? They will be signed out now.',
                  'Zima mtumiaji huyu? Ataondolewa kwenye mfumo sasa hivi.'
                )
              )
            )
              return;
            await api(path + '/members/' + m.id + '/toggle', 'POST', {});
            render();
          },
          m.active ? 'danger' : 'outline'
        )
      )
    )
  );
  const mb = data.usage.stored_bytes / 1048576;
  return [
    back,
    heading(o.name, kindName(o.kind) + ' · ' + o.contact, [
      btn(L('Renew', 'Ongeza muda'), () => renewModal(o), 'primary'),
      btn(L('Edit', 'Hariri'), edit),
      o.status === 'active'
        ? btn(L('Suspend', 'Simamisha'), () => setCustomerStatus(o, 'suspended'), 'danger')
        : btn(L('Activate', 'Washa'), () => setCustomerStatus(o, 'active'))
    ]),
    box(
      'metrics customer-metrics',
      metric(L('Subscription', 'Subscription'), state[1]),
      metric(L('Package', 'Kifurushi'), o.plan),
      metric(L('Ends', 'Mwisho'), o.expires_on || L('No end', 'Haina')),
      metric(L('Users', 'Watumiaji'), data.members.filter(m => m.active).length + ' / ' + data.members.length),
      metric(L('Cases', 'Kesi'), data.usage.cases),
      metric(L('Storage', 'Hifadhi'), (mb < 10 ? mb.toFixed(1) : Math.round(mb)) + ' MB')
    ),
    n !== null && n < 0 && o.status === 'active'
      ? notice(
          L(
            'The subscription has ended, so this customer cannot sign in. Renew to restore access.',
            'Subscription imeisha, hivyo mteja huyu hawezi kuingia. Ongeza muda ili aendelee.'
          )
        )
      : null,
    panel(
      L('Users', 'Watumiaji'),
      o.kind === 'individual'
        ? muted(L('A personal account has one user.', 'Akaunti binafsi ina mtumiaji mmoja.'))
        : btn(L('Add user', 'Ongeza mtumiaji'), addUser, 'primary'),
      box('stack', members)
    ),
    box(
      'two',
      panel(
        L('Payments', 'Malipo'),
        btn(L('Record payment', 'Rekodi malipo'), pay),
        data.payments.length
          ? table(
              [L('Date', 'Tarehe'), L('Amount', 'Kiasi'), L('Reference', 'Rejea')],
              data.payments.map(r => [r.paid_on, money(r.amount_minor, r.currency), r.reference])
            )
          : empty(L('No payments recorded.', 'Hakuna malipo yaliyorekodiwa.'))
      ),
      panel(
        L('Recent activity', 'Shughuli za karibuni'),
        data.activity.length
          ? table(
              [L('Action', 'Kitendo'), L('User', 'Mtumiaji'), L('Time', 'Muda')],
              data.activity.slice(0, 15).map(a => [eventName(a.action), a.username, when(a.created_at)])
            )
          : empty(L('No activity yet.', 'Hakuna shughuli bado.'))
      )
    ),
    muted(
      L(
        'Case contents, statements and recordings belong to the customer and are not shown here.',
        'Maudhui ya kesi, kauli na rekodi ni mali ya mteja, hivyo hayaonyeshwi hapa.'
      )
    )
  ];
}
async function teamView() {
  const w = await api('/api/workspace'),
    o = w.organization,
    r = auth.org_role;
  if (!o) return [heading(L('Organization', 'Taasisi')), empty('No organization')];
  if (o.kind === 'individual')
    return [
      heading(o.name, L('Personal account', 'Akaunti binafsi')),
      box('metrics', metric(L('Package', 'Kifurushi'), o.plan), metric(L('Expiry', 'Mwisho'), o.expires_on || '—')),
      notice(
        L(
          'A personal account has one user. Contact HUGO TECH for an organization account.',
          'Akaunti binafsi ina mtumiaji mmoja. Wasiliana na HUGO TECH kwa akaunti ya taasisi.'
        )
      )
    ];
  const manager = ['org_admin', 'branch_manager', 'department_manager'].includes(r);
  const audit = manager ? await api('/api/workspace/audit') : [];
  const branchOptions = [['', '—'], ...w.branches.map(x => [x.id, x.name])];
  const departmentOptions = [['', '—'], ...w.departments.map(x => [x.id, x.name])];
  const name = (arr, id) => arr.find(x => x.id === id)?.name || '—';
  const addBranch = () =>
    modal(
      L('New branch', 'Tawi jipya'),
      form(
        [
          field('name', L('Branch name', 'Jina la tawi'), 'text', {
            required: true
          })
        ],
        L('Create', 'Unda'),
        async data => {
          await api('/api/workspace/branches', 'POST', data);
          closeModal();
          render();
        }
      )
    );
  const addDepartment = () =>
    modal(
      L('New department', 'Kitengo kipya'),
      form(
        [
          field('name', L('Name', 'Jina'), 'text', {
            required: true
          }),
          field('branch_id', L('Branch', 'Tawi'), 'select', {
            options: branchOptions,
            required: true
          })
        ],
        L('Create', 'Unda'),
        async data => {
          await api('/api/workspace/departments', 'POST', data);
          closeModal();
          render();
        }
      )
    );
  const addMember = () =>
    modal(
      L('New user', 'Mtumiaji mpya'),
      form(
        [
          field('username', L('Username', 'Jina la mtumiaji'), 'text', {
            required: true
          }),
          field('password', L('Temporary password (12+)', 'Nenosiri la muda (12+)'), 'password', {
            required: true
          }),
          field('org_role', L('Role', 'Jukumu'), 'select', {
            options:
              r === 'org_admin'
                ? ['investigator', 'analyst', 'reviewer', 'viewer', 'branch_manager', 'department_manager', 'org_admin']
                : r === 'branch_manager'
                  ? ['investigator', 'analyst', 'reviewer', 'viewer', 'department_manager']
                  : ['investigator', 'analyst', 'reviewer', 'viewer']
          }),
          field('branch_id', L('Branch', 'Tawi'), 'select', {
            options: branchOptions,
            value: auth.branch_id || ''
          }),
          field('department_id', L('Department', 'Kitengo'), 'select', {
            options: departmentOptions,
            value: auth.department_id || ''
          })
        ],
        L('Create user', 'Unda mtumiaji'),
        async data => {
          await api('/api/workspace/members', 'POST', data);
          closeModal();
          render();
        }
      )
    );
  return [
    heading(o.name, L('Organization workspace', 'Sehemu ya kazi ya taasisi')),
    box(
      'metrics',
      metric(L('Package', 'Kifurushi'), o.plan),
      metric(L('Status', 'Hali'), o.status),
      metric(L('Expiry', 'Mwisho'), o.expires_on || '—')
    ),
    box(
      'two',
      panel(
        L('Branches', 'Matawi'),
        r === 'org_admin' ? btn(L('Add branch', 'Ongeza tawi'), addBranch, 'primary') : null,
        w.branches.map(b => listItem(b.name))
      ),
      panel(
        L('Departments', 'Vitengo'),
        ['org_admin', 'branch_manager'].includes(r)
          ? btn(L('Add department', 'Ongeza kitengo'), addDepartment, 'primary')
          : null,
        w.departments.map(d => listItem(d.name, name(w.branches, d.branch_id)))
      )
    ),
    manager
      ? panel(
          L('Users', 'Watumiaji'),
          btn(L('Add user', 'Ongeza mtumiaji'), addMember, 'primary'),
          table(
            ['Username', 'Role', 'Branch', 'Department', 'Status', 'Actions'],
            w.members.map(m => [
              m.username,
              m.org_role,
              name(w.branches, m.branch_id),
              name(w.departments, m.department_id),
              tag(m.active ? 'Active' : 'Disabled'),
              m.id === auth.id ||
              m.org_role === 'org_admin' ||
              (r !== 'org_admin' && m.org_role === 'branch_manager') ||
              (r === 'department_manager' && m.org_role === 'department_manager')
                ? null
                : box(
                    'row',
                    btn(m.active ? L('Disable', 'Zima') : L('Enable', 'Washa'), async () => {
                      await api('/api/workspace/members/' + m.id + '/toggle', 'POST', {});
                      render();
                    }),
                    btn(L('Reset password', 'Weka nenosiri jipya'), () =>
                      modal(
                        L('Reset password and MFA', 'Weka upya nenosiri na MFA'),
                        form(
                          [
                            field('password', L('New password (12+)', 'Nenosiri jipya (12+)'), 'password', {
                              required: true
                            })
                          ],
                          L('Reset', 'Weka upya'),
                          async data => {
                            await api('/api/workspace/members/' + m.id + '/reset', 'POST', data);
                            closeModal();
                            render();
                          }
                        )
                      )
                    )
                  )
            ])
          )
        )
      : null,
    manager
      ? panel(
          L('Activity log', 'Historia ya shughuli'),
          table(
            [L('Action', 'Kitendo'), L('User', 'Mtumiaji'), L('Date', 'Tarehe')],
            audit.map(a => [a.action, a.username, a.created_at.slice(0, 19)])
          )
        )
      : null
  ].filter(Boolean);
}
async function assignModal(c) {
  const w = await api('/api/workspace');
  const members = w.members.filter(
    m =>
      m.active &&
      !['viewer', 'reviewer'].includes(m.org_role) &&
      m.branch_id === c.branch_id &&
      m.department_id === c.department_id
  );
  modal(
    L('Assign case', 'Pangia kesi'),
    form(
      [
        field('user_id', L('Assigned user', 'Mtumiaji'), 'select', {
          required: true,
          options: members.map(x => [x.id, x.username])
        })
      ],
      L('Assign', 'Pangia'),
      async data => {
        await api('/cases/' + c.id + '/assign', 'POST', data);
        await refreshCases();
        closeModal();
        render();
      }
    )
  );
}
