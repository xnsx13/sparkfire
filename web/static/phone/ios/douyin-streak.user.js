// ==UserScript==
// @name         自动续火花（iOS 本地版）
// @namespace    sparkfire.local
// @version      1.1
// @description  每天自动给指定抖音好友发送续火花消息，全程在手机上本地完成，无服务器
// @match        https://www.douyin.com/*
// @run-at       document-idle
// @noframes
// ==/UserScript==

(function () {
  'use strict';

  // ============ 默认设置（好友在页面内「好友设置」里自行添加） ============
  var HOUR_FROM = 6;   // 允许发送的时间段
  var HOUR_TO = 23;
  var DEFAULT_MSG = '自动续火花';
  // ======================================================================

  var CHAT_URL = 'https://www.douyin.com/chat';
  var SEND_BUTTONS = [
    '[class*="messageMsgInputpublishBtn"]',
    '.e2e-send-msg-bt',
    'button[aria-label*="发送"]',
    '[role="button"][aria-label*="发送"]'
  ];
  var MESSAGE_INPUTS = [
    '[data-contents="true"]',
    '.DraftEditor-editor [contenteditable="true"]',
    '.DraftEditor-root [contenteditable="true"]',
    '[contenteditable="true"][data-placeholder*="发送消息"]',
    '[contenteditable="true"][aria-label*="消息"]',
    '[contenteditable="true"]',
    'textarea[placeholder*="消息"]'
  ];
  var SEARCH_INPUTS = [
    'input[placeholder*="搜索"]',
    '[role="textbox"][placeholder*="搜索"]',
    'input[aria-label*="搜索"]'
  ];
  var CONV_ROWS = '[data-e2e="conversation-item"], [class*="conversationConversationItem"]';
  var CONV_TITLES = [
    '[class*="conversationConversationItemtitle"]',
    '[class*="ConversationItemTitle"]',
    '[class*="ConversationItemtitle"]',
    '[class*="conversation-item-title"]'
  ].join(',');
  var SEARCH_ITEMS = '[class*="SearchPanelitembox"], [class*="SearchPanelitem-box"], [class*="SearchPanelitem_box"]';
  var SEARCH_NAMES = [
    '[class*="SearchPanelitemtitle"]',
    '[class*="SearchPanelitemTitle"]',
    '[class*="SearchPanelitem_title"]',
    '[class*="SearchPanelitem-title"]',
    '[class*="SearchPanelitemname"]',
    '[class*="SearchPanelitemName"]',
    '[class*="SearchPanelitem_name"]',
    '[class*="SearchPanelitem-name"]'
  ].join(',');
  var SEARCH_CHAT_BTN = '[class*="SearchPanelitemchat_btn"]';
  var LATEST_OUTGOING =
    '.messageMessageListlist [data-index="0"] ' +
    '.messageMessageBoxmessageBox:has(.messageMessageBoxcontentBox.messageMessageBoxisFromMe)';
  var FAILURE_MARKERS = [
    '[aria-label*="重试"]',
    '[title*="重试"]',
    '[class*="SendStatusretry"]',
    '[class*="SendFailed"]',
    '[class*="sendFailed"]'
  ].join(',');

  var KEY_FRIENDS = 'sparkfire_ios_friends';
  var KEY_LAST_RUN = 'sparkfire_ios_last_run';
  var KEY_LOG = 'sparkfire_ios_log';

  function loadFriends() {
    try {
      var arr = JSON.parse(localStorage.getItem(KEY_FRIENDS) || '[]');
      if (Array.isArray(arr)) {
        return arr.filter(function (f) { return f && f.name && f.message; });
      }
    } catch (e) { }
    return [];
  }

  function saveFriends(arr) {
    localStorage.setItem(KEY_FRIENDS, JSON.stringify(arr));
  }

  function localDateKey() {
    var d = new Date();
    return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate();
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  function waitFor(fn, timeoutMs, intervalMs) {
    intervalMs = intervalMs || 500;
    return new Promise(function (resolve) {
      var t0 = Date.now();
      (function poll() {
        var v;
        try { v = fn(); } catch (e) { v = null; }
        if (v) return resolve(v);
        if (Date.now() - t0 > timeoutMs) return resolve(null);
        setTimeout(poll, intervalMs);
      })();
    });
  }

  var box, lineEl, panel = null, draft = [];

  function ui(t) {
    if (!box) {
      box = document.createElement('div');
      box.style.cssText = 'position:fixed;left:12px;right:12px;bottom:16px;z-index:2147483647;' +
        'background:rgba(18,18,26,.96);color:#fff;border:1px solid #ff6b1a;border-radius:12px;' +
        'padding:10px 14px;font:14px/1.6 -apple-system,sans-serif;box-shadow:0 4px 24px rgba(0,0,0,.5)';
      var titleRow = document.createElement('div');
      titleRow.style.cssText = 'display:flex;align-items:center;justify-content:space-between';
      var titleEl = document.createElement('div');
      titleEl.textContent = '自动续火花';
      titleEl.style.cssText = 'font-weight:600;color:#ff6b1a';
      var gear = document.createElement('div');
      gear.textContent = '好友设置';
      gear.style.cssText = 'font-size:12px;color:#ffb37e;text-decoration:underline;cursor:pointer;padding-left:12px';
      gear.onclick = function () { openSettings('修改后点「保存」立即生效。'); };
      titleRow.appendChild(titleEl);
      titleRow.appendChild(gear);
      lineEl = document.createElement('div');
      box.appendChild(titleRow);
      box.appendChild(lineEl);
      document.documentElement.appendChild(box);
    }
    lineEl.textContent = t;
  }

  function inputCss() {
    return 'width:100%;box-sizing:border-box;background:#12121a;color:#e8e8f0;border:1px solid #33334a;' +
      'border-radius:8px;padding:10px 12px;font-size:16px;margin-bottom:8px;-webkit-appearance:none';
  }

  function btnCss(primary) {
    return 'width:100%;border-radius:10px;padding:11px;font-size:16px;font-weight:600;margin-bottom:8px;' +
      (primary ? 'border:none;background:#ff6b1a;color:#fff' : 'border:1px solid #44445e;background:#2c2c42;color:#cfcfe0');
  }

  function closeSettings() {
    if (panel) { panel.parentNode.removeChild(panel); panel = null; }
  }

  function openSettings(hint) {
    if (panel) return;
    draft = loadFriends().slice();
    panel = document.createElement('div');
    panel.style.cssText = 'position:fixed;left:0;top:0;right:0;bottom:0;z-index:2147483647;' +
      'background:rgba(8,8,12,.85);display:flex;align-items:center;justify-content:center;padding:16px;' +
      'font:16px/1.6 -apple-system,sans-serif';
    var card = document.createElement('div');
    card.style.cssText = 'width:100%;max-width:440px;max-height:82vh;overflow:auto;background:#1a1a26;' +
      'color:#e8e8f0;border:1px solid #33334a;border-radius:14px;padding:18px;box-sizing:border-box';
    panel.appendChild(card);

    var h = document.createElement('div');
    h.textContent = '自动续火花 · 好友设置';
    h.style.cssText = 'font-weight:700;font-size:17px;color:#ff6b1a;margin-bottom:4px';
    card.appendChild(h);

    var tip = document.createElement('div');
    tip.textContent = hint || '好友昵称要和抖音聊天列表里显示的完全一致；消息内容可自定义。';
    tip.style.cssText = 'font-size:13px;color:#9a9ab0;margin-bottom:12px';
    card.appendChild(tip);

    var list = document.createElement('div');
    list.style.cssText = 'margin-bottom:12px';
    card.appendChild(list);

    var nameInput = document.createElement('input');
    nameInput.type = 'text';
    nameInput.placeholder = '好友昵称（与聊天列表一致）';
    nameInput.style.cssText = inputCss();
    var msgInput = document.createElement('input');
    msgInput.type = 'text';
    msgInput.placeholder = '要发送的消息';
    msgInput.value = DEFAULT_MSG;
    msgInput.style.cssText = inputCss();
    card.appendChild(nameInput);
    card.appendChild(msgInput);

    var addBtn = document.createElement('button');
    addBtn.textContent = '添加好友';
    addBtn.style.cssText = btnCss(false);
    card.appendChild(addBtn);

    var saveBtn = document.createElement('button');
    saveBtn.textContent = '保存';
    saveBtn.style.cssText = btnCss(true);
    card.appendChild(saveBtn);

    var cancelBtn = document.createElement('button');
    cancelBtn.textContent = '关闭';
    cancelBtn.style.cssText = btnCss(false);
    card.appendChild(cancelBtn);

    function renderList() {
      list.textContent = '';
      if (!draft.length) {
        var empty = document.createElement('div');
        empty.textContent = '还没有好友，先在下面添加一位。';
        empty.style.cssText = 'font-size:14px;color:#77778c;padding:6px 0';
        list.appendChild(empty);
        return;
      }
      draft.forEach(function (f, i) {
        var row = document.createElement('div');
        row.style.cssText = 'display:flex;align-items:center;gap:8px;background:#24243a;border-radius:8px;padding:8px 10px;margin-bottom:6px';
        var info = document.createElement('div');
        info.style.cssText = 'flex:1;min-width:0';
        var n1 = document.createElement('div');
        n1.textContent = f.name;
        n1.style.cssText = 'font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap';
        var n2 = document.createElement('div');
        n2.textContent = '消息：' + f.message;
        n2.style.cssText = 'font-size:13px;color:#9a9ab0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap';
        info.appendChild(n1);
        info.appendChild(n2);
        var del = document.createElement('button');
        del.textContent = '删除';
        del.style.cssText = 'background:none;border:1px solid #55556e;color:#ff9d9d;border-radius:6px;padding:4px 10px;font-size:13px';
        del.onclick = function () { draft.splice(i, 1); renderList(); };
        row.appendChild(info);
        row.appendChild(del);
        list.appendChild(row);
      });
    }

    function tryAdd() {
      var name = (nameInput.value || '').trim();
      var msg = (msgInput.value || '').trim() || DEFAULT_MSG;
      if (!name) { tip.textContent = '请先填写好友昵称。'; return; }
      if (draft.some(function (f) { return f.name === name; })) {
        tip.textContent = '「' + name + '」已在列表里。';
        return;
      }
      draft.push({ name: name, message: msg });
      nameInput.value = '';
      tip.textContent = '已加入「' + name + '」，可继续添加，最后点「保存」。';
      renderList();
    }

    addBtn.onclick = tryAdd;
    nameInput.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.isComposing) tryAdd(); });
    msgInput.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.isComposing) tryAdd(); });

    saveBtn.onclick = function () {
      draft = draft.filter(function (f) { return f && f.name && f.message; });
      if (!draft.length) { tip.textContent = '请至少添加一位好友后再保存。'; return; }
      saveFriends(draft);
      closeSettings();
      ui('已保存 ' + draft.length + ' 位好友，开始执行…');
      if (location.pathname.indexOf('/chat') !== -1) run();
      else location.href = CHAT_URL;
    };
    cancelBtn.onclick = closeSettings;

    renderList();
    document.documentElement.appendChild(panel);
    setTimeout(function () { try { nameInput.focus(); } catch (e) { } }, 300);
  }

  function visible(el) {
    if (!el) return false;
    var r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    var s = getComputedStyle(el);
    return s.display !== 'none' && s.visibility !== 'hidden';
  }

  function firstVisible(selectors, root) {
    root = root || document;
    for (var i = 0; i < selectors.length; i++) {
      var els = root.querySelectorAll(selectors[i]);
      for (var j = 0; j < els.length; j++) {
        if (visible(els[j])) return els[j];
      }
    }
    return null;
  }

  function markerPresent(scope) {
    try { return !!scope.querySelector(FAILURE_MARKERS); } catch (e) { return false; }
  }

  function editorText(editor) {
    return (editor.innerText || editor.value || '').replace(/[\s\u200B-\u200D\uFEFF]+/g, ' ').trim();
  }

  function normalize(s) {
    return (s || '').replace(/[\s\u200B-\u200D\uFEFF]+/g, ' ').trim();
  }

  async function openConversation(name) {
    // 路由 1：左侧最近会话列表，精确匹配昵称后点击
    var rows = document.querySelectorAll(CONV_ROWS);
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      if (!visible(row)) continue;
      var t = row.querySelector(CONV_TITLES);
      if (t && normalize(t.textContent) === name) {
        row.click();
        if (await waitFor(function () { return firstVisible(MESSAGE_INPUTS); }, 12000)) return true;
        return false;
      }
    }
    // 路由 2：搜索框搜索后点「发消息」
    var search = firstVisible(SEARCH_INPUTS);
    if (!search) return false;
    search.focus();
    if (search.tagName === 'INPUT') {
      var setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
      setter.call(search, '');
      search.dispatchEvent(new Event('input', { bubbles: true }));
      setter.call(search, name);
      search.dispatchEvent(new Event('input', { bubbles: true }));
    } else {
      search.textContent = '';
      search.textContent = name;
      search.dispatchEvent(new InputEvent('input', { bubbles: true, data: name }));
    }
    await sleep(2500);
    var items = document.querySelectorAll(SEARCH_ITEMS);
    for (var k = 0; k < items.length; k++) {
      var item = items[k];
      var nm = item.querySelector(SEARCH_NAMES);
      if (!nm || normalize(nm.textContent) !== name) continue;
      var btn = item.querySelector(SEARCH_CHAT_BTN);
      if (btn && visible(btn)) {
        btn.click();
        if (await waitFor(function () { return firstVisible(MESSAGE_INPUTS); }, 12000)) return true;
      }
    }
    return false;
  }

  async function sendMessage(name, text) {
    var editor = firstVisible(MESSAGE_INPUTS);
    if (!editor) return '输入框不可见';
    editor.click();
    editor.focus();
    await sleep(300);

    var ok = document.execCommand('insertText', false, text);
    if (!ok || editorText(editor).indexOf(normalize(text)) === -1) {
      if (editor.tagName === 'TEXTAREA' || editor.tagName === 'INPUT') {
        var setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value') ||
          Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
        setter.set.call(editor, text);
        editor.dispatchEvent(new Event('input', { bubbles: true }));
      } else {
        editor.textContent = text;
        editor.dispatchEvent(new InputEvent('input', { bubbles: true, data: text }));
      }
    }
    var written = await waitFor(function () {
      return editorText(editor).indexOf(normalize(text)) !== -1;
    }, 5000);
    if (!written) return '文字未能写入输入框';

    await sleep(300);
    var sendBtn = firstVisible(SEND_BUTTONS);
    if (sendBtn) {
      sendBtn.click();
    } else {
      editor.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true }));
    }

    var confirmed = await waitFor(function () {
      var latest = document.querySelector(LATEST_OUTGOING);
      if (!latest) return null;
      var content = latest.querySelector('[data-e2e="msg-item-content"]') || latest;
      if (markerPresent(latest)) return { fail: true };
      return normalize(content.innerText).indexOf(normalize(text)) !== -1 ? { ok: true } : null;
    }, 15000);
    if (!confirmed) return '已触发发送，但未能确认成功（为避免重复不自动重试）';
    if (confirmed.fail) return '页面提示发送失败';
    await sleep(800); // 稍等状态栏稳定
    var latest2 = document.querySelector(LATEST_OUTGOING);
    if (latest2 && markerPresent(latest2)) return '页面提示发送失败';
    return '';
  }

  var running = false;

  async function run() {
    if (running) return;
    running = true;
    try {
      var now = new Date();
      if (now.getHours() < HOUR_FROM || now.getHours() > HOUR_TO) {
        return; // 不在时间窗内，静默退出
      }
      var today = localDateKey();
      var force = location.href.indexOf('sparkfire_run=1') !== -1;
      if (!force && localStorage.getItem(KEY_LAST_RUN) === today) return;

      if (location.pathname.indexOf('/chat') === -1) {
        location.href = CHAT_URL + (force ? '?sparkfire_run=1' : '');
        return;
      }

      var FRIENDS = loadFriends();
      if (!FRIENDS.length) {
        openSettings('第一次使用：先添加要续火花的好友和消息，保存后自动开始。');
        return;
      }

      var KEY_SENT = 'sparkfire_ios_sent_' + today;
      var sentToday = [];
      try { sentToday = JSON.parse(localStorage.getItem(KEY_SENT) || '[]'); } catch (e) { }

      ui('页面加载中，等待登录状态…');
      var ready = await waitFor(function () {
        if (document.body.innerText.indexOf('扫码登录') !== -1 ||
            document.body.innerText.indexOf('验证码登录') !== -1) return 'login';
        return firstVisible(SEARCH_INPUTS) || document.querySelector(CONV_ROWS) ? 'ready' : null;
      }, 60000, 1000);
      if (ready === 'login') {
        ui('请先扫码登录抖音网页版（只需一次）');
        return;
      }
      if (!ready) {
        ui('页面没加载出私信界面。请确认已把本站设置改为「请求桌面网站」后刷新重试。');
        return;
      }

      var log = [];
      for (var i = 0; i < FRIENDS.length; i++) {
        var f = FRIENDS[i];
        if (!force && sentToday.indexOf(f.name) !== -1) {
          log.push(f.name + ': ✔ 今天已发过，跳过');
          continue;
        }
        ui('(' + (i + 1) + '/' + FRIENDS.length + ') 正在打开「' + f.name + '」的对话…');
        var opened = await openConversation(f.name);
        if (!opened) {
          log.push(f.name + ': ✘ 找不到对话，请确认昵称与抖音里完全一致，且最近与该好友有过聊天');
          continue;
        }
        await sleep(1200);
        ui('(' + (i + 1) + '/' + FRIENDS.length + ') 正在给「' + f.name + '」发送…');
        var err = await sendMessage(f.name, f.message);
        if (err) {
          log.push(f.name + ': ✘ ' + err);
        } else {
          sentToday.push(f.name);
          localStorage.setItem(KEY_SENT, JSON.stringify(sentToday));
          log.push(f.name + ': ✔ 已发送');
        }
        if (i < FRIENDS.length - 1) await sleep(4000 + Math.random() * 4000);
      }

      localStorage.setItem(KEY_LOG, today + ' ' + log.join(' | '));
      var allOk = log.every(function (l) { return l.indexOf('✔') !== -1; });
      if (allOk) localStorage.setItem(KEY_LAST_RUN, today);
      ui((allOk ? '今天已完成 ✔ ' : '部分未完成：') + log.join('；') + '（可关闭此页面）');
    } finally {
      running = false;
    }
  }

  run().catch(function (e) {
    ui('出错：' + (e && e.message ? e.message : e));
  });
})();
