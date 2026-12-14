/* 單元目錄：8 個術科單元（故事名稱、評審題號數、分鏡數、通過狀態）。單元之間彼此獨立，可以照需要挑著學。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const C = global.Course;

  global.App.register('catalog', {
    async render(main) {
      const pr = await global.Store.progress();
      const prog = pr.progress || {};
      const pc = global.App.percent(prog);
      const q = h('input', { type: 'search', placeholder: '🔍 搜尋單元、故事或關鍵字（例如：血壓、心肺復甦、鼻胃管）', class: 'wide' });
      const grid = h('div', { class: 'ugrid' });
      main.append(h('section', { class: 'card' },
        h('h2', {}, '單元目錄（共 ' + pc.total + ' 個術科單元）'),
        h('div', { class: 'prog-bar' }, h('i', { style: { width: pc.pct + '%' } })),
        h('p', {}, '已通過 ' + pc.passed + ' 個，進度 ' + pc.pct + '%。單元彼此獨立，可以挑最不熟的先練。'), q), grid);
      const draw = () => {
        const kw = q.value.trim();
        grid.innerHTML = '';
        for (const L of C.lessons) {
          if (kw && !(L.title + L.story_title + L.summary).includes(kw)) continue;
          const p = prog[L.id] || {};
          const label = p.status === 'passed' ? '✅ 已通過' : p.status === 'learning' ? '📖 學習中' : '▶ 開始學習';
          grid.append(h('button', { class: 'ucard ' + (p.status || ''), onclick: () => global.App.go('classroom', L.id) },
            h('div', { class: 'ucover' }, h('img', { src: L.cover || 'assets/bg/' + 'ward_toon.webp', alt: '', onerror: (e) => { e.target.style.visibility = 'hidden'; } }),
              h('div', { class: 'ufaces' }, (L.cast || []).slice(0, 4).map((k) => h('img', { src: 'assets/cast/' + k + '_face.png', alt: '' }))),
              h('span', { class: 'uno' }, L.id)),
            h('div', { class: 'ubody' }, h('small', {}, L.title), h('b', {}, L.story_title), h('p', {}, L.summary),
              h('span', { class: 'meta' }, (L.exam && L.exam.code ? L.exam.code + '・' : '') + '評審 ' + L.items + ' 項・' + L.chapters + ' 章・' + L.scenes + ' 個分鏡・' + L.quiz + ' 題'),
              h('span', { class: 'st' }, label + (p.attempts ? '・測驗 ' + p.attempts + ' 次' : '')))));
        }
        if (!grid.childNodes.length) grid.append(h('p', { class: 'muted' }, '找不到符合的單元。'));
      };
      q.addEventListener('input', draw);
      draw();
      main.append(h('p', { class: 'muted small' }, '評審項目依照顧服務員單一級技術士技能檢定術科測試內容整理，撰稿參考坊間應考書，全部以本系統自己的話改寫，不含原書文字；官方示範影片不打包在程式裡，須密碼與授權帳號才能觀看。人物為 AI 製作的虛構角色，非真實人物。本系統為教學用途，不以商業營利為主。'));
    },
  });
})(window);
