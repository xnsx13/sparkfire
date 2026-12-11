'use strict';

/* ------------------------------------------------------------------ */
/* 工具                                                                */
/* ------------------------------------------------------------------ */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const ICONS = {
  flame: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.5c.6 3.2-1.6 5-3.2 7C7.1 11.5 6 13.4 6 15.5a6 6 0 0 0 12 0c0-2.1-1.1-4-2.8-6-1.6-2-3.8-3.8-3.2-7Z"/><path d="M12 22a3 3 0 0 1-3-3c0-1.5 1-2.6 3-4.5 2 1.9 3 3 3 4.5a3 3 0 0 1-3 3Z"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
  clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  gear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6h.09A1.65 1.65 0 0 0 10 3.09V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9v.09a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/></svg>',
  refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>',
  plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
  trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg>',
  edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>',
  phone: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2"/><path d="M11 18h2"/></svg>',
  qr: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14h1M14 20h1M18 18h3v3h-3z"/></svg>',
  logout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5"/><path d="M21 12H9"/></svg>',
};

const NAV = [
  { id: 'today', label: '今日', icon: 'flame' },
  { id: 'friends', label: '好友', icon: 'users' },
  { id: 'history', label: '记录', icon: 'clock' },
  { id: 'settings', label: '设置', icon: 'gear' },
];

const S = {
  me: null,
  overview: null,
  settings: null,
  accounts: [],
  friends: [],
  stickers: [],
  phone: null,
  page: (location.hash || '#today').slice(1),
  accountFilter: null,
  historyDays: 30,
  historyAccount: null,
  pollTimer: null,
  lastRunRunning: false,
};

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

let toastTimer = null;
function toast(message, isError = false) {
  const el = $('#toast');
  el.textContent = message;
  el.className = 'toast' + (isError ? ' err' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add('hidden'), 2600);
}

function fmtClock(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
}

function fmtDay(day) {
  if (!day) return '';
  const [y, m, d] = day.split('-').map(Number);
  const dt = new Date(y, m - 1, d);
  const week = '日一二三四五六'[dt.getDay()];
  return `${m}月${d}日 周${week}`;
}

async function api(path, { method = 'GET', body, form } = {}) {
  const headers = { 'X-Spark': '1' };
  let payload = body;
  if (form) {
    payload = form;
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  const res = await fetch('/api' + path, { method, headers, body: payload, credentials: 'same-origin' });
  let data = {};
  try { data = await res.json(); } catch (e) { /* ignore */ }
  if (res.status === 401) {
    showAuth('login');
    throw new Error('登录已过期');
  }
  if (!res.ok) {
    throw new Error(data.detail || `请求失败（${res.status}）`);
  }
  return data;
}

/* ------------------------------------------------------------------ */
/* 启动 / 登录                                                          */
/* ------------------------------------------------------------------ */

async function boot() {
  try {
    S.me = await api('/me');
  } catch (e) {
    S.me = { authed: false, setup_needed: false };
  }
  if (S.me.setup_needed) {
    showAuth('setup');
  } else if (!S.me.authed) {
    showAuth('login');
  } else {
    enterApp();
  }
}

function showAuth(mode) {
  $('#boot').classList.add('hidden');
  $('#shell').classList.add('hidden');
  if (S.pollTimer) { clearInterval(S.pollTimer); S.pollTimer = null; }
  const auth = $('#auth');
  auth.classList.remove('hidden');
  const isSetup = mode === 'setup';
  auth.innerHTML = `
    <div class="auth-card">
      <div class="auth-brand">
        <span class="logo">${ICONS.flame}</span>
        <strong>火花管家</strong>
      </div>
      <h1 class="auth-title">${isSetup ? '设置访问密码' : '欢迎回来'}</h1>
      <p class="auth-sub">${isSetup
        ? '第一次使用，请设置一个访问密码（至少 6 位）。它用于保护你的抖音登录态。'
        : '输入访问密码，继续管理你的火花。'}</p>
      <form id="auth-form">
        <label class="label">访问密码</label>
        <input class="input" id="auth-pw" type="password" autocomplete="${isSetup ? 'new-password' : 'current-password'}" placeholder="至少 6 位">
        ${isSetup ? `
          <label class="label">确认密码</label>
          <input class="input" id="auth-pw2" type="password" autocomplete="new-password" placeholder="再输一遍">` : ''}
        <div class="auth-error" id="auth-error"></div>
        <button class="btn primary block" type="submit">${isSetup ? '开始使用' : '登录'}</button>
      </form>
      <p class="hint" style="margin-top:16px">部署在你自己的服务器上，数据只保存在本机。</p>
    </div>`;
  $('#auth-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const errorEl = $('#auth-error');
    errorEl.textContent = '';
    const pw = $('#auth-pw').value;
    try {
      if (isSetup) {
        const pw2 = $('#auth-pw2').value;
        if (pw.length < 6) throw new Error('密码至少 6 位');
        if (pw !== pw2) throw new Error('两次输入的密码不一致');
        await api('/setup', { method: 'POST', body: { password: pw } });
      } else {
        await api('/login', { method: 'POST', body: { password: pw } });
      }
      auth.classList.add('hidden');
      boot();
    } catch (e) {
      errorEl.textContent = e.message;
    }
  });
}

async function enterApp() {
  $('#auth').classList.add('hidden');
  $('#boot').classList.add('hidden');
  $('#shell').classList.remove('hidden');
  renderNav();
  try { await refreshOverview(); } catch (e) { toast(e.message, true); }
  try {
    const data = await api('/stickers');
    S.stickers = data.stickers;
  } catch (e) { /* ignore */ }
  renderPage();
  startPolling();
}

/* ------------------------------------------------------------------ */
/* 导航                                                                */
/* ------------------------------------------------------------------ */

function renderNav() {
  const side = $('#side-nav');
  const tab = $('#tabbar');
  side.innerHTML = NAV.map((item) => `
    <button class="nav-item" data-page="${item.id}">${ICONS[item.icon]}<span>${item.label}</span></button>`).join('');
  tab.innerHTML = NAV.map((item) => `
    <button class="nav-item" data-page="${item.id}">${ICONS[item.icon]}<span>${item.label}</span></button>`).join('');
  [...side.children, ...tab.children].forEach((btn) => {
    btn.addEventListener('click', () => switchPage(btn.dataset.page));
  });
  renderNavActive();
}

function renderNavActive() {
  $$('.nav-item').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.page === S.page);
  });
}

function switchPage(page) {
  if (!NAV.some((item) => item.id === page)) page = 'today';
  if (S.page === page) return;
  S.page = page;
  if (location.hash.slice(1) !== page) location.hash = page;
  renderNavActive();
  renderPage();
}

window.addEventListener('hashchange', () => {
  const page = (location.hash || '#today').slice(1);
  if (page !== S.page) {
    S.page = NAV.some((item) => item.id === page) ? page : 'today';
    renderNavActive();
    renderPage();
  }
});

function renderPage() {
  if (S.page === 'today') renderToday();
  else if (S.page === 'friends') renderFriends();
  else if (S.page === 'history') renderHistory();
  else if (S.page === 'settings') renderSettings();
}

/* ------------------------------------------------------------------ */
/* 轮询                                                                */
/* ------------------------------------------------------------------ */

function startPolling() {
  if (S.pollTimer) clearInterval(S.pollTimer);
  S.pollTimer = setInterval(async () => {
    if (document.hidden || !S.me?.authed) return;
    try {
      const wasRunning = S.overview?.run?.running;
      const overview = await api('/overview');
      S.overview = overview;
      if (wasRunning && !overview.run.running) {
        toast(`续火结束：成功 ${overview.run.ok}，失败 ${overview.run.failed}`);
      }
      if (S.page === 'today') renderToday();
    } catch (e) { /* 静默重试 */ }
  }, 5000);
}

async function refreshOverview() {
  const wasRunning = S.overview?.run?.running;
  S.overview = await api('/overview');
  if (wasRunning && !S.overview.run.running) {
    toast(`续火结束：成功 ${S.overview.run.ok}，失败 ${S.overview.run.failed}`);
  }
  if (S.page === 'today') renderToday();
}

/* ------------------------------------------------------------------ */
/* 今日页                                                              */
/* ------------------------------------------------------------------ */

function statusBadge(status) {
  const map = {
    done: ['done', '已续'],
    waiting: ['waiting', '待续'],
    pending: ['pending', '确认中'],
    failed: ['failed', '失败'],
    no_messages: ['muted', '缺消息'],
    disabled: ['muted', '已停用'],
    account_disabled: ['muted', '账号停用'],
  };
  const [cls, text] = map[status] || ['muted', status];
  return `<span class="badge ${cls}">${text}</span>`;
}

function friendSubtitle(friend) {
  if (friend.status === 'done') {
    const time = fmtClock(friend.success_at);
    return `${esc(friend.last_message || '已发送')}${time ? ' · ' + time : ''}`;
  }
  if (friend.status === 'failed') {
    const err = friend.last_error || '发送失败';
    return `失败 ${friend.attempts || 1} 次：${esc(err.length > 46 ? err.slice(0, 46) + '…' : err)}`;
  }
  if (friend.status === 'waiting') return `今天还没续 · ${friend.message_count} 条候选消息`;
  if (friend.status === 'no_messages') return '还没有配置消息内容';
  if (friend.status === 'pending') return '正在发送或等待确认…';
  return friend.note || '已停用';
}

function renderToday() {
  const overview = S.overview;
  if (!overview) {
    $('#view').innerHTML = '<div class="view-inner"><div class="empty"><div class="big-icon">🔥</div><p>加载中…</p></div></div>';
    return;
  }
  const accounts = overview.accounts || [];
  const loginStates = overview.login || {};
  const filters = [{ id: null, name: '全部' }, ...accounts.filter((a) => a.enabled)];
  if (S.accountFilter != null && !accounts.some((a) => a.id === S.accountFilter)) S.accountFilter = null;
  const filtered = overview.friends.filter((f) => S.accountFilter == null || f.account_id === S.accountFilter);
  const active = filtered.filter((f) => f.enabled && f.status !== 'account_disabled');
  const done = active.filter((f) => f.status === 'done').length;
  const total = active.length;
  const failed = active.filter((f) => f.status === 'failed').length;
  const pct = total ? Math.round((done / total) * 100) : 0;
  const run = overview.run || {};
  const running = !!run.running;
  const sched = overview.scheduler || {};
  const today = new Date().toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' });

  let heroStatus;
  if (running) {
    heroStatus = '<span class="running-dot"></span>正在续火，请稍候…';
  } else if (total === 0) {
    heroStatus = accounts.length ? '先到「好友」页添加好友和消息' : '先到「设置」页添加抖音账号';
  } else if (done >= total) {
    heroStatus = '今天的火花全部续上了';
  } else if (failed > 0) {
    heroStatus = `还差 ${total - done} 位 · ${sched.auto_enabled ? '到点自动重试' : '可手动重试'}`;
  } else {
    heroStatus = sched.auto_enabled
      ? `每天 ${sched.schedule_time} 起自动续火${sched.in_window ? '，未完成的会补跑' : ''}`
      : `还差 ${total - done} 位待续`;
  }

  const loginBusy = accounts.some((a) => {
    const st = loginStates[String(a.id)];
    return st && ['launching', 'waiting', 'saving', 'checking'].includes(st.status);
  });

  const rows = filtered.map((f) => `
    <div class="row card friend-row ${f.enabled ? '' : 'dim'}">
      <div class="avatar">${esc(f.name.slice(0, 1))}</div>
      <div class="row-main">
        <div class="row-title">${esc(f.name)}
          ${f.streak > 0 ? `<span class="streak">🔥 ${f.streak} 天</span>` : ''}
        </div>
        <div class="row-sub">${friendSubtitle(f)}</div>
      </div>
      <div class="row-side">
        ${statusBadge(f.status)}
        ${f.status === 'done' ? `<button class="icon-btn" data-resend="${f.id}" title="补发一次">${ICONS.refresh}</button>` : ''}
      </div>
    </div>`).join('');

  const logs = (run.logs || []).slice(-40);
  const logHtml = logs.length
    ? `<details class="card logs" ${running ? 'open' : ''}>
         <summary>运行日志（${logs.length} 条）</summary>
         <pre>${logs.map((l) => `<span class="${l.level}">${l.t}  ${esc(l.text)}</span>`).join('\n')}</pre>
       </details>`
    : '';

  $('#view').innerHTML = `
    <div class="view-inner">
      <div class="page-head">
        <h1>今日火花</h1>
        <div class="spacer"></div>
        <span class="date-pill">${today}</span>
      </div>

      <section class="hero">
        <p class="hero-kicker">${overview.date} · ${esc(overview.timezone)}</p>
        <div class="hero-num">
          <span class="big">${done}</span>
          <span class="slash">/ ${total}</span>
          <span class="unit">位好友已续</span>
        </div>
        <div class="hero-bar"><i style="width:${pct}%"></i></div>
        <div class="hero-foot">
          <span class="hero-status">${heroStatus}</span>
          <button class="btn" data-action="run" ${running || loginBusy ? 'disabled' : ''}>
            ${running ? '续火中…' : '立即续火'}
          </button>
        </div>
      </section>

      ${accounts.length > 1 ? `<div class="chips">${filters.map((a) => `
        <button class="chip ${S.accountFilter === a.id ? 'active' : ''}" data-filter="${a.id ?? ''}">${esc(a.name)}</button>`).join('')}
      </div>` : ''}

      ${accounts.length === 0 ? `
        <div class="card empty">
          <div class="big-icon">🔥</div>
          <p>还没有抖音账号<br>去设置页添加账号并登录</p>
          <button class="btn primary" data-action="goto-settings">去设置</button>
        </div>` : (filtered.length === 0 ? `
        <div class="card empty">
          <div class="big-icon">👥</div>
          <p>还没有好友<br>添加后每天自动发送一条消息，火花不断</p>
          <button class="btn primary" data-action="goto-friends">添加好友</button>
        </div>` : `<div class="list">${rows}</div>`)}

      ${logHtml}
    </div>`;

  const runBtn = $('[data-action="run"]');
  if (runBtn) {
    runBtn.addEventListener('click', async () => {
      runBtn.disabled = true;
      runBtn.textContent = '启动中…';
      try {
        await api('/run', { method: 'POST', body: { account_id: S.accountFilter } });
        toast('已开始续火');
        await refreshOverview();
      } catch (e) {
        toast(e.message, true);
        runBtn.disabled = false;
        runBtn.textContent = '立即续火';
      }
    });
  }
  $$('[data-resend]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      if (!confirm('今天已经续过这位好友，确定再补发一次吗？')) return;
      btn.disabled = true;
      try {
        await api('/run', { method: 'POST', body: { friend_id: Number(btn.dataset.resend), force: true } });
        toast('已开始补发');
        await refreshOverview();
      } catch (e) {
        toast(e.message, true);
        btn.disabled = false;
      }
    });
  });
  $$('[data-filter]').forEach((chip) => {
    chip.addEventListener('click', () => {
      const value = chip.dataset.filter;
      S.accountFilter = value === '' ? null : Number(value);
      renderToday();
    });
  });
  $('[data-action="goto-settings"]')?.addEventListener('click', () => switchPage('settings'));
  $('[data-action="goto-friends"]')?.addEventListener('click', () => switchPage('friends'));
}

/* ------------------------------------------------------------------ */
/* 好友页                                                              */
/* ------------------------------------------------------------------ */

async function renderFriends() {
  const view = $('#view');
  view.innerHTML = '<div class="view-inner"><div class="empty"><div class="big-icon">👥</div><p>加载好友列表…</p></div></div>';
  let data;
  try {
    data = await api('/friends');
  } catch (e) {
    view.innerHTML = `<div class="view-inner"><div class="empty"><p>${esc(e.message)}</p></div></div>`;
    return;
  }
  S.friends = data.friends;
  const accounts = S.overview?.accounts || [];
  const filters = [{ id: null, name: '全部' }, ...accounts];
  const filtered = S.friends.filter((f) => S.accountFilter == null || f.account_id === S.accountFilter);
  const streakMap = new Map((S.overview?.friends || []).map((f) => [f.id, f]));

  const cards = filtered.map((f) => {
    const ov = streakMap.get(f.id);
    const streak = ov?.streak || 0;
    const messages = f.messages.length
      ? f.messages.map((m) => {
          if (m.kind === 'text') return `<span class="msg-chip"><span class="kind">文字</span>${esc(m.content.length > 22 ? m.content.slice(0, 22) + '…' : m.content)}</span>`;
          if (m.kind === 'sticker') return `<span class="msg-chip"><span class="kind">表情</span>${esc(m.content)}</span>`;
          const name = m.content.split('/').pop();
          return `<span class="msg-chip"><span class="kind">图片</span><img src="/api/files/${esc(name)}" alt="">${esc(name.slice(0, 8))}…</span>`;
        }).join('')
      : '<span class="msg-chip empty">还没有消息，点编辑添加</span>';
    return `
      <div class="card friend-card" data-friend="${f.id}">
        <div class="friend-head">
          <div class="avatar">${esc(f.name.slice(0, 1))}</div>
          <div class="row-main">
            <div class="row-title">${esc(f.name)}
              ${streak > 0 ? `<span class="streak">🔥 ${streak} 天</span>` : ''}
              ${ov ? statusBadge(ov.status) : ''}
            </div>
            <div class="row-sub">${esc(f.note || f.account_name)}</div>
          </div>
          <label class="switch" title="启用/停用">
            <input type="checkbox" data-toggle-friend="${f.id}" ${f.enabled ? 'checked' : ''}>
            <i></i>
          </label>
        </div>
        <div class="msg-chips">${messages}</div>
        <div class="friend-actions">
          <button class="btn ghost small" data-edit-friend="${f.id}">${ICONS.edit} 编辑</button>
          <button class="btn danger small" data-delete-friend="${f.id}">${ICONS.trash} 删除</button>
        </div>
      </div>`;
  }).join('');

  view.innerHTML = `
    <div class="view-inner">
      <div class="page-head">
        <h1>好友</h1>
        <div class="spacer"></div>
        <button class="btn primary small" data-action="add-friend" ${accounts.length ? '' : 'disabled'}>${ICONS.plus} 添加好友</button>
      </div>
      ${accounts.length === 0 ? `
        <div class="card empty">
          <div class="big-icon">📱</div>
          <p>还没有抖音账号<br>先到设置页添加账号并登录</p>
          <button class="btn primary" data-action="goto-settings">去设置</button>
        </div>` : `
      ${accounts.length > 1 ? `<div class="chips">${filters.map((a) => `
        <button class="chip ${S.accountFilter === a.id ? 'active' : ''}" data-filter="${a.id ?? ''}">${esc(a.name)}</button>`).join('')}</div>` : ''}
      ${filtered.length ? `<div class="list">${cards}</div>` : `
        <div class="card empty">
          <div class="big-icon">👥</div>
          <p>还没有好友<br>添加后每天自动发一条消息，火花不断</p>
        </div>`}`}
    </div>`;

  $('[data-action="add-friend"]')?.addEventListener('click', () => {
    const accountId = S.accountFilter ?? accounts.find((a) => a.enabled)?.id ?? accounts[0]?.id;
    openFriendModal(accounts, accountId, null);
  });
  $('[data-action="goto-settings"]')?.addEventListener('click', () => switchPage('settings'));
  $$('[data-filter]').forEach((chip) => {
    chip.addEventListener('click', () => {
      const value = chip.dataset.filter;
      S.accountFilter = value === '' ? null : Number(value);
      renderFriends();
    });
  });
  $$('[data-edit-friend]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const friend = S.friends.find((f) => f.id === Number(btn.dataset.editFriend));
      if (!friend) return;
      openFriendModal(accounts, friend.account_id, friend);
    });
  });
  $$('[data-delete-friend]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const friend = S.friends.find((f) => f.id === Number(btn.dataset.deleteFriend));
      if (!friend) return;
      if (!confirm(`删除好友「${friend.name}」？历史记录会保留。`)) return;
      try {
        await api(`/friends/${friend.id}`, { method: 'DELETE' });
        toast('已删除');
        renderFriends();
      } catch (e) { toast(e.message, true); }
    });
  });
  $$('[data-toggle-friend]').forEach((input) => {
    input.addEventListener('change', async () => {
      try {
        await api(`/friends/${input.dataset.toggleFriend}`, {
          method: 'PATCH',
          body: { enabled: input.checked },
        });
        toast(input.checked ? '已启用' : '已停用');
        await refreshOverview();
      } catch (e) {
        toast(e.message, true);
        input.checked = !input.checked;
      }
    });
  });
}

function openFriendModal(accounts, accountId, friend) {
  const editing = !!friend;
  let messages = friend ? friend.messages.map((m) => ({ ...m })) : [];
  const removedIds = new Set();
  let tempId = 0;
  let currentAccount = accountId;

  const accountOptions = accounts.map(
    (a) => `<option value="${a.id}" ${a.id === accountId ? 'selected' : ''}>${esc(a.name)}</option>`
  ).join('');
  const stickerOptions = S.stickers.map((s) => `<option value="${esc(s.name)}">${esc(s.name)}</option>`).join('');

  const close = openModal(`
    <div class="modal">
      <h3>${editing ? '编辑好友' : '添加好友'}</h3>
      <p class="modal-sub">昵称要和抖音聊天列表里显示的完全一致</p>
      ${accounts.length > 1 ? `<label class="label">所属账号</label>
        <select class="select" id="f-account" ${editing ? 'disabled' : ''}>${accountOptions}</select>` : ''}
      <label class="label">好友昵称</label>
      <input class="input" id="f-name" value="${esc(friend?.name || '')}" placeholder="例如：张三" maxlength="60">
      <label class="label">备注（可选）</label>
      <input class="input" id="f-note" value="${esc(friend?.note || '')}" placeholder="例如：大学室友" maxlength="200">
      <label class="label">消息内容（每次随机选一条发送）</label>
      <div class="msg-editor">
        <div id="msg-list"></div>
        <div class="msg-add">
          <select class="select" id="msg-kind">
            <option value="text">文字</option>
            <option value="sticker">表情</option>
            <option value="image">图片</option>
          </select>
          <input class="input" id="msg-text" placeholder="输入要发送的文字" maxlength="500">
          <select class="select hidden" id="msg-sticker">${stickerOptions}</select>
          <input type="file" id="msg-image" class="hidden" accept="image/png,image/jpeg,image/gif,image/webp">
          <button class="btn soft small" id="msg-add-btn" type="button">添加</button>
        </div>
        <p class="hint" style="margin:8px 0 0">支持文字、抖音原生表情、图片；至少配置一条。</p>
      </div>
      <div class="modal-actions">
        <button class="btn ghost" type="button" data-close>取消</button>
        <button class="btn primary" type="button" id="save-friend">${editing ? '保存' : '添加'}</button>
      </div>
    </div>`, {});

  function renderMsgList() {
    const list = $('#msg-list');
    if (!list) return;
    list.innerHTML = messages.length
      ? messages.map((m, index) => {
          let preview;
          if (m.kind === 'text') preview = `<input class="input" data-msg-text="${index}" value="${esc(m.content)}" maxlength="500">`;
          else if (m.kind === 'sticker') preview = `<input class="input" value="[表情] ${esc(m.content)}" disabled>`;
          else {
            const name = m.content.split('/').pop();
            preview = `<input class="input" value="[图片] ${esc(name.slice(0, 10))}…" disabled>`;
          }
          return `<div class="msg-row">
            <select class="select" disabled>
              <option>${m.kind === 'text' ? '文字' : m.kind === 'sticker' ? '表情' : '图片'}</option>
            </select>
            ${preview}
            <button class="icon-btn" type="button" data-msg-remove="${index}" title="删除">${ICONS.trash}</button>
          </div>`;
        }).join('')
      : '<p class="hint">暂无消息</p>';
    $$('[data-msg-remove]', list).forEach((btn) => {
      btn.addEventListener('click', () => {
        const index = Number(btn.dataset.msgRemove);
        const [removed] = messages.splice(index, 1);
        if (removed?.id) removedIds.add(removed.id);
        renderMsgList();
      });
    });
    $$('[data-msg-text]', list).forEach((input) => {
      input.addEventListener('input', () => {
        const m = messages[Number(input.dataset.msgText)];
        if (m) m.content = input.value;
      });
    });
  }

  $('#msg-kind').addEventListener('change', () => {
    const kind = $('#msg-kind').value;
    $('#msg-text').classList.toggle('hidden', kind !== 'text');
    $('#msg-sticker').classList.toggle('hidden', kind !== 'sticker');
    $('#msg-image').classList.toggle('hidden', kind !== 'image');
  });

  $('#msg-add-btn').addEventListener('click', async () => {
    const kind = $('#msg-kind').value;
    if (kind === 'text') {
      const value = $('#msg-text').value.trim();
      if (!value) { toast('先输入文字', true); return; }
      messages.push({ id: null, kind: 'text', content: value });
      $('#msg-text').value = '';
      renderMsgList();
    } else if (kind === 'sticker') {
      const value = $('#msg-sticker').value;
      if (!value) { toast('没有可用的表情', true); return; }
      messages.push({ id: null, kind: 'sticker', content: value });
      renderMsgList();
    } else {
      $('#msg-image').click();
    }
  });

  $('#msg-image').addEventListener('change', async (event) => {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    const form = new FormData();
    form.append('file', file);
    try {
      const res = await api('/upload', { method: 'POST', form });
      messages.push({ id: null, kind: 'image', content: res.path });
      renderMsgList();
    } catch (e) {
      toast(e.message, true);
    }
  });

  $('#save-friend').addEventListener('click', async () => {
    const name = $('#f-name').value.trim();
    if (!name) { toast('请填写好友昵称', true); return; }
    if (!messages.length) { toast('至少添加一条消息', true); return; }
    const note = $('#f-note').value.trim();
    const accSelect = $('#f-account');
    if (accSelect) currentAccount = Number(accSelect.value);
    if (!currentAccount) { toast('请选择账号', true); return; }
    const saveBtn = $('#save-friend');
    saveBtn.disabled = true;
    try {
      let friendId = friend?.id;
      if (editing) {
        await api(`/friends/${friendId}`, { method: 'PATCH', body: { name, note } });
      } else {
        const res = await api('/friends', {
          method: 'POST',
          body: { account_id: currentAccount, name, note, enabled: true },
        });
        friendId = res.id;
      }
      const original = new Map((friend?.messages || []).map((m) => [m.id, m]));
      for (const message of messages) {
        if (message.id) {
          const before = original.get(message.id);
          if (before && (before.kind !== message.kind || before.content !== message.content)) {
            await api(`/messages/${message.id}`, {
              method: 'PATCH',
              body: { kind: message.kind, content: message.content },
            });
          }
        } else {
          await api(`/friends/${friendId}/messages`, {
            method: 'POST',
            body: { kind: message.kind, content: message.content },
          });
        }
      }
      for (const id of removedIds) {
        await api(`/messages/${id}`, { method: 'DELETE' });
      }
      close();
      toast(editing ? '已保存' : '已添加');
      await refreshOverview();
      if (S.page === 'friends') renderFriends();
    } catch (e) {
      toast(e.message, true);
      saveBtn.disabled = false;
    }
  });

  renderMsgList();
}

/* ------------------------------------------------------------------ */
/* 记录页                                                              */
/* ------------------------------------------------------------------ */

async function renderHistory() {
  const view = $('#view');
  view.innerHTML = '<div class="view-inner"><div class="empty"><div class="big-icon">🕘</div><p>加载记录…</p></div></div>';
  let data;
  try {
    data = await api(`/history?days=${S.historyDays}${S.historyAccount ? `&account_id=${S.historyAccount}` : ''}`);
  } catch (e) {
    view.innerHTML = `<div class="view-inner"><div class="empty"><p>${esc(e.message)}</p></div></div>`;
    return;
  }
  const accounts = S.overview?.accounts || [];
  const groups = new Map();
  for (const record of data.records) {
    if (!groups.has(record.day)) groups.set(record.day, []);
    groups.get(record.day).push(record);
  }
  const today = S.overview?.date;
  const statusMap = {
    success: ['done', '已续'],
    failed: ['failed', '失败'],
    uncertain: ['pending', '不确定'],
    pending: ['waiting', '进行中'],
  };

  const dayHtml = [...groups.entries()].map(([day, records]) => `
    <div class="history-day">
      <div class="day-title">${fmtDay(day)} ${day === today ? '<span class="today-tag">今天</span>' : ''}</div>
      <div class="card">
        ${records.map((record) => {
          const [cls, text] = statusMap[record.status] || ['muted', record.status];
          const sub = record.status === 'success'
            ? `${record.last_message || '已发送'} · ${fmtClock(record.success_at)}`
            : (record.last_error || '—');
          return `<div class="history-row">
            <div class="history-main">
              <div class="history-name">${esc(record.friend_name)} <span class="badge muted">${esc(record.account_name || '')}</span></div>
              <div class="history-sub">${esc(sub)}</div>
            </div>
            <span class="badge ${cls}">${text}</span>
          </div>`;
        }).join('')}
      </div>
    </div>`).join('');

  view.innerHTML = `
    <div class="view-inner">
      <div class="page-head">
        <h1>记录</h1>
        <div class="spacer"></div>
        <select class="select" id="history-days" style="width:auto">
          <option value="7" ${S.historyDays === 7 ? 'selected' : ''}>近 7 天</option>
          <option value="30" ${S.historyDays === 30 ? 'selected' : ''}>近 30 天</option>
          <option value="90" ${S.historyDays === 90 ? 'selected' : ''}>近 90 天</option>
        </select>
      </div>
      ${accounts.length > 1 ? `<div class="chips">
        <button class="chip ${S.historyAccount == null ? 'active' : ''}" data-history-account="">全部</button>
        ${accounts.map((a) => `<button class="chip ${S.historyAccount === a.id ? 'active' : ''}" data-history-account="${a.id}">${esc(a.name)}</button>`).join('')}
      </div>` : ''}
      ${groups.size ? dayHtml : `<div class="card empty"><div class="big-icon">🕘</div><p>还没有记录<br>续火成功后会显示在这里</p></div>`}
    </div>`;

  $('#history-days').addEventListener('change', (event) => {
    S.historyDays = Number(event.target.value);
    renderHistory();
  });
  $$('[data-history-account]').forEach((chip) => {
    chip.addEventListener('click', () => {
      const value = chip.dataset.historyAccount;
      S.historyAccount = value === '' ? null : Number(value);
      renderHistory();
    });
  });
}

/* ------------------------------------------------------------------ */
/* 设置页                                                              */
/* ------------------------------------------------------------------ */

async function renderSettings() {
  const view = $('#view');
  view.innerHTML = '<div class="view-inner"><div class="empty"><div class="big-icon">⚙️</div><p>加载设置…</p></div></div>';
  let settingsData;
  let accountsData;
  try {
    [settingsData, accountsData] = await Promise.all([api('/settings'), api('/accounts')]);
  } catch (e) {
    view.innerHTML = `<div class="view-inner"><div class="empty"><p>${esc(e.message)}</p></div></div>`;
    return;
  }
  S.settings = settingsData.settings;
  S.phone = settingsData.phone;
  S.accounts = accountsData.accounts;
  const loginStates = S.overview?.login || {};
  const cfg = settingsData.settings;
  const ddnsCfg = settingsData.ddns || {};

  const accountRows = S.accounts.map((account) => {
    const state = loginStates[String(account.id)] || {};
    const busy = ['launching', 'waiting', 'saving', 'checking'].includes(state.status);
    const loginActive = ['launching', 'interactive'].includes(state.status);
    const statusText = busy ? (state.message || '处理中…')
      : state.status === 'error' ? (state.message || '登录失败')
      : account.logged_in ? '已登录' : (account.state_uploaded ? '登录态已上传（未验证）' : '未登录');
    return `
      <div class="account-row">
        <div class="avatar">${esc(account.name.slice(0, 1))}</div>
        <div class="account-meta">
          <div class="account-name">${esc(account.name)}</div>
          <div class="account-sub">${esc(statusText)}</div>
        </div>
        <label class="switch" title="启用/停用">
          <input type="checkbox" data-toggle-account="${account.id}" ${account.enabled ? 'checked' : ''}>
          <i></i>
        </label>
        <div class="row-actions">
          <button class="btn soft small" data-login="${account.id}" ${busy ? 'disabled' : ''}>${busy ? '进行中…' : loginActive ? '接上登录页' : '登录'}</button>
          <button class="btn ghost small" data-check="${account.id}" ${busy ? 'disabled' : ''}>检测</button>
          <button class="btn ghost small" data-upload="${account.id}">上传登录态</button>
          <button class="btn danger small" data-delete-account="${account.id}">删除</button>
        </div>
      </div>`;
  }).join('');

  const phoneUrls = (S.phone?.urls || []).filter((url) => url !== location.origin);
  const primaryUrl = location.origin;

  view.innerHTML = `
    <div class="view-inner">
      <div class="page-head"><h1>设置</h1><div class="spacer"></div></div>

      <div class="section-title">抖音账号</div>
      <div class="card panel">
        ${accountRows || '<p class="hint">还没有账号，先添加一个。</p>'}
        <div class="msg-add">
          <input class="input" id="new-account-name" placeholder="账号备注，例如：我的大号" maxlength="40">
          <button class="btn primary small" id="add-account">${ICONS.plus} 添加账号</button>
        </div>
        <p class="hint" style="margin-top:10px">建议只添加自己的抖音账号。登录：用抖音 App 扫码（需要另一块屏幕显示本页面），或在登录页画面里亲手操作、输入手机号走验证码登录。登录页打开后，另一台设备打开同一个面板可直接「接上登录页」，共同操作同一个二维码与实时画面。</p>
      </div>

      <div class="section-title">续火计划</div>
      <div class="card panel">
        <div class="kv">
          <span class="k">自动续火</span>
          <label class="switch"><input type="checkbox" id="set-auto" ${cfg.auto_enabled ? 'checked' : ''}><i></i></label>
        </div>
        <div class="form-grid">
          <div><label class="label">开始时间</label><input class="input" id="set-start" type="time" value="${cfg.schedule_time}"></div>
          <div><label class="label">补跑截止</label><input class="input" id="set-cutoff" type="time" value="${cfg.cutoff_time}"></div>
          <div><label class="label">发送间隔下限（秒）</label><input class="input" id="set-min" type="number" min="0" max="300" value="${cfg.min_interval}"></div>
          <div><label class="label">发送间隔上限（秒）</label><input class="input" id="set-max" type="number" min="0" max="300" value="${cfg.max_interval}"></div>
          <div><label class="label">失败重试次数</label><input class="input" id="set-attempts" type="number" min="1" max="10" value="${cfg.max_attempts}"></div>
          <div><label class="label">重试间隔（分钟）</label><input class="input" id="set-backoff" type="number" min="5" max="240" value="${cfg.retry_backoff_minutes}"></div>
        </div>
        <div class="kv" style="margin-top:8px">
          <span class="k">发送时显示浏览器（仅本机运行有效）</span>
          <label class="switch"><input type="checkbox" id="set-browser" ${cfg.show_browser ? 'checked' : ''}><i></i></label>
        </div>
        <p class="hint">每天从开始时间起自动续火；漏掉的、失败的会在截止时间前自动补跑。每位好友每天只算一把唯一键，成功即锁定，不会重复发送。</p>
        <div class="modal-actions"><button class="btn primary" id="save-settings">保存设置</button></div>
      </div>

      <div class="section-title">防风控</div>
      <div class="card panel">
        <div class="kv">
          <span class="k">物理级仿生操作（指尖微调 · 分段阻尼轨迹 · 拟人打字）</span>
          <label class="switch"><input type="checkbox" id="set-bionic" ${cfg.bionic_enabled ? 'checked' : ''}><i></i></label>
        </div>
        <div class="kv" style="margin-top:8px">
          <span class="k">安全验证雷达（遇验证码自动中止并告警）</span>
          <label class="switch"><input type="checkbox" id="set-radar" ${cfg.radar_enabled ? 'checked' : ''}><i></i></label>
        </div>
        <div class="kv" style="margin-top:8px"><span class="k">雷达状态</span><span id="radar-status" style="text-align:right">—</span></div>
        <p class="hint">仿生模式让每次点击都带随机指尖偏移与阻尼移动轨迹，打字按人的节奏分段输入；雷达在打开页面、每次发送前后自动扫描验证码 / 风控弹窗，一旦命中立即停止该账号任务，请到「实时画面」中人工完成验证。</p>
      </div>

      <div class="section-title">手机访问</div>
      <div class="card panel">
        <p class="hint" style="margin:0 0 10px">手机浏览器打开下面的地址即可使用；扫码直达当前站点（服务器部署时把地址换成你的公网域名/IP）。</p>
        <div class="phone-url"><span>${esc(primaryUrl)}</span><button class="icon-btn" data-copy="${esc(primaryUrl)}" title="复制">${ICONS.qr}</button></div>
        ${phoneUrls.map((url) => `
          <div class="phone-url"><span>${esc(url)}</span><button class="icon-btn" data-copy="${esc(url)}" title="复制">${ICONS.qr}</button></div>`).join('')}
        <div class="qr-box"><img src="/api/qr.png?text=${encodeURIComponent(primaryUrl)}" alt="手机访问二维码"></div>
        <p class="hint">二维码指向当前访问地址；手机扫码即可打开，可添加到主屏幕当 App。</p>
      </div>

      <div class="section-title">公网直连（给朋友用）</div>
      <div class="card panel">
        <p class="hint" style="margin:0 0 10px">手机自带公网 IPv6。填好域名和 Cloudflare API 令牌后，手机会自动把当前 IPv6 写进域名解析，朋友用域名即可直接打开本页面，不经过任何中转服务器。</p>
        <div class="kv"><span class="k">状态</span><span id="ddns-status" style="text-align:right">加载中…</span></div>
        <div class="form-grid" style="margin-top:8px">
          <div><label class="label">对外域名</label><input class="input" id="set-ddns-domain" maxlength="253" value="${esc(ddnsCfg.domain || '')}" placeholder="spark.missingwinter.love"></div>
          <div><label class="label">域名根域（Cloudflare 托管的那一级）</label><input class="input" id="set-ddns-zone" maxlength="253" value="${esc(ddnsCfg.zone || '')}" placeholder="missingwinter.love"></div>
        </div>
        <div style="margin-top:10px"><label class="label">Cloudflare API 令牌</label><input class="input" id="set-ddns-token" type="password" autocomplete="off" placeholder="${ddnsCfg.has_token ? '已保存，留空不修改' : '粘贴 Cloudflare API 令牌'}"></div>
        <div class="kv" style="margin-top:8px">
          <span class="k">自动更新解析</span>
          <label class="switch"><input type="checkbox" id="set-ddns-enabled" ${ddnsCfg.enabled ? 'checked' : ''}><i></i></label>
        </div>
        <p class="hint" id="ddns-hint">令牌在 Cloudflare 控制台「我的个人资料 → API 令牌 → 创建令牌」生成，权限选「区域 → DNS → 编辑」，范围只勾选你的根域。</p>
        <div class="modal-actions">
          <button class="btn ghost" id="ddns-sync">立即同步解析</button>
          <button class="btn primary" id="ddns-save">保存公网设置</button>
        </div>
      </div>

      <div class="section-title">安全</div>
      <div class="card panel">
        <p class="hint">${S.me.local ? '手机本机进入面板不需要密码；下面设置的密码用于局域网 / 公网访问。' : '修改访问密码后需要重新登录。'}</p>
        <div class="form-grid">
          <div><label class="label">原密码${S.me.local ? '（未设置过可留空）' : ''}</label><input class="input" id="pw-old" type="password" autocomplete="current-password"></div>
          <div><label class="label">新密码（至少 6 位）</label><input class="input" id="pw-new" type="password" autocomplete="new-password"></div>
        </div>
        <div class="modal-actions">
          ${S.me.local ? '' : `<button class="btn ghost" id="logout-btn">${ICONS.logout} 退出登录</button>`}
          <button class="btn primary" id="save-pw">${S.me.local ? '设置密码' : '修改密码'}</button>
        </div>
      </div>

      <div class="section-title">关于</div>
      <div class="card panel">
        <div class="kv"><span class="k">版本</span><span>火花管家 1.3.4</span></div>
        <div class="kv"><span class="k">内核</span><span>改编自 douyin-auto-fire</span></div>
        <div class="kv"><span class="k">许可</span><span>PolyForm Noncommercial 1.0.0</span></div>
        <p class="hint">仅供个人自用。抖音风控可能导致失败，请勿高频发送；请妥善保管服务器与访问密码。</p>
      </div>
    </div>`;

  $('#add-account').addEventListener('click', async () => {
    const name = $('#new-account-name').value.trim();
    if (!name) { toast('请输入账号备注', true); return; }
    try {
      await api('/accounts', { method: 'POST', body: { name } });
      toast('账号已添加，请点「登录」');
      await refreshOverview();
      renderSettings();
    } catch (e) { toast(e.message, true); }
  });

  $$('[data-toggle-account]').forEach((input) => {
    input.addEventListener('change', async () => {
      try {
        await api(`/accounts/${input.dataset.toggleAccount}`, { method: 'PATCH', body: { enabled: input.checked } });
        await refreshOverview();
      } catch (e) { toast(e.message, true); input.checked = !input.checked; }
    });
  });
  $$('[data-login]').forEach((btn) => btn.addEventListener('click', () => {
    const account = S.accounts.find((a) => a.id === Number(btn.dataset.login));
    if (!account) return;
    startLoginModal(account);
  }));
  $$('[data-check]').forEach((btn) => btn.addEventListener('click', async () => {
    btn.disabled = true;
    try {
      await api(`/accounts/${btn.dataset.check}/check`, { method: 'POST' });
      toast('正在检测登录，稍候…');
      pollCheck(Number(btn.dataset.check));
    } catch (e) { toast(e.message, true); btn.disabled = false; }
  }));
  $$('[data-upload]').forEach((btn) => btn.addEventListener('click', () => {
    const account = S.accounts.find((a) => a.id === Number(btn.dataset.upload));
    if (account) openUploadModal(account);
  }));
  $$('[data-delete-account]').forEach((btn) => btn.addEventListener('click', async () => {
    const account = S.accounts.find((a) => a.id === Number(btn.dataset.deleteAccount));
    if (!account) return;
    if (!confirm(`删除账号「${account.name}」？其好友、消息和今天的记录都会删除。`)) return;
    try {
      await api(`/accounts/${account.id}`, { method: 'DELETE' });
      toast('已删除');
      await refreshOverview();
      renderSettings();
    } catch (e) { toast(e.message, true); }
  }));
  $$('[data-copy]').forEach((btn) => btn.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(btn.dataset.copy);
      toast('已复制');
    } catch (e) {
      prompt('复制下面的地址：', btn.dataset.copy);
    }
  }));

  $('#save-settings').addEventListener('click', async () => {
    const saveBtn = $('#save-settings');
    saveBtn.disabled = true;
    try {
      await api('/settings', {
        method: 'PATCH',
        body: {
          auto_enabled: $('#set-auto').checked,
          schedule_time: $('#set-start').value,
          cutoff_time: $('#set-cutoff').value,
          min_interval: Number($('#set-min').value),
          max_interval: Number($('#set-max').value),
          max_attempts: Number($('#set-attempts').value),
          retry_backoff_minutes: Number($('#set-backoff').value),
          show_browser: $('#set-browser').checked,
          bionic_enabled: $('#set-bionic').checked,
          radar_enabled: $('#set-radar').checked,
        },
      });
      toast('设置已保存');
      await refreshOverview();
    } catch (e) {
      toast(e.message, true);
    } finally {
      saveBtn.disabled = false;
    }
  });

  $('#ddns-save').addEventListener('click', async () => {
    const btn = $('#ddns-save');
    btn.disabled = true;
    try {
      const body = {
        ddns_enabled: $('#set-ddns-enabled').checked,
        ddns_zone: $('#set-ddns-zone').value.trim(),
        ddns_domain: $('#set-ddns-domain').value.trim(),
      };
      const token = $('#set-ddns-token').value.trim();
      if (token) body.ddns_token = token;
      await api('/settings', { method: 'PATCH', body });
      $('#set-ddns-token').value = '';
      toast('公网设置已保存');
      refreshDdnsStatus();
    } catch (e) {
      toast(e.message, true);
    } finally {
      btn.disabled = false;
    }
  });

  $('#ddns-sync').addEventListener('click', async () => {
    const btn = $('#ddns-sync');
    btn.disabled = true;
    try {
      const r = await api('/ddns/sync', { method: 'POST' });
      toast(r.ok ? (r.changed ? `解析已更新为 ${r.ip}` : '解析本来就是最新的') : `同步失败：${r.error || '未知原因'}`, !r.ok);
      refreshDdnsStatus();
    } catch (e) {
      toast(e.message, true);
    } finally {
      btn.disabled = false;
    }
  });

  refreshDdnsStatus();
  refreshRadarStatus();
  const radarTimer = setInterval(() => {
    if (!document.getElementById('radar-status')) { clearInterval(radarTimer); return; }
    refreshRadarStatus();
  }, 5000);

  $('#save-pw').addEventListener('click', async () => {
    const oldPassword = $('#pw-old').value;
    const newPassword = $('#pw-new').value;
    if (newPassword.length < 6) { toast('新密码至少 6 位', true); return; }
    if (!S.me.local && !oldPassword) { toast('请填写原密码', true); return; }
    try {
      await api('/password', { method: 'POST', body: { old_password: oldPassword, new_password: newPassword } });
      toast('密码已修改');
      $('#pw-old').value = '';
      $('#pw-new').value = '';
    } catch (e) { toast(e.message, true); }
  });

  const logoutBtn = $('#logout-btn');
  if (logoutBtn) logoutBtn.addEventListener('click', async () => {
    try { await api('/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
    location.reload();
  });
}

async function refreshDdnsStatus() {
  const el = $('#ddns-status');
  if (!el) return;
  try {
    const d = await api('/ddns/status');
    const rt = d.runtime || {};
    const labels = { idle: '待检查', disabled: '未启用', not_configured: '未配置令牌', ok: '解析正常', updated: '解析已更新', error: '同步失败' };
    const rows = [`<b>${labels[rt.status] || rt.status || '未知'}</b>`];
    if (rt.current_ipv6) rows.push(`手机 IPv6：${esc(rt.current_ipv6)}`);
    if (rt.record_ipv6) rows.push(`域名指向：${esc(rt.record_ipv6)}`);
    if (rt.last_ok_at) rows.push(`上次成功：${esc(rt.last_ok_at)}`);
    if (rt.last_error) rows.push(`<span style="color:#d33">${esc(rt.last_error)}</span>`);
    el.innerHTML = rows.join('<br>');
    const hint = $('#ddns-hint');
    if (hint && d.domain) hint.innerHTML = `朋友访问地址：<b>http://${esc(d.domain)}:8899/</b>`;
  } catch (e) {
    el.textContent = e.message;
  }
}

async function refreshRadarStatus() {
  const el = $('#radar-status');
  if (!el) return;
  try {
    const st = await api('/run/state');
    const r = st.radar || {};
    const parts = [r.enabled === false ? '已停用' : '监控中', `已扫描 ${r.scans || 0} 次`];
    if (r.last_hit) {
      const kind = r.last_hit.kind === 'auth' ? '登录态失效' : '验证弹窗';
      parts.push(`<span style="color:#d33">⚠ 最近命中：${esc(kind)}「${esc(r.last_hit.label)}」（${esc(r.last_hit.stage)} · ${esc(r.last_hit.at)}）</span>`);
    } else if (r.last_scan_at) {
      parts.push(`上次扫描 ${esc(r.last_scan_at)}`);
    }
    el.innerHTML = parts.join('<br>');
  } catch (e) {
    el.textContent = e.message;
  }
}

async function pollCheck(accountId) {
  for (let i = 0; i < 40; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    try {
      const state = await api(`/accounts/${accountId}/login/state`);
      if (state.status === 'ok') {
        toast('登录正常');
        await refreshOverview();
        if (S.page === 'settings') renderSettings();
        return;
      }
      if (state.status === 'error') {
        toast(state.message || '检测失败', true);
        await refreshOverview();
        if (S.page === 'settings') renderSettings();
        return;
      }
    } catch (e) { return; }
  }
}

/* ------------------------------------------------------------------ */
/* 扫码登录 / 上传登录态                                                */
/* ------------------------------------------------------------------ */

let modalClose = null;
let modalCleanup = null;

function openModal(html, { onClose } = {}) {
  const root = $('#modal-root');
  root.innerHTML = html;
  root.classList.remove('hidden');
  const close = () => {
    root.classList.add('hidden');
    root.innerHTML = '';
    root.onclick = null;
    modalClose = null;
    if (modalCleanup) {
      const cleanup = modalCleanup;
      modalCleanup = null;
      try { cleanup(); } catch (e) { /* ignore */ }
    }
    if (onClose) onClose();
  };
  modalClose = close;
  root.onclick = (event) => {
    if (event.target === root || event.target.closest('[data-close]')) close();
  };
  return close;
}

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && modalClose) modalClose();
});

window.sparkfireOnPendingLogin = async () => {
  const account = window.sparkfirePendingAccount;
  window.sparkfirePendingAccount = null;
  const accountId = account && account.id;
  if (!accountId) { toast('登录完成，但没有找到对应账号，请回到设置页重新点「登录」', true); return; }
  try {
    await api(`/accounts/${accountId}/login/import-pending`, { method: 'POST' });
    toast('登录成功，登录态已导入');
  } catch (e) {
    toast(e.message, true);
  }
  refreshOverview();
  if (S.page === 'settings') renderSettings();
};

async function startLoginModal(account) {
  let stopped = false;
  let finished = false;
  let viewStarted = false;
  let viewTimer = null;
  let polling = false;
  let qrStamp = '';
  let attached = false;
  let cancelRequested = false;

  const close = openModal(`
    <div class="modal">
      <h3>登录「${esc(account.name)}」</h3>
      <p class="modal-sub">扫码登录（推荐）：用抖音 App 扫描下方二维码，二维码自动刷新不会过期；扫码之外的备选是下方「验证码登录」。</p>
      <div class="qr-area">
        <div class="qr-box"><img id="login-qr" alt="登录二维码" style="visibility:hidden"></div>
        <div class="qr-status" id="login-qr-status">正在打开登录页面…</div>
      </div>
      <div id="view-panel">
        <img id="view-img" alt="抖音登录页面实时画面" draggable="false" style="width:100%;border-radius:8px;border:1px solid #333;display:block;touch-action:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none">
        <div class="qr-status" id="view-status"></div>
        <p class="hint" style="margin-top:6px">点按画面＝点击页面；按住拖动可完成滑块验证；要打字时先点一下画面里的输入框，再在下面输入。画面每秒实时刷新。</p>
        <div style="display:flex;gap:8px;margin-top:8px">
          <input class="input" id="sms-phone" type="tel" inputmode="numeric" maxlength="11" placeholder="验证码登录：手机号" autocomplete="off">
          <button class="btn primary" id="sms-send" style="white-space:nowrap">发送验证码</button>
        </div>
        <div style="display:flex;gap:8px;margin-top:8px">
          <input class="input" id="sms-code" type="text" inputmode="numeric" maxlength="8" placeholder="短信验证码" autocomplete="one-time-code">
          <button class="btn primary" id="sms-verify" style="white-space:nowrap">验证并登录</button>
        </div>
        <p class="hint" style="margin-top:6px">第二选择：验证码登录。点「发送验证码」后若画面出现滑块验证，请在画面里拖动完成；收到短信后填入验证码并点「验证并登录」。</p>
        <div style="display:flex;gap:8px;margin-top:8px">
          <input class="input" id="view-text" type="text" maxlength="100" placeholder="验证码或其他文字（先点画面里的输入框）" autocomplete="off" autocapitalize="off">
          <button class="btn ghost" id="view-type" style="white-space:nowrap">输入</button>
          <button class="btn ghost" id="view-enter" style="white-space:nowrap">回车</button>
        </div>
      </div>
      <div class="modal-actions">
        <button class="btn ghost" data-close>关闭</button>
        <button class="btn danger" id="login-cancel">取消登录</button>
      </div>
    </div>`, {
    onClose: () => {
      stopped = true;
      stopTimers();
      // 接上别人已打开的登录页时，关闭只是断开本页，不能把共用的登录会话取消掉。
      if (!finished && (cancelRequested || !attached)) {
        api(`/accounts/${account.id}/login/cancel`, { method: 'POST' }).catch(() => {});
      }
      refreshOverview();
      if (S.page === 'settings') renderSettings();
    },
  });

  const viewStatusEl = $('#view-status');
  const viewImg = $('#view-img');
  const qrStatusEl = $('#login-qr-status');
  const img = $('#login-qr');

  viewImg.src = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';

  function stopTimers() {
    if (viewTimer) { clearInterval(viewTimer); viewTimer = null; }
  }

  function setStatus(text, st) {
    viewStatusEl.textContent = text;
    viewStatusEl.className = 'qr-status' + (st === 'ok' ? ' ok' : st === 'error' ? ' error' : '');
  }

  function refreshView() {
    if (stopped) return;
    const url = `/api/accounts/${account.id}/login/screen.png?t=${Date.now()}`;
    const probe = new Image();
    probe.onload = () => { if (!stopped) viewImg.src = url; };
    probe.src = url;
  }

  function startViewPolling() {
    if (viewTimer) return;
    viewTimer = setInterval(refreshView, 1000);
    refreshView();
  }

  let dragPoints = [];
  let dragging = false;

  function toViewport(ev) {
    const rect = viewImg.getBoundingClientRect();
    if (!rect.width || !rect.height) return [0, 0];
    const x = Math.min(Math.max((ev.clientX - rect.left) / rect.width * 1280, 0), 1279);
    const y = Math.min(Math.max((ev.clientY - rect.top) / rect.height * 900, 0), 899);
    return [x, y];
  }

  function sendViewInput(body) {
    api(`/accounts/${account.id}/login/view/input`, { method: 'POST', body }).catch(() => {});
  }

  viewImg.addEventListener('pointerdown', (ev) => {
    if (stopped || finished) return;
    ev.preventDefault();
    dragging = true;
    dragPoints = [toViewport(ev)];
    try { viewImg.setPointerCapture(ev.pointerId); } catch (e) { /* ignore */ }
  });

  viewImg.addEventListener('pointermove', (ev) => {
    if (!dragging) return;
    ev.preventDefault();
    const p = toViewport(ev);
    const last = dragPoints[dragPoints.length - 1];
    if (!last) return;
    const dx = p[0] - last[0];
    const dy = p[1] - last[1];
    if (dx * dx + dy * dy >= 9 && dragPoints.length < 120) dragPoints.push(p);
  });

  function endViewDrag(ev) {
    if (!dragging) return;
    dragging = false;
    if (ev && ev.clientX !== undefined) {
      const p = toViewport(ev);
      const last = dragPoints[dragPoints.length - 1];
      if (last && (Math.abs(p[0] - last[0]) > 0.5 || Math.abs(p[1] - last[1]) > 0.5)) dragPoints.push(p);
    }
    const pts = dragPoints;
    dragPoints = [];
    if (!pts.length) return;
    if (pts.length < 2) {
      sendViewInput({ kind: 'tap', x: Math.round(pts[0][0]), y: Math.round(pts[0][1]) });
    } else {
      sendViewInput({ kind: 'drag', points: pts.map(([x, y]) => [Math.round(x), Math.round(y)]) });
    }
  }

  viewImg.addEventListener('pointerup', endViewDrag);
  viewImg.addEventListener('pointercancel', endViewDrag);

  function sendText() {
    const value = ($('#view-text').value || '').trim();
    if (!value) return;
    sendViewInput({ kind: 'text', text: value });
    $('#view-text').value = '';
  }

  $('#view-type').addEventListener('click', sendText);
  $('#view-text').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter') { ev.preventDefault(); sendText(); }
  });
  $('#view-enter').addEventListener('click', () => sendViewInput({ kind: 'enter' }));

  const smsPhoneEl = $('#sms-phone');
  localStorage.removeItem('sparkfire_sms_phone');
  $('#sms-send').addEventListener('click', async () => {
    const phone = (smsPhoneEl.value || '').trim();
    if (!/^1[3-9]\d{9}$/.test(phone)) { toast('请输入 11 位手机号', true); return; }
    try {
      await api(`/accounts/${account.id}/login/sms/send`, { method: 'POST', body: { phone } });
      setStatus('验证码请求已发送：请留意手机短信；若画面出现滑块验证请拖动完成');
    } catch (e) { setStatus(e.message, 'error'); }
  });
  $('#sms-verify').addEventListener('click', async () => {
    const code = ($('#sms-code').value || '').trim();
    if (!/^\d{4,8}$/.test(code)) { toast('请输入短信验证码', true); return; }
    try {
      await api(`/accounts/${account.id}/login/sms/verify`, { method: 'POST', body: { code } });
      setStatus('验证码已提交，正在登录…');
    } catch (e) { setStatus(e.message, 'error'); }
  });

  async function beginView() {
    viewStarted = false;
    let start = null;
    try {
      start = await api(`/accounts/${account.id}/login/view/start`, { method: 'POST' });
    } catch (e) {
      setStatus(e.message, 'error');
      return;
    }
    if (stopped) {
      api(`/accounts/${account.id}/login/cancel`, { method: 'POST' }).catch(() => {});
      return;
    }
    viewStarted = true;
    finished = false;
    attached = !!(start && start.attached);
    if (attached) $('#login-cancel').textContent = '结束这次登录';
    setStatus(attached
      ? '已接上已打开的登录页：二维码与实时画面是同一个，任何一端操作都生效'
      : '正在连接抖音登录页…');
    startViewPolling();
    poll();
  }

  $('#login-cancel').addEventListener('click', () => {
    if (attached && !window.confirm('结束这次登录？其他设备上接上的同一个登录页也会一起关闭。')) return;
    cancelRequested = true;
    close();
  });

  beginView();

  async function poll() {
    if (stopped || polling) return;
    polling = true;
    try {
      const state = await api(`/accounts/${account.id}/login/state`);
      if (stopped) return;
      const st = state.status;
      if (state.message) setStatus(state.message, st);
      if (state.has_qr) {
        const stamp = String(state.qr_at);
        if (qrStamp !== stamp) {
          qrStamp = stamp;
          img.src = `/api/accounts/${account.id}/login/qr.png?t=${state.qr_at}`;
          qrStatusEl.textContent = '二维码自动刷新、不会过期：扫一扫即可登录';
          qrStatusEl.className = 'qr-status';
        }
        img.style.visibility = 'visible';
      } else if (qrStamp) {
        qrStamp = '';
        img.style.visibility = 'hidden';
        qrStatusEl.textContent = '当前不在扫码页签：回到画面点「扫码登录」即可显示二维码';
      }
      if (st === 'idle' && viewStarted) {
        finished = true;
        viewStarted = false;
        stopTimers();
        setStatus('登录会话已中断（引擎可能重启过），请关闭后重新登录', 'error');
        return;
      }
      if (st === 'ok') {
        finished = true;
        stopped = true;
        stopTimers();
        toast('登录成功');
        close();
        return;
      }
      if (st === 'cancelled') {
        finished = true;
        stopped = true;
        close();
        return;
      }
      if (st === 'error') {
        finished = true;
        return;
      }
      setTimeout(poll, 1500);
    } catch (e) {
      setTimeout(poll, 2500);
    } finally {
      polling = false;
    }
  }
}

function openUploadModal(account) {
  openModal(`
    <div class="modal">
      <h3>上传登录态「${esc(account.name)}」</h3>
      <p class="modal-sub">支持原项目生成的 storage-state.json，或浏览器扩展导出的 Cookie JSON</p>
      <label class="label">选择文件</label>
      <input class="input" type="file" id="state-file" accept=".json,application/json">
      <p class="hint">文件只保存在你的服务器上。上传后建议点一次「检测」确认登录有效。</p>
      <div class="modal-actions">
        <button class="btn ghost" data-close>取消</button>
        <button class="btn primary" id="upload-state">上传</button>
      </div>
    </div>`);
  $('#upload-state').addEventListener('click', async () => {
    const file = $('#state-file').files[0];
    if (!file) { toast('请选择文件', true); return; }
    const form = new FormData();
    form.append('file', file);
    try {
      await api(`/accounts/${account.id}/state`, { method: 'POST', form });
      toast('已上传，请点「检测」验证');
      modalClose?.();
      renderSettings();
    } catch (e) { toast(e.message, true); }
  });
}

/* ------------------------------------------------------------------ */
/* PWA                                                                 */
/* ------------------------------------------------------------------ */

if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  });
}

document.addEventListener('DOMContentLoaded', boot);
