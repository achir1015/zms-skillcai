/* 上課：① 單元簡報（講師配音，七種語言）→ ② 故事學習本（像小說一章一章讀）→ ③ 故事影片（寫實演出、真實特寫、真人配音）→ ④ 實務示範（官方術科示範影片，去除片頭，密碼解鎖）→ ⑤ 測驗（單選＋複選，80 分通過）；另有「評審表」對照。
 * 上課時間、讀到第幾章、看到第幾個分鏡、測驗結果都記在學習紀錄。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const C = global.Course;
  const S = global.Store;
  const FILM_REMOTE = 'https://achir1015.github.io/zms-skillcai/assets/film/';   // 手機 App 不內附影片，從線上版串流
  const STAGES = [['slides', '① 單元簡報'], ['book', '② 故事學習本'], ['anime', '③ 故事影片'], ['demo', '④ 實務示範'], ['quiz', '⑤ 測驗'], ['audit', '📋 評審表對照']];
  // 簡報講師配音語言：中文、英文、日文用 IndexTTS 真人聲；印尼、越南、泰、韓文 IndexTTS 不支援，改用免費神經語音
  const VOICE_REMOTE = 'https://achir1015.github.io/zms-skillcai/assets/voice/s/';
  const SLIDE_LANGS = [['zh', '台灣華語'], ['en', 'English（美語）'], ['id', 'Bahasa Indonesia'], ['vi', 'Tiếng Việt'], ['th', 'ภาษาไทย'], ['ja', '日本語'], ['ko', '한국어']];

  const page = {
    async render(main, arg) {
      const [id, stage] = String(arg || '').split('/');
      const L = C.lesson(id) || C.lessons[0];
      this.L = L;
      this.u = await C.unit(L.id);
      this.open = await S.openLesson(L.id);
      this.sid = this.open.session_id;
      this.secs = 0;
      const dr = this.open.draft || {};
      this.chapter = dr.step && dr.stage === 'book' ? dr.step : 0;
      this.slide = dr.step && dr.stage === 'slides' ? dr.step : 0;
      this.startTimer();
      const u = this.u;
      const prog = this.open.progress || {};
      this.head = h('section', { class: 'card unit-head' },
        h('div', { class: 'uh-left' },
          h('div', { class: 'uh-no' }, '單元 ' + u.id),
          h('div', {}, h('h1', {}, u.story_title), h('p', { class: 'muted' }, u.title + '・評審題號 ' + u.audit.length + ' 項'),
            h('div', { class: 'cast-row' }, u.cast.map((k) => h('span', { class: 'cast-chip', style: { borderColor: C.who(k).color } },
              h('img', { src: 'assets/cast/' + k + '_face.png', alt: '' }), C.who(k).name, h('small', {}, C.who(k).role)))))),
        h('div', { class: 'uh-right' }, prog.status === 'passed' ? h('span', { class: 'pill ok' }, '✅ 已通過') : h('span', { class: 'pill' }, '📖 學習中'),
          h('button', { onclick: () => global.App.go('catalog') }, '◀ 單元目錄')));
      this.tabs = h('div', { class: 'subtabs stage-tabs' }, STAGES
        .map(([k, t]) => h('button', { 'data-k': k, onclick: () => this.go(k) }, t)));
      this.box = h('div', { class: 'stage-box' });
      main.append(this.head, this.tabs, this.box);
      await this.go(stage || (dr.stage && dr.stage !== 'explain' ? dr.stage : 'slides'));
    },

    leave() {
      if (this.player) { this.player.destroy(); this.player = null; }
      clearInterval(this.timer);
      document.removeEventListener('keydown', this.onKey);
      if (this.sid) { this.flush(); S.endSession(this.sid, this.L.id, 'break'); this.sid = 0; }
    },
    autoPause() { if (this.player) this.player.pause(); },

    startTimer() {
      clearInterval(this.timer);
      this.timer = setInterval(() => {
        if (document.visibilityState === 'visible') this.secs++;
        if (this.secs >= 30) this.flush();
      }, 1000);
    },
    flush() { if (this.secs > 0 && this.sid) { S.tick(this.sid, this.L.id, this.secs, this.stage === 'book' || this.stage === 'anime' || this.stage === 'slides' ? (this.stage === 'anime' ? 'demo' : 'explain') : 'quiz'); this.secs = 0; } },
    saveDraft() { S.saveDraft(this.L.id, { stage: this.stage, step: this.stage === 'book' ? this.chapter : this.stage === 'slides' ? this.slide : (this.player ? this.player.scene : 0), exercise_id: 0, code: '', chat: [] }); },

    async go(k) {
      if (this.player) { this.player.destroy(); this.player = null; }
      document.removeEventListener('keydown', this.onKey);
      this.stage = k;
      global.UI.$$('button', this.tabs).forEach((b) => b.classList.toggle('on', b.dataset.k === k));
      this.box.innerHTML = '';
      await this[k]();
      if (k !== 'audit') this.saveDraft();
    },

    // ================================================================ ① 單元簡報（講師配音）
    // assets/slides/<單元>/<頁>.webp＋assets/slides/<單元>.json（每頁講稿，七種語言）；
    // 配音 assets/voice/s/<語言>/<單元>-<頁>.mp3（tools/make_slides_voice.py 產生）
    async slides() {
      const u = this.u;
      if (this.u._slides === undefined) this.u._slides = await fetch('assets/slides/' + u.id + '.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
      const data = this.u._slides;
      if (!data || !data.pages || !data.pages.length) { this.box.append(h('p', {}, '這個單元的簡報還沒有準備好。')); return; }
      const pages = data.pages;
      const n = pages.length;
      const pp = (k) => String(k + 1).padStart(2, '0');
      let lang = global.localStorage.getItem('sc.slang') || 'zh';
      if (!SLIDE_LANGS.some(([k]) => k === lang)) lang = 'zh';
      let i = Math.max(0, Math.min(n - 1, this.slide || 0));
      let auto = false;
      const audio = new Audio();
      const img = h('img', { class: 'slide-img', alt: '' });
      const stage = h('div', { class: 'slide-stage', onclick: () => toggle() }, img);
      const sub = h('div', { class: 'slide-sub' });
      const no = h('span', { class: 'slide-no' });
      const btnPlay = h('button', { class: 'primary', onclick: () => toggle() }, '▶ 講師講解');
      const langSel = h('select', { title: '講師語音語言 / Narration language', onchange: () => { lang = langSel.value; global.localStorage.setItem('sc.slang', lang); show(i, auto); } },
        SLIDE_LANGS.map(([k, t]) => h('option', { value: k, selected: k === lang }, '🌐 ' + t)));
      const rate = h('select', { title: '語速', onchange: () => { audio.playbackRate = Number(rate.value); } },
        [['0.8', '0.8 倍'], ['1', '正常語速'], ['1.25', '1.25 倍'], ['1.5', '1.5 倍']].map(([v, t]) => h('option', { value: v, selected: v === '1' }, t)));
      const thumbs = h('div', { class: 'slide-thumbs' }, pages.map((p, k) => h('button', { 'data-i': k, title: '第 ' + (k + 1) + ' 頁', onclick: () => show(k, auto) },
        h('img', { src: 'assets/slides/' + u.id + '/' + pp(k) + '.webp', loading: 'lazy', alt: '' }), h('span', {}, k + 1))));
      const bar = h('div', { class: 'anime-bar' },
        h('button', { title: '上一頁', onclick: () => show(i - 1, auto) }, '◀ 上一頁'), btnPlay,
        h('button', { title: '下一頁', onclick: () => show(i + 1, auto) }, '下一頁 ▶'), no, langSel, rate,
        h('button', { title: '全螢幕', onclick: () => this.fullscreen(stage) }, '⛶ 全螢幕'),
        h('span', { class: 'grow' }),
        h('button', { onclick: () => this.go('book') }, '看完了，讀故事學習本 ▶'));
      this.box.append(h('div', { class: 'slide-wrap' }, stage, bar, sub, thumbs));
      const seen = new Set();
      const setBtn = () => { btnPlay.textContent = auto && !audio.paused ? '⏸ 暫停講解' : '▶ 講師講解'; };
      const show = (k, play) => {
        if (k < 0 || k >= n) return;
        i = k; this.slide = k;
        img.src = 'assets/slides/' + u.id + '/' + pp(k) + '.webp';
        no.textContent = '第 ' + (k + 1) + '／' + n + ' 頁';
        sub.textContent = pages[k][lang] || pages[k].zh || '';
        sub.lang = lang === 'zh' ? 'zh-Hant-TW' : lang;
        global.UI.$$('button', thumbs).forEach((b) => b.classList.toggle('on', Number(b.dataset.i) === k));
        const tb = thumbs.children[k]; if (tb) thumbs.scrollLeft = Math.max(0, tb.offsetLeft - thumbs.clientWidth / 2 + tb.clientWidth / 2);
        if (!seen.has(k)) { seen.add(k); S.event(this.sid, this.L.id, 'explain', '看簡報第 ' + (k + 1) + ' 頁'); }
        this.saveDraft();
        audio.pause();
        auto = !!play;
        if (auto) {
          // 手機 App 只內附台灣華語配音，其他語言從線上版串流
          const file = lang + '/' + u.id + '-' + pp(k) + '.mp3';
          const fail = () => { if (i === k) { auto = false; setBtn(); global.UI.toast('這一頁的配音還沒有產生（或沒有網路）', 'err'); } };
          audio.src = 'assets/voice/s/' + file;
          audio.playbackRate = Number(rate.value);
          audio.play().catch(() => {
            if (i !== k || !auto) return;
            audio.src = VOICE_REMOTE + file;
            audio.playbackRate = Number(rate.value);
            audio.play().catch(fail);
          });
        }
        setBtn();
      };
      const toggle = () => {
        if (auto && !audio.paused) { audio.pause(); return; }
        if (auto && audio.currentTime > 0 && !audio.ended) { audio.play().catch(() => 0); return; }
        show(i, true);
      };
      audio.addEventListener('play', setBtn);
      audio.addEventListener('pause', setBtn);
      audio.addEventListener('ended', () => {
        if (!auto) return;
        if (i < n - 1) setTimeout(() => { if (auto && this.stage === 'slides') show(i + 1, true); }, 700);
        else { auto = false; setBtn(); S.event(this.sid, this.L.id, 'explain', '聽完整份單元簡報'); global.UI.toast('簡報講解完了！接下來讀「② 故事學習本」', 'ok'); }
      });
      this.onKey = (e) => {
        if (e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
        if (e.key === 'ArrowRight' || e.key === 'PageDown') { show(i + 1, auto); e.preventDefault(); }
        else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { show(i - 1, auto); e.preventDefault(); }
        else if (e.key === ' ') { toggle(); e.preventDefault(); }
      };
      document.addEventListener('keydown', this.onKey);
      this.player = { get scene() { return i; }, pause() { audio.pause(); }, destroy() { auto = false; audio.pause(); audio.removeAttribute('src'); } };
      show(i, false);
    },

    // ================================================================ ② 故事學習本
    book() {
      const u = this.u;
      const n = u.book.length;
      const i = Math.max(0, Math.min(n - 1, this.chapter));
      this.chapter = i;
      const ch = u.book[i];
      const toc = h('div', { class: 'book-toc' }, h('b', {}, '📖 目錄'), u.book.map((c, k) => h('button', { class: k === i ? 'on' : '', onclick: () => { this.chapter = k; this.go('book'); } }, c.title)));
      const auditOf = (no) => (u.audit.find((a) => a.no === no) || {}).text || '';
      const pageEl = h('article', { class: 'book-page' },
        h('div', { class: 'book-no' }, '第 ' + (i + 1) + ' 章／共 ' + n + ' 章'),
        h('h2', {}, ch.title),
        ch.paras.map((p) => h('p', {}, p)),
        h('div', { class: 'book-key' }, h('b', {}, '📌 本章評審重點'), h('p', {}, ch.key),
          h('div', { class: 'item-chips' }, (ch.items || []).map((no) => h('span', { class: 'chip', title: auditOf(no) }, '題號 ' + no)))),
        h('details', { class: 'book-audit' }, h('summary', {}, '對照評審表原文（' + (ch.items || []).length + ' 項）'),
          h('ul', {}, (ch.items || []).map((no) => h('li', {}, h('b', {}, no + '　'), auditOf(no))))),
        h('div', { class: 'book-nav' },
          h('button', { disabled: i === 0, onclick: () => { this.chapter--; this.go('book'); } }, '◀ 上一章'),
          h('span', { class: 'grow' }),
          i < n - 1 ? h('button', { class: 'primary', onclick: () => { this.chapter++; this.go('book'); } }, '下一章 ▶')
            : h('button', { class: 'primary', onclick: () => this.go('anime') }, '讀完了，看故事影片 ▶')));
      this.box.append(h('div', { class: 'book' }, toc, pageEl));
      S.event(this.sid, this.L.id, 'explain', '讀故事：' + ch.title);
      pageEl.scrollIntoView({ block: 'nearest' });
    },

    // ================================================================ ③ 故事影片
    // AI 寫實故事影片（tools/ai_film.py 做的 assets/film/<單元>.mp4，旁邊的 .json 記每個分鏡的開始秒數）
    async filmInfo() {
      if (this.u._film === undefined) {
        const get = (base) => fetch(base + this.u.id + '.json', { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
        // 手機 App 沒有內附影片（太大），改從線上版串流
        let film = await get('assets/film/');
        if (film) film._base = 'assets/film/';
        else if ((film = await get(FILM_REMOTE))) film._base = FILM_REMOTE;
        this.u._film = film;
      }
      return this.u._film;
    },

    filmView(film) {
      const u = this.u;
      const stage = h('div', { class: 'anime-stage film' });
      const video = h('video', { class: 'anime-canvas', src: (film._base || 'assets/film/') + u.id + '.mp4', controls: true, playsinline: true, preload: 'auto' });
      stage.append(video);
      const starts = film.scenes || [];
      const list = h('div', { class: 'scene-list' }, h('b', {}, '🎬 分鏡（' + u.scenes.length + '）'),
        u.scenes.map((s, k) => h('button', { 'data-i': k, onclick: () => this.player.goScene(k, true) },
          h('span', { class: 'n' }, k + 1), h('span', {}, s.title))));
      const cap = h('div', { class: 'anime-cap muted small' }, '故事影片：AI 寫實畫面依人物設定照演出，重點動作有特寫與教學圖，配上真人語音。');
      const bar = h('div', { class: 'anime-bar' },
        h('button', { title: '全螢幕', onclick: () => this.fullscreen(stage) }, '⛶ 全螢幕'),
        h('span', { class: 'grow' }),
        h('button', { onclick: () => this.go('demo') }, '看完了，看實務示範 ▶'));
      this.box.append(h('div', { class: 'anime-wrap' }, h('div', { class: 'anime-main' }, stage, bar, cap), list));
      const seen = new Set();
      let cur = -1;
      const sceneAt = (t) => { let k = 0; starts.forEach((v, i) => { if (t >= v) k = i; }); return k; };
      video.addEventListener('timeupdate', () => {
        const k = sceneAt(video.currentTime);
        if (k === cur) return;
        cur = k;
        global.UI.$$('button', list).forEach((b) => b.classList.toggle('on', Number(b.dataset.i) === k));
        const s = u.scenes[k];
        if (s) cap.textContent = '分鏡 ' + (k + 1) + '：' + s.title + '　評審題號 ' + (s.items || []).join('、');
        if (!seen.has(k)) { seen.add(k); S.event(this.sid, this.L.id, 'demo', '看故事影片分鏡 ' + (k + 1) + '：' + (s ? s.title : '')); }
        this.saveDraft();
      });
      video.addEventListener('ended', () => { S.event(this.sid, this.L.id, 'demo', '看完整部故事影片'); global.UI.toast('影片看完了！接下來看「④ 實務示範」，再做「⑤ 測驗」', 'ok'); });
      this.player = {
        get scene() { return Math.max(0, cur); }, ready: Promise.resolve(),
        play() { video.play().catch(() => 0); }, pause() { video.pause(); }, toggle() { if (video.paused) video.play(); else video.pause(); },
        goScene(k, play) {
          if (starts[k] == null) return;
          const go = () => { video.currentTime = starts[k]; if (play) video.play().catch(() => 0); };
          if (video.readyState >= 1) go(); else video.addEventListener('loadedmetadata', go, { once: true });
        },
        destroy() { video.pause(); video.src = ''; },
        record() { throw new Error('故事影片本身就是影片，不用另外匯出'); }, cancelRecord() {},
      };
      const dr = this.open.draft;
      if (dr && dr.stage === 'anime' && dr.step) video.addEventListener('loadedmetadata', () => this.player.goScene(dr.step), { once: true });
    },

    async anime() {
      const u = this.u;
      const film = await this.filmInfo();
      if (film) {
        const mode = global.localStorage.getItem('sc.mode') || 'film';
        const pick = (m) => { global.localStorage.setItem('sc.mode', m); this.go('anime'); };
        this.box.append(h('div', { class: 'seg-switch' },
          h('button', { class: mode === 'film' ? 'on' : '', onclick: () => pick('film') }, '🎬 故事影片'),
          h('button', { class: mode !== 'film' ? 'on' : '', onclick: () => pick('canvas') }, '🎞️ 分鏡動畫')));
        if (mode === 'film') return this.filmView(film);
      }
      const stage = h('div', { class: 'anime-stage' });
      const list = h('div', { class: 'scene-list' }, h('b', {}, '🎬 分鏡（' + u.scenes.length + '）'),
        u.scenes.map((s, k) => h('button', { 'data-i': k, onclick: () => { this.player.goScene(k); this.player.play(); } },
          h('span', { class: 'n' }, k + 1), h('span', {}, s.title))));
      const style = 'real';   // 使用者要求：不要卡通動漫，一律寫實
      const btnPlay = h('button', { class: 'primary', onclick: () => this.player.toggle() }, '▶ 播放');
      const rate = h('select', { title: '播放速度', onchange: () => this.player.setRate(Number(rate.value)) },
        [['0.8', '0.8 倍'], ['1', '正常速度'], ['1.25', '1.25 倍'], ['1.5', '1.5 倍']].map(([v, t]) => h('option', { value: v, selected: v === '1' }, t)));
      const styleSel = h('select', { title: '畫風', onchange: async () => { global.localStorage.setItem('sc.style2', styleSel.value); await this.player.setStyle(styleSel.value); } },
        h('option', { value: 'real', selected: style === 'real' }, '📷 寫實風'));
      styleSel.style.display = 'none';
      const cap = h('div', { class: 'anime-cap muted small' }, '');
      const bar = h('div', { class: 'anime-bar' },
        h('button', { title: '上一個分鏡', onclick: () => this.player.prev() }, '⏮'), btnPlay,
        h('button', { title: '跳過這一句', onclick: () => this.player.skipLine() }, '⏭ 下一句'),
        h('button', { title: '下一個分鏡', onclick: () => this.player.next() }, '⏩ 下一個分鏡'),
        rate, styleSel,
        h('button', { title: '全螢幕', onclick: () => this.fullscreen(stage) }, '⛶ 全螢幕'),
        h('span', { class: 'grow' }),
        global.Platform.can('STUDIO', 1) ? h('button', { onclick: () => this.exportVideo() }, '🎞️ 匯出影片') : null,
        h('button', { onclick: () => this.go('demo') }, '看完了，看實務示範 ▶'));
      this.box.append(h('div', { class: 'anime-wrap' }, h('div', { class: 'anime-main' }, stage, bar, cap), list));
      const seen = new Set();
      this.player = global.Anime.create(stage, u, {
        style,
        sceneBg: global.Studio ? global.Studio.sceneBg : null,
        onState: (on) => { btnPlay.textContent = on ? '⏸ 暫停' : '▶ 播放'; },
        onScene: (k, s) => {
          global.UI.$$('button', list).forEach((b) => b.classList.toggle('on', Number(b.dataset.i) === k));
          cap.textContent = '分鏡 ' + (k + 1) + '：' + s.title + '　評審題號 ' + (s.items || []).join('、');
          if (!seen.has(k)) { seen.add(k); S.event(this.sid, this.L.id, 'demo', '看分鏡 ' + (k + 1) + '：' + s.title); }
          this.saveDraft();
        },
        onEnd: () => { S.event(this.sid, this.L.id, 'demo', '看完整部故事影片'); global.UI.toast('影片看完了！接下來看「④ 實務示範」，再做「⑤ 測驗」', 'ok'); },
      });
      this.onKey = (e) => {
        if (e.target.closest('input,select,textarea')) return;
        if (e.key === ' ') { e.preventDefault(); this.player.toggle(); }
        else if (e.key === 'ArrowRight') this.player.skipLine();
        else if (e.key === 'ArrowLeft') this.player.prev();
      };
      document.addEventListener('keydown', this.onKey);
      const dr = this.open.draft;
      if (dr && dr.stage === 'anime' && dr.step) this.player.goScene(dr.step);
      await this.player.ready;
      stage.addEventListener('click', () => this.player.toggle());
    },

    fullscreen(el) {
      if (document.fullscreenElement) document.exitFullscreen();
      else if (el.requestFullscreen) el.requestFullscreen().catch(() => global.Platform.desktop && global.Platform.api('native', { what: 'fullscreen', on: true }));
    },

    async exportVideo() {
      const u = this.u;
      if (!(await global.UI.confirm('把「' + u.story_title + '」整部故事錄成影片（含真人配音）。錄影要照實際長度播一次，大約 ' + Math.round(u.scenes.reduce((n, s) => n + s.lines.length, 0) * 4.5 / 60 + 1) + ' 分鐘，期間請不要切換畫面。要開始嗎？', '開始錄影'))) return;
      const msg = h('p', {}, '錄影中… 分鏡 1／' + u.scenes.length);
      const close = global.UI.dialog({ title: '🎞️ 匯出影片', body: h('div', {}, msg, h('p', { class: 'hint' }, '錄好會自動存檔。')), modal: true, buttons: [{ text: '取消錄影', onclick: () => { this.player.cancelRecord(); } }] });
      try {
        const blob = await this.player.record((i, n) => { msg.textContent = '錄影中… 分鏡 ' + (i + 1) + '／' + n; });
        close();
        if (!blob.size) return;
        const ext = blob.type.includes('mp4') ? 'mp4' : 'webm';
        const path = await global.Platform.saveBlob(blob, '術科故事-' + u.id + '-' + u.story_title + '.' + ext);
        global.UI.toast('影片已存好：' + path, 'ok');
      } catch (e) { close(); global.UI.toast(e.message, 'err'); }
    },

    // ================================================================ ④ 測驗
    quiz() {
      const u = this.u;
      const qs = C.makeQuiz(u);
      const need = Math.ceil(qs.length * C.passRate);
      S.event(this.sid, this.L.id, 'quiz', '開始測驗（' + qs.length + ' 題）');
      const cards = qs.map((q, k) => {
        const name = 'q' + k;
        return h('div', { class: 'qcard', 'data-k': k },
          h('div', { class: 'qhead' }, h('span', { class: 'qn' }, k + 1), h('span', { class: 'qt ' + q.type }, q.type === 'multi' ? '複選' : '單選'), h('b', {}, q.q)),
          h('div', { class: 'opts' }, q.options.map((o, i) => h('label', { class: 'opt' },
            h('input', { type: q.type === 'multi' ? 'checkbox' : 'radio', name, value: i }), h('span', { class: 'ol' }, 'ABCD'[i]), h('span', {}, o)))),
          h('div', { class: 'qres' }));
      });
      const result = h('div', { class: 'quiz-result' });
      const submit = h('button', { class: 'primary big', onclick: () => grade() }, '交卷');
      this.box.append(h('section', { class: 'card' },
        h('h2', {}, '④ 測驗：' + u.title),
        h('p', { class: 'hint' }, '共 ' + qs.length + ' 題（單選、複選都有，複選要全部選對才算對），答對 ' + need + ' 題以上（' + Math.round(C.passRate * 100) + ' 分）就通過。題目和選項每次順序都不一樣。'),
        cards, h('div', { class: 'acts' }, submit), result));
      const grade = async () => {
        let ok = 0;
        const detail = [];
        const blank = [];
        qs.forEach((q, k) => {
          const picked = global.UI.$$('input:checked', cards[k]).map((x) => Number(x.value)).sort();
          if (!picked.length) blank.push(k + 1);
          detail.push({ q: q.i, picked });
        });
        if (blank.length && !(await global.UI.confirm('第 ' + blank.join('、') + ' 題還沒作答，確定要交卷嗎？', '交卷'))) return;
        qs.forEach((q, k) => {
          const picked = detail[k].picked;
          const right = picked.length === q.answer.length && picked.every((x, i) => x === q.answer[i]);
          if (right) ok++;
          detail[k].ok = right;
          const card = cards[k];
          card.classList.add(right ? 'right' : 'wrong');
          global.UI.$$('label.opt', card).forEach((lb, i) => { lb.classList.toggle('ans', q.answer.includes(i)); lb.querySelector('input').disabled = true; });
          const res = global.UI.$('.qres', card);
          res.append(h('p', {}, h('b', {}, right ? '✅ 答對了' : '❌ 正確答案：' + q.answer.map((i) => 'ABCD'[i]).join('、')), '　', q.explain),
            q.items.length ? h('p', { class: 'muted small' }, '評審題號 ' + q.items.join('、') + '：' + q.items.map((no) => (u.audit.find((a) => a.no === no) || {}).text || '').join('／')) : null);
        });
        submit.disabled = true;
        const passed = ok >= need;
        const r = await S.finishQuiz(this.sid, this.L.id, { ok, total: qs.length, passed, detail });
        result.append(h('div', { class: 'card ' + (passed ? 'pass' : 'fail') },
          h('h2', {}, passed ? '🎉 通過！答對 ' + ok + '／' + qs.length + ' 題' : '再加油！答對 ' + ok + '／' + qs.length + ' 題（要 ' + need + ' 題）'),
          h('p', {}, passed ? '這個單元的評審重點您都掌握了。' : '看看上面錯的題目和解說，回去讀故事或看故事影片，再考一次。'),
          h('div', { class: 'acts' },
            h('button', { onclick: () => this.go('quiz') }, '🔁 再考一次（題目重新排序）'),
            !passed ? h('button', { onclick: () => this.go('anime') }, '🎬 再看一次故事影片') : null,
            passed && r.next ? h('button', { class: 'primary', onclick: () => global.App.go('classroom', r.next) }, '下一單元 ▶') : null)));
        if (passed) this.sid = 0;          // 通過時程式核心已結束這次上課
        result.scrollIntoView({ behavior: 'smooth', block: 'center' });
      };
    },

    // ================================================================ 實務示範（官方術科示範影片，去除片頭）
    // 影片不在程式裡：電腦版優先從使用者自己的資料夾播放（pc/server.py ref_folders），
    // 其他情況用 Google 雲端硬碟的播放器（雲端共用設為「限制」，只有授權帳號看得到）。
    // 影片清單 assets/officialdemo.enc.json 用密碼加密（tools/make_official_demo.py），輸入密碼才解得開。
    async demoList() {
      const saved = global.sessionStorage.getItem('sc.demo');
      if (saved) { try { return JSON.parse(saved); } catch (e) { /* 重新輸入 */ } }
      return null;
    },

    async demoUnlock(pw) {
      const enc = await fetch('assets/officialdemo.enc.json', { cache: 'no-cache' }).then((r) => r.json());
      const b = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
      const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(pw), 'PBKDF2', false, ['deriveKey']);
      const key = await crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: b(enc.salt), iterations: enc.iter },
        base, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
      const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b(enc.iv) }, key, b(enc.data));   // 密碼錯會丟出例外
      const list = JSON.parse(new TextDecoder().decode(plain));
      global.sessionStorage.setItem('sc.demo', JSON.stringify(list));     // 關掉瀏覽器／程式就要重新輸入
      return list;
    },

    async demo() {
      const u = this.u, P = global.Platform;
      const box = h('section', { class: 'card' });
      this.box.append(box);
      box.append(h('h2', {}, '🎥 實務示範　' + u.title),
        h('p', { class: 'hint' }, '官方術科示範影片剪輯版，已去除片頭，直接從應檢人進場開始。影片有著作權，只供經 Google 授權的學員觀看，請勿下載或轉傳。',
          h('b', {}, '考試以評審表為準。')));
      let list = await this.demoList();
      if (!list) {
        const inp = h('input', { type: 'password', placeholder: '請輸入官方示範影片密碼', autocomplete: 'off' });
        const go = async () => {
          try { await this.demoUnlock(inp.value); global.UI.toast('已解鎖官方示範影片', 'ok'); this.go('demo'); }
          catch (e) { global.UI.toast('密碼不正確', 'err'); inp.select(); }
        };
        inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
        box.append(h('div', { class: 'form row-flex' }, '🔒 ', inp, h('button', { class: 'primary', onclick: go }, '解鎖')),
          h('p', { class: 'muted small' }, '沒有密碼可以先看故事影片和評審表對照，再做測驗。'),
          h('button', { onclick: () => this.go('quiz') }, '直接做測驗 ▶'));
        return;
      }
      const vids = (list.units || {})[u.id] || [];
      if (!vids.length) {
        box.append(h('p', {}, '這個單元沒有官方示範影片（共通技術「洗手」在每個術科影片的準備工作裡都有示範）。'),
          h('button', { class: 'primary', onclick: () => this.go('quiz') }, '直接做測驗 ▶'));
        return;
      }
      let local = null;                          // 電腦版：本機資料夾有這支影片就直接播（可以精準跳過片頭）
      if (P.desktop) { try { local = await P.get('refinfo'); } catch (e) { local = null; } }
      const pick = h('div', { class: 'row-flex' });
      const stage = h('div', { class: 'demo-stage' });
      const note = h('p', { class: 'muted small' });
      const show = (v) => {
        global.UI.$$('button', pick).forEach((b) => b.classList.toggle('on', b.dataset.k === v.key));
        stage.innerHTML = '';
        const files = local && local.units && local.units[u.id] ? local.units[u.id].files : [];
        if (files.includes(v.file)) {
          const video = h('video', { controls: true, playsinline: true, preload: 'metadata', class: 'ref-video', controlsList: 'nodownload',
            oncontextmenu: (e) => e.preventDefault(),
            src: 'refvideo/' + u.id + '/' + encodeURIComponent(v.file) + '?k=' + encodeURIComponent(P.key) });
          video.addEventListener('loadedmetadata', () => { video.currentTime = v.start || 0; }, { once: true });
          stage.append(video);
          note.textContent = '從這台電腦的影片資料夾播放，已自動跳過前 ' + Math.floor(v.start || 0) + ' 秒片頭。';
          this.player = { destroy() { video.pause(); video.src = ''; }, pause() { video.pause(); }, play() { video.play(); } };
        } else {
          // 雲端硬碟上的剪輯版設為「限制」：只有老師在 Google 雲端硬碟授權過的 Google 帳號能播放（Google 線上授權）
          const view = 'https://drive.google.com/file/d/' + v.drive + '/view';
          const frame = () => {
            stage.innerHTML = '';
            stage.append(h('iframe', { class: 'drive-frame', allow: 'autoplay; fullscreen', allowfullscreen: true,
              src: 'https://drive.google.com/file/d/' + v.drive + '/preview' }));
          };
          const authed = global.localStorage.getItem('sc.gauth') === '1';
          const steps = h('div', { class: 'gauth' },
            h('h3', {}, '🔐 Google 線上授權'),
            h('p', {}, '官方示範影片放在 Google 雲端硬碟，只有老師授權過的 Google 帳號才能播放。第一次觀看請照下面步驟：'),
            h('ol', {},
              h('li', {}, '按「① 用 Google 帳號開啟」，在瀏覽器登入你的 Google 帳號。'),
              h('li', {}, '如果畫面出現「需要存取權」，按「要求存取權」，Google 會通知老師。'),
              h('li', {}, '老師核准後，你會收到 Google 的通知信；重新整理就能播放。'),
              h('li', {}, '回到這裡按「② 我已取得授權，在這裡播放」。之後就不用再做一次。')),
            h('div', { class: 'row-flex' },
              h('button', { class: 'primary', onclick: () => P.openUrl(view) }, '① 用 Google 帳號開啟'),
              h('button', { onclick: () => { global.localStorage.setItem('sc.gauth', '1'); show(v); } }, '② 我已取得授權，在這裡播放')),
            h('details', {}, h('summary', {}, '老師怎麼授權學員？'),
              h('p', { class: 'small' }, '在 Google 雲端硬碟打開「實務示範剪輯版」資料夾 → 共用 → 輸入學員的 Gmail、權限選「檢視者」→ 傳送；或在 Google 寄來的「要求存取權」通知信按「共用」。一般存取權要保持「限制」，不要改成「知道連結的任何人」。')));
          if (authed) {
            frame();
            stage.append(h('div', { class: 'row-flex small', style: 'margin-top:8px' },
              h('span', { class: 'muted' }, '畫面顯示「需要存取權」或要登入？'),
              h('button', { class: 'small', onclick: () => P.openUrl(view) }, '用 Google 帳號在瀏覽器開啟'),
              h('button', { class: 'small', onclick: () => { global.localStorage.removeItem('sc.gauth'); show(v); } }, '看授權步驟')));
          } else stage.append(steps);
          note.textContent = (v.trimmed ? '剪輯版，已去除片頭。' : '前 ' + Math.floor(v.start || 0) + ' 秒是片頭，可以直接拖過去。')
            + '影片由 Google 雲端硬碟播放，需要授權的 Google 帳號。';
          this.player = { destroy() { stage.innerHTML = ''; }, pause() {}, play() {} };
        }
      };
      if (vids.length > 1) vids.forEach((v) => pick.append(h('button', { 'data-k': v.key, onclick: () => show(v) }, v.label)));
      box.append(pick, stage, note,
        h('p', {}, h('button', { class: 'primary', onclick: () => this.go('quiz') }, '看完了，做測驗 ▶'),
          ' ', h('button', { class: 'small', onclick: () => { global.sessionStorage.removeItem('sc.demo'); this.go('demo'); } }, '🔒 重新上鎖')));
      show(vids[0]);
    },

    // ================================================================ 評審表對照
    async audit() {
      const u = this.u;

      const where = (no) => {
        const ch = u.book.findIndex((c) => (c.items || []).includes(no));
        const sc = u.scenes.findIndex((s) => (s.items || []).includes(no));
        return h('div', { class: 'row-flex' },
          ch >= 0 ? h('button', { class: 'small', onclick: () => { this.chapter = ch; this.go('book'); } }, '📖 第 ' + (ch + 1) + ' 章') : null,
          sc >= 0 ? h('button', { class: 'small', onclick: async () => { await this.go('anime'); this.player.goScene(sc); this.player.play(); } }, '🎬 分鏡 ' + (sc + 1)) : null,
          null);
      };
      this.box.append(h('section', { class: 'card' },
        h('h2', {}, '📋 ' + u.title + '　評審表（' + u.audit.length + ' 項）'),
        h('p', { class: 'hint' }, '依照顧服務員單一級技術士技能檢定術科評審表整理（用自己的話改寫）。每一項都可以跳到故事章節或故事影片。'),
        h('div', { class: 'table-wrap' }, h('table', { class: 'audit-table' },
          h('tr', {}, h('th', {}, '題號'), h('th', {}, '評審項目'), h('th', {}, '在哪裡學')),
          u.audit.map((a) => h('tr', {}, h('td', {}, a.no), h('td', {}, a.text, a.sub ? h('ul', {}, a.sub.map((s) => h('li', {}, s))) : null), h('td', {}, where(a.no))))))));
    },
  };
  global.App.register('classroom', page);
})(window);
