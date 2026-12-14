/* 主程式：登入（電腦版）、上方分頁、頁面切換、版本更新提示。 */
(function (global) {
  'use strict';
  const { $, h } = global.UI;
  const P = global.Platform;

  const App = { pages: {}, cur: null, curName: '' };
  const TABS = [
    ['home', '🏠 首頁', null], ['catalog', '📚 單元目錄', 'LEARN'], ['classroom', '🎬 術科上課', 'LEARN'], ['written', '📝 學科測驗', 'LEARN'],
    ['studio', '🎭 人物與分鏡', 'STUDIO'], ['records', '📈 學習紀錄', 'RPT'], ['admin', '⚙️ 系統', null],
  ];

  App.register = (name, page) => { App.pages[name] = page; };

  App.go = async function (name, arg) {
    if (App.cur && App.cur.leave) { try { App.cur.leave(); } catch (e) { /* 離開頁面時的清理錯誤不影響切換 */ } }
    const page = App.pages[name] || App.pages.home;
    App.cur = page; App.curName = name; App.curArg = typeof arg === 'string' ? arg : '';
    document.body.dataset.page = name;
    global.UI.$$('#tabs button').forEach((b) => { b.classList.toggle('on', b.dataset.p === name); if (b.dataset.p === name) b.scrollIntoView({ block: 'nearest', inline: 'nearest' }); });
    const main = $('#main');
    main.innerHTML = '';
    main.scrollTop = 0;
    try { await page.render(main, arg); } catch (e) { console.error(e); main.append(h('div', { class: 'card err' }, '畫面載入失敗：' + e.message)); }
    const hs = name + (arg && typeof arg === 'string' ? '/' + arg : '');
    if (location.hash.slice(1) !== hs) history.replaceState(null, '', '#' + hs);
  };

  function buildTabs() {
    const nav = $('#tabs');
    nav.innerHTML = '';
    // 視窗窄的時候分頁可以左右捲：滑鼠滾輪也能捲（沒有捲軸，避免擋住按鈕）
    if (!nav._wheel) {
      nav._wheel = true;
      nav.addEventListener('wheel', (e) => { if (nav.scrollWidth > nav.clientWidth && Math.abs(e.deltaY) > Math.abs(e.deltaX)) { nav.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
    }
    for (const [p, label, func] of TABS) {
      if (func && !P.can(func, 1)) continue;
      nav.append(h('button', { 'data-p': p, onclick: () => App.go(p) }, label));
    }
    const u = $('#btnUser');
    if (P.desktop && P.user) {
      u.textContent = '👤 ' + P.user.name;
      u.onclick = () => global.UI.menu(u, [
        { text: '修改密碼', run: changePw },
        { text: '登出', run: logout },
      ]);
    } else {
      u.textContent = P.mobileApp ? '📱 手機版' : '🌐 線上版';
      u.onclick = () => App.go('admin');
    }
  }

  async function changePw() {
    const o = h('input', { type: 'password', placeholder: '舊密碼' }), n = h('input', { type: 'password', placeholder: '新密碼（至少 6 個字）' });
    global.UI.dialog({ title: '修改密碼', body: h('div', { class: 'form' }, o, n), buttons: [{ text: '取消' }, { text: '儲存', cls: 'primary', onclick: async () => {
      try { await P.api('password', { old: o.value, new: n.value }); global.UI.toast('密碼已更新', 'ok'); } catch (e) { global.UI.toast(e.message, 'err'); return false; }
    } }] });
  }
  async function logout() {
    await P.api('logout').catch(() => 0);
    P.setSession(''); P.user = null;
    location.reload();
  }

  // ---------------------------------------------------------------- 電腦版：等資料庫、建立管理員、登入
  async function waitReady() {
    const msg = $('#splashMsg');
    for (let i = 0; i < 400; i++) {
      try {
        const st = await P.get('state');
        P.state = st;
        if (st.error) { msg.textContent = st.error; return null; }
        if (st.ready) return st;
        msg.textContent = i > 6 ? '第一次使用要建立資料庫，大約 20～30 秒，請稍候…' : '資料庫啟動中…';
      } catch (e) { msg.textContent = e.message; }
      await new Promise((r) => setTimeout(r, 600));
    }
    return null;
  }
  function loginDialog(st) {
    return new Promise((resolve) => {
      const setup = !st.has_users;
      const uid = h('input', { placeholder: '帳號', value: setup ? 'admin' : (st.last_user || '') });
      const name = h('input', { placeholder: '姓名' });
      const pw = h('input', { type: 'password', placeholder: setup ? '密碼（至少 6 個字）' : '密碼' });
      const err = h('div', { class: 'err-msg' });
      const go = async () => {
        try {
          const r = await P.api(setup ? 'setup' : 'login', { uid: uid.value, name: name.value || uid.value, pw: pw.value });
          P.setSession(r.session); P.user = r.user; close(); resolve(r.user);
        } catch (e) { err.textContent = e.message; }
      };
      pw.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
      const body = h('div', { class: 'form login' },
        h('div', { class: 'login-logo' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('div', {}, h('b', {}, '資料助秘長期照顧服務員技術士考試動漫CAI'), h('small', {}, 'v' + global.PC_VERSION))),
        setup ? h('p', { class: 'hint' }, '第一次使用：請建立系統管理員帳號。之後可以在「系統」新增督導、照服員學員帳號，或一鍵建立「虛擬範例」帳號來試用。') : null,
        uid, setup ? name : null, pw, err,
        !setup ? h('p', { class: 'hint small' }, '想先試用？請管理員在「系統 → 虛擬範例」建立範例帳號（例如 demo_s1／demo123）。') : null);
      const close = global.UI.dialog({ title: setup ? '建立系統管理員' : '登入', body, modal: true, width: '420px', buttons: [{ text: setup ? '建立並登入' : '登入', cls: 'primary', onclick: () => { go(); return false; } }] });
      setTimeout(() => (setup || uid.value ? pw : uid).focus(), 60);
    });
  }

  // 手機 App 外殼呼叫：返回鍵（回傳 true＝網頁自己處理了）、切到背景時暫停遊戲
  global.__zmsBack = function () {
    if (global.Guide && global.Guide.running && global.Guide.running()) { global.Guide.stop(); return true; }
    const dl = document.querySelectorAll('.dlg-back');
    if (dl.length) { const x = dl[dl.length - 1].querySelector('.dlg-x'); if (x) { x.click(); return true; } return false; }
    if (document.fullscreenElement) { document.exitFullscreen(); return true; }
    if (App.curName && App.curName !== 'home') { App.go('home'); return true; }
    return false;
  };
  global.__zmsPause = function () {
    const c = App.pages.classroom;
    if (App.curName === 'classroom' && c && c.autoPause) c.autoPause();
    if (global.Guide) global.Guide.stop();
  };

  App.start = async function () {
    document.title = '資料助秘長期照顧服務員技術士考試動漫CAI';
    if (P.desktop) {
      const st = await waitReady();
      if (!st) return;
      if (st.user && P.sid) P.user = st.user;
      else await loginDialog(st);
      P.state = await P.get('state');
      P.onLoggedOut = () => { global.UI.toast('登入已過期，請重新登入', 'err'); setTimeout(() => location.reload(), 1500); };
    } else if ('serviceWorker' in navigator && !P.mobileApp && location.protocol === 'https:') {
      navigator.serviceWorker.register('sw.js').catch(() => 0);
    }
    try { await global.Course.load(); } catch (e) { $('#splashMsg').textContent = '課程資料載入失敗：' + e.message; return; }
    $('#splash').remove();
    buildTabs();
    const hash = location.hash.slice(1) || 'home';
    const first = hash.split('/')[0];
    await App.go(App.pages[first] ? first : 'home', hash.includes('/') ? hash.slice(first.length + 1) : undefined);
    global.addEventListener('hashchange', () => {
      const hs = location.hash.slice(1) || 'home';
      const cur = App.curName + (App.curArg ? '/' + App.curArg : '');
      if (hs === cur) return;
      const f = hs.split('/')[0];
      if (App.pages[f]) App.go(f, hs.includes('/') ? hs.slice(f.length + 1) : undefined);
    });
    setTimeout(App.checkUpdate, 2500);
    setTimeout(() => global.Guide && global.Guide.autoStart(), 900);
  };

  /** 版本更新：電腦版問程式核心（GitHub Releases）；線上版比對 version.json；手機 App 查 Release 檔案 */
  App.checkUpdate = async function (manual) {
    try {
      let info = null;
      if (P.desktop) {
        const r = await P.get('update_check');
        if (!r.latest && r.info) info = { version: r.info.version, notes: r.info.notes, install: P.can('SYS', 2) && !!r.info.name, page: r.info.page };
        else if (manual) global.UI.toast(r.note || '已經是最新版（' + r.current + '）', 'ok');
      } else if (P.mobileApp) {
        const r = await fetch('https://api.github.com/repos/achir1015/zms-skillcai/releases/latest').then((x) => x.json());
        const v = (r.tag_name || '').replace(/^v/, '');
        const want = P.ios ? 'ZMSSkillCAI-ios.ipa' : '-android.apk';
        if (v && newer(v, global.PC_VERSION) && (r.assets || []).some((a) => a.name.includes(want))) info = { version: v, notes: r.body || '', page: P.ios ? 'https://achir1015.github.io/zms-skillcai/ios/' : r.html_url };
        else if (manual) global.UI.toast('已經是最新版（' + global.PC_VERSION + '）', 'ok');
      } else {
        const r = await fetch('version.json', { cache: 'no-store' }).then((x) => x.json());
        if (newer(r.version, global.PC_VERSION)) info = { version: r.version, notes: '線上版重新整理就會更新', reload: true };
        else if (manual) global.UI.toast('已經是最新版（' + global.PC_VERSION + '）', 'ok');
      }
      if (info) showUpdate(info);
    } catch (e) { if (manual) global.UI.toast('無法檢查更新：' + e.message, 'err'); }
  };
  function newer(a, b) {
    const x = String(a).split('.').map(Number), y = String(b).split('.').map(Number);
    for (let i = 0; i < 3; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); }
    return false;
  }
  function showUpdate(info) {
    const btns = [{ text: '稍後' }];
    if (info.reload) btns.push({ text: '立即更新', cls: 'primary', onclick: () => location.reload(true) });
    else if (info.install) btns.push({ text: '下載並安裝', cls: 'primary', onclick: async () => {
      global.UI.toast('下載中，完成後會自動關閉並安裝新版…', 'ok');
      try { await P.api('update_install'); } catch (e) { global.UI.toast(e.message, 'err'); }
    } });
    else if (info.page) btns.push({ text: '前往下載', cls: 'primary', onclick: () => P.openUrl(info.page) });
    global.UI.dialog({ title: '🎉 有新版本 ' + info.version, body: h('div', {}, h('p', {}, '目前版本 ' + global.PC_VERSION + '，可以更新到 ' + info.version + '。'), h('pre', { class: 'notes' }, (info.notes || '').slice(0, 1500))), buttons: btns });
  }

  /** 秒數 → 「1 小時 5 分」 */
  global.fmtDur = function (s) {
    s = Math.round(s || 0);
    if (s < 60) return s + ' 秒';
    const m = Math.floor(s / 60), hr = Math.floor(m / 60);
    return hr ? hr + ' 小時 ' + (m % 60) + ' 分' : m + ' 分';
  };
  global.fmtClock = (s) => { s = Math.round(s || 0); const m = Math.floor(s / 60); return (m < 10 ? '0' : '') + m + ':' + String(s % 60).padStart(2, '0'); };

  /** 課程進度百分比 */
  App.percent = function (progress) {
    progress = progress || {};
    const C = global.Course; const n = C.lessons.length || 1;
    const p = C.lessons.filter((L) => (progress[L.id] || {}).status === 'passed').length;
    return { passed: p, total: C.lessons.length, pct: Math.round((p * 100) / n) };
  };

  global.App = App;
})(window);
