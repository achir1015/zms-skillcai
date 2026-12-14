/* 人物與分鏡（製作工作室）：每個單元的完整分鏡腳本（可當角色扮演劇本、教案匯出）、
 * 電腦版可以用 ComfyUI（自己電腦或區網的 AI 繪圖引擎）或 AI Horde（免費雲端）重畫分鏡背景。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const C = global.Course;

  /** 動漫播放器用：這個分鏡有沒有重畫過的背景 */
  global.Studio = {
    sceneBg(uid, sid) { const m = (P.state && P.state.scene_images) || {}; return m[uid + '/' + sid] || ''; },
  };

  global.App.register('studio', {
    async render(main, arg) {
      this.uid = (arg && C.lesson(arg)) ? arg : (this.uid || C.lessons[0].id);
      const sel = h('select', { onchange: () => global.App.go('studio', sel.value) },
        C.lessons.map((L) => h('option', { value: L.id, selected: L.id === this.uid }, L.id + ' ' + L.title + '｜' + L.story_title)));
      const u = await C.unit(this.uid);
      this.u = u;
      const canDraw = P.desktop && P.can('STUDIO', 2);
      main.append(h('section', { class: 'card' },
        h('div', { class: 'row-flex' }, h('h2', { class: 'grow' }, '🎭 人物與分鏡'), sel),
        h('p', { class: 'hint' }, '「故事學習本 → 分鏡 → 故事影片」的分鏡腳本都在這裡。可以印出來當角色扮演劇本（每個人照自己的台詞演出稽核步驟），也可以匯出成 CSV 編修。' +
          (canDraw ? '每個分鏡的背景可以用 ComfyUI 或免費雲端 AI 重畫（人物、病床、道具、字幕會照樣疊上去）。' : '')),
        h('div', { class: 'acts' },
          h('button', { onclick: () => this.exportScript() }, '📄 匯出角色扮演劇本'),
          h('button', { onclick: () => this.exportCsv() }, '⬇ 匯出分鏡腳本 CSV'),
          h('button', { onclick: () => global.App.go('classroom', u.id + '/anime') }, '🎬 播放這個單元的動漫'),
          canDraw ? h('button', { onclick: () => this.settings() }, '⚙ 畫圖引擎設定（ComfyUI／AI Horde）') : null)));
      main.append(h('section', { class: 'card' }, h('h2', {}, '出場人物'),
        h('div', { class: 'cast-grid' }, u.cast.map((k) => h('div', { class: 'cast-card big' },
          h('img', { src: 'assets/cast/' + k + '_front.png', alt: '', class: 'full' }),
          h('img', { src: 'assets/cast/' + k + '_face.png', alt: '' }), h('b', {}, C.who(k).name), h('small', {}, C.who(k).role),
          h('small', { class: 'muted' }, '台詞 ' + u.scenes.reduce((n, s) => n + s.lines.filter((l) => l.who === k).length, 0) + ' 句'))))));
      u.scenes.forEach((sc, i) => main.append(this.sceneCard(sc, i, canDraw)));
    },

    sceneCard(sc, i, canDraw) {
      const u = this.u;
      const custom = global.Studio.sceneBg(u.id, sc.id);
      const thumb = h('img', { class: 'sc-thumb', src: custom || 'assets/bg/' + sc.bg + '.webp', alt: '', onerror: (e) => { e.target.style.visibility = 'hidden'; } });
      const status = h('div', { class: 'muted small' });
      return h('section', { class: 'card scene-card' },
        h('div', { class: 'sc-left' }, thumb,
          h('small', { class: 'muted' }, (C.BG[sc.bg] || sc.bg) + (custom ? '（已重畫）' : '')),
          canDraw ? h('div', { class: 'acts' }, h('button', { class: 'small', onclick: () => this.redraw(sc, thumb, status) }, '🎨 重畫背景'),
            custom ? h('button', { class: 'small', onclick: () => this.reset(sc) }, '↩ 還原') : null) : null, status),
        h('div', { class: 'sc-body' },
          h('h3', {}, '分鏡 ' + (i + 1) + '：' + sc.title),
          h('p', { class: 'small' }, h('b', {}, '📌 評審重點：'), sc.point, '　', h('span', { class: 'muted' }, '題號 ' + (sc.items || []).join('、'))),
          h('p', { class: 'small muted' }, '人物：' + sc.cast.map((c) => C.who(c.who).name + ({ L: '（左）', C: '（中）', R: '（右）', bed: '（病床）' }[c.at] || '')).join('、') +
            (sc.props && sc.props.length ? '　道具：' + sc.props.map((p) => (C.PROPS[p] || [p, p]).join('')).join('、') : '')),
          h('table', { class: 'script' }, sc.lines.map((l) => h('tr', {},
            h('td', { class: 'who', style: { color: C.who(l.who).color } }, C.who(l.who).name),
            h('td', {}, l.text, l.act && l.act !== 'talk' ? h('span', { class: 'act' }, { point: '指著', nod: '點頭', walk: '走進來', wrong: '做錯了', ok: '做對了' }[l.act] || '') : null),
            h('td', {}, h('button', { class: 'small', title: '聽這句真人配音', onclick: () => { const a = new Audio('assets/voice/u/' + l.v + '.mp3'); a.play().catch(() => global.UI.toast('這句的配音還沒有產生', 'err')); } }, '🔊')))))));
    },

    async settings() {
      const s = await P.get('studio_settings');
      const url = h('input', { value: s.comfy_url, placeholder: 'http://127.0.0.1:8188' });
      const ckpt = h('select', {}, h('option', { value: '' }, '（自動挑第一個模型）'));
      const key = h('input', { type: 'password', placeholder: s.horde_key ? '已設定（要更換請輸入新金鑰）' : '選填：AI Horde 免費帳號的金鑰（排隊比較快）' });
      const info = h('p', { class: 'hint' }, '檢查中…');
      const check = async () => {
        info.textContent = '檢查中…';
        try {
          await P.api('studio_settings', { comfy_url: url.value, comfy_ckpt: s.comfy_ckpt });
          const st = await P.get('studio_status');
          ckpt.innerHTML = '';
          ckpt.append(h('option', { value: '' }, '（自動挑第一個模型）'), (st.comfy.ckpts || []).map((c) => h('option', { value: c, selected: c === s.comfy_ckpt }, c)));
          info.textContent = st.comfy.ok ? '✅ ComfyUI 已連線' + (st.comfy.device ? '（' + st.comfy.device + '，顯示記憶體 ' + st.comfy.vram + ' GB）' : '') + '，模型 ' + st.comfy.ckpts.length + ' 個。'
            : '⚠ 連不到 ComfyUI：' + (st.comfy.error || '') + '。沒有 ComfyUI 也沒關係，可以用免費雲端 AI Horde。';
        } catch (e) { info.textContent = e.message; }
      };
      global.UI.dialog({ title: '⚙ 畫圖引擎設定', width: '620px', body: h('div', { class: 'form' },
        h('p', {}, h('b', {}, 'ComfyUI'), '：官方開源節點式 AI 生成引擎（可在 Windows、macOS、Linux 本機執行）。建議裝在有 NVIDIA 顯示卡的電腦；這台沒有獨立顯示卡也可以填區網另一台電腦的位址（例如 http://192.168.1.20:8188，ComfyUI 啟動時要加 --listen）。'),
        h('label', {}, 'ComfyUI 位址 ', url), h('label', {}, '模型 ', ckpt), info,
        h('p', {}, h('b', {}, 'AI Horde'), '：全球志工電腦的免費雲端繪圖，不需要顯示卡，匿名就能用，但要排隊（幾分鐘到十幾分鐘）。'),
        h('label', {}, 'AI Horde 金鑰 ', key)),
        buttons: [{ text: '重新檢查', onclick: () => { check(); return false; } }, { text: '關閉' },
          { text: '儲存', cls: 'primary', onclick: async () => { await P.api('studio_settings', { comfy_url: url.value, comfy_ckpt: ckpt.value, horde_key: key.value || undefined }); global.UI.toast('已儲存', 'ok'); } }] });
      check();
    },

    async redraw(sc, thumb, status) {
      let st = null;
      try { st = await P.get('studio_status'); } catch (e) { return global.UI.toast(e.message, 'err'); }
      const eng = h('select', {}, h('option', { value: 'comfyui', selected: st.comfy.ok }, 'ComfyUI（' + (st.comfy.ok ? '已連線' : '未連線') + '）'), h('option', { value: 'horde', selected: !st.comfy.ok }, 'AI Horde 免費雲端'));
      const prompt = h('textarea', { rows: 4, placeholder: '留白＝依場景與道具自動產生英文提示詞（例如 hospital patient room with … no people）' });
      global.UI.dialog({ title: '🎨 重畫背景：' + sc.title, width: '600px', body: h('div', { class: 'form' },
        h('p', { class: 'hint' }, '只畫「沒有人的場景」，人物、病床、道具、字幕會照樣疊上去。'), h('label', {}, '畫圖引擎 ', eng), h('label', {}, '提示詞（英文較準） ', prompt)),
        buttons: [{ text: '取消' }, { text: '開始畫', cls: 'primary', onclick: async () => {
          try {
            const r = await P.api('studio_generate', { lesson: this.u.id, scene: sc.id, engine: eng.value, prompt: prompt.value });
            status.textContent = '已送出…';
            const poll = async () => {
              const j = await P.get('studio_job', { id: r.id }).catch((e) => ({ state: 'error', msg: e.message }));
              status.textContent = j.msg;
              if (j.state === 'run') return setTimeout(poll, 3000);
              if (j.state === 'done') {
                P.state = await P.get('state');
                thumb.src = j.url; thumb.style.visibility = '';
                global.UI.toast('分鏡背景重畫好了', 'ok');
              } else global.UI.toast(j.msg, 'err');
            };
            poll();
          } catch (e) { global.UI.toast(e.message, 'err'); return false; }
        } }] });
    },

    async reset(sc) {
      if (!(await global.UI.confirm('把這個分鏡還原成內建背景？', '還原'))) return;
      await P.api('studio_reset', { lesson: this.u.id, scene: sc.id });
      P.state = await P.get('state');
      global.App.go('studio', this.u.id);
    },

    exportScript() {
      const u = this.u;
      const lines = ['資料助秘長期照顧服務員技術士考試動漫CAI　角色扮演劇本', '單元 ' + u.id + '　' + u.title, '故事：' + u.story_title, '', u.summary, '',
        '【出場人物】', ...u.cast.map((k) => '・' + C.who(k).name + '　' + C.who(k).role), '・旁白', ''];
      u.scenes.forEach((sc, i) => {
        lines.push('══ 分鏡 ' + (i + 1) + '：' + sc.title + '（' + (C.BG[sc.bg] || sc.bg) + '）', '評審重點：' + sc.point + '（題號 ' + (sc.items || []).join('、') + '）');
        if (sc.props && sc.props.length) lines.push('道具：' + sc.props.map((p) => (C.PROPS[p] || ['', p])[1]).join('、'));
        sc.lines.forEach((l) => lines.push('　' + C.who(l.who).name + '：' + l.text));
        lines.push('');
      });
      lines.push('【評審表】', ...u.audit.map((a) => a.no + '　' + a.text + (a.sub ? '\n　　' + a.sub.join('\n　　') : '')));
      P.saveText(lines.join('\r\n'), '角色扮演劇本-' + u.id + '-' + u.story_title + '.txt', 'text/plain');
    },

    exportCsv() {
      const u = this.u;
      const rows = [['分鏡', '標題', '場景', '評審題號', '評審重點', '說話者', '台詞', '動作', '語音檔']];
      u.scenes.forEach((sc, i) => sc.lines.forEach((l) => rows.push([i + 1, sc.title, C.BG[sc.bg] || sc.bg, (sc.items || []).join('、'), sc.point, C.who(l.who).name, l.text, l.act || '', l.v + '.mp3'])));
      P.saveText(rows.map((r) => r.map((x) => '"' + String(x ?? '').replace(/"/g, '""') + '"').join(',')).join('\r\n'), '分鏡腳本-' + u.id + '.csv');
    },
  });
})(window);
