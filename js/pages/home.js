/* 首頁：歡迎、整體進度、繼續上課、學習方式說明、出場人物。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const C = global.Course;

  const HOW = [
    ['1', '單元簡報', '每單元一份重點簡報，講師真人配音說明課程重點與學習方向；可切換台灣華語、美語、印尼語、越南語、泰語、日語、韓語'],
    ['2', '故事學習本', '術科評審項目改寫成醫院裡的小故事，一章一章讀，每章附評審重點'],
    ['3', '故事影片', '寫實故事影片：護理師、照服員、病人、家屬用真人語音演出每個評審步驟'],
    ['4', '實務示範', '官方術科示範影片（剪輯版，已去除片頭）；影片有著作權，輸入密碼並經 Google 線上授權才能觀看'],
    ['5', '測驗', '單選＋複選，題目與選項每次換順序；答對 80% 通過，附解說與評審題號'],
    ['📝', '學科測驗', '八百多題學科題庫：模擬考 80 題限時 100 分鐘、單元練習即時解說'],
  ];

  global.App.register('home', {
    async render(main) {
      const name = P.user ? P.user.name : '';
      const resumeBox = h('div', { class: 'acts' }, h('span', { class: 'muted' }, '讀取進度中…'));
      main.append(h('section', { class: 'hero' },
        h('div', {}, h('h1', {}, (name ? name + '，' : '') + '歡迎來到照顧服務員技術士動漫 CAI！'),
          h('p', {}, '術科評審表一條一條背很枯燥？這裡把技術士術科的 ' + C.lessons.length + ' 個單元（七項技術＋共通洗手），改寫成發生在醫院病房裡的故事：新手照服員王建民、資深照服員黃美玲、護理師林曉晴與陳宇翔，陪著張阿嬤、李阿公和家屬，把每個評審步驟「演」給您看。先讀故事、看影片和實務示範，再做測驗；學科也有整套題庫可以練，術科、學科一起準備。'),
          resumeBox)),
        h('section', { class: 'card' }, h('h2', {}, '每個單元怎麼學'),
          h('div', { class: 'path' }, HOW.map(([n, t, d]) => h('div', { class: 'step' }, h('span', { class: 'n' }, n), h('b', {}, t), h('small', {}, d))))),
        h('section', { class: 'card' }, h('h2', {}, '出場人物'),
          h('div', { class: 'cast-grid' }, Object.keys(C.CAST).filter((k) => k !== 'narrator').map((k) =>
            h('div', { class: 'cast-card' }, h('img', { src: 'assets/cast/' + k + '_face.png', alt: C.who(k).name }), h('b', {}, C.who(k).name), h('small', {}, C.who(k).role))))));
      const stats = h('section', { class: 'card' }, h('h2', {}, '我的進度'), h('div', { class: 'muted' }, '讀取中…'));
      main.append(stats);
      try {
        const [pr, s] = await Promise.all([global.Store.progress(), global.Store.summary()]);
        const prog = pr.progress || {};
        const pc = global.App.percent(prog);
        let target = pr.resume ? C.lesson(pr.resume.lesson) : null;
        if (!target) target = C.lessons.find((L) => (prog[L.id] || {}).status !== 'passed') || null;
        resumeBox.innerHTML = '';
        if (target) {
          resumeBox.append(
            h('button', { class: 'primary big', onclick: () => global.App.go('classroom', target.id) }, (prog[target.id] ? '▶ 繼續：' : '▶ 開始：') + target.id + ' ' + target.story_title),
            h('button', { class: 'big', onclick: () => global.App.go('catalog') }, '📚 單元目錄'),
            h('button', { class: 'big', onclick: () => global.Guide && global.Guide.menu() }, '🔊 聽語音教學'));
        } else {
          resumeBox.append(h('b', {}, '🎓 恭喜！' + C.lessons.length + ' 個術科單元全部通過，記得再到「學科測驗」做模擬考。'), h('button', { class: 'big', onclick: () => global.App.go('catalog') }, '📚 回單元目錄複習'));
        }
        const c = s.counts || {};
        stats.innerHTML = '';
        stats.append(h('h2', {}, '我的進度'),
          h('div', { class: 'prog-bar' }, h('i', { style: { width: pc.pct + '%' } })),
          h('p', {}, '已通過 ', h('b', {}, pc.passed), ' ／ ' + pc.total + ' 個單元，進度 ', h('b', {}, pc.pct + '%')),
          h('div', { class: 'kpis' }, kpi(s.sessions || 0, '學習次數'), kpi(global.fmtDur(s.seconds), '學習時間'),
            kpi(c.explain || 0, '讀故事章節'), kpi(c.demo || 0, '看動漫分鏡'), kpi(c.submit || 0, '測驗次數'), kpi(c.pass || 0, '通過次數')),
          h('p', { class: 'muted small' }, s.last ? '最近一次學習：' + s.last : '還沒有學習紀錄。'),
          !P.desktop ? h('p', { class: 'hint small' }, '線上版的進度存在這台裝置的瀏覽器裡；想先看看紀錄長什麼樣子，可以到「系統 → 虛擬範例」載入範例。') : null);
      } catch (e) { stats.append(h('p', { class: 'muted' }, e.message)); }
    },
  });
  function kpi(v, t) { return h('div', { class: 'kpi' }, h('b', {}, v), h('small', {}, t)); }
})(window);
