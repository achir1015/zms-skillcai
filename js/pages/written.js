/* 學科線上測驗：題庫與「資料助秘照顧服務員學科測驗」共用（勞動部公告學科題庫＋AI 解說）。
 * 兩種方式：模擬考（依各單元比例抽 80 題、限時 100 分鐘、60 分及格）、單元練習（選單元與題數，每題答完立刻看解說）。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const S = global.Store;
  let BANK = null;

  async function bank() {
    if (!BANK) BANK = await fetch('assets/written/bank.json').then((r) => r.json());
    return BANK;
  }
  const shuffle = (a) => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };

  /** 選項換位（「以上皆是」這類 pin 題的最後一個選項固定在最後） */
  function prep(q) {
    let idx = [0, 1, 2, 3];
    idx = q.pin ? shuffle(idx.slice(0, 3)).concat([3]) : shuffle(idx);
    return Object.assign({}, q, { options: idx.map((i) => q.options[i]), answer: q.answer.map((a) => idx.indexOf(a)) });
  }
  function stem(q, B) {
    const parts = String(q.q).split(/\[\[img:(\d+)\]\]/);
    return parts.map((p, i) => (i % 2 ? h('img', { class: 'qimg', src: B.images[p] || '', alt: '題目附圖' }) : p));
  }

  function pickExam(B, n) {
    const by = {};
    for (const q of B.questions) (by[q.unit] = by[q.unit] || []).push(q);
    const total = B.questions.length;
    let out = [];
    for (const u of B.units) {
      const list = by[u.code] || [];
      out = out.concat(shuffle(list).slice(0, Math.max(1, Math.round((n * list.length) / total))));
    }
    return shuffle(out).slice(0, n);
  }

  global.App.register('written', {
    leave() { clearInterval(this.timer); },
    async render(main) {
      this.main = main;
      const B = await bank();
      const hist = await S.writtenHistory();
      const unitSel = h('select', {}, h('option', { value: '' }, '全部單元'), B.units.map((u) => h('option', { value: u.code }, u.code + ' ' + u.name)));
      const numSel = h('select', {}, [10, 20, 40].map((n) => h('option', { value: n }, n + ' 題')));
      main.append(h('section', { class: 'card' },
        h('h2', {}, '📝 學科線上測驗'),
        h('p', {}, '題庫共 ', h('b', {}, B.questions.length), ' 題，分 ' + B.units.length + ' 個單元，每題都有解說。題目與選項每次都重新排序。'),
        h('p', { class: 'muted small' }, '題庫來源：' + B.source + '。'),
        h('div', { class: 'wgrid' },
          h('div', { class: 'card sub' }, h('h3', {}, '🧪 模擬考'), h('p', {}, '依各單元題數比例抽 80 題，限時 100 分鐘，60 分及格；交卷後才看答案與解說。'),
            h('button', { class: 'primary big', onclick: () => this.exam(pickExam(B, 80), B, true) }, '開始模擬考')),
          h('div', { class: 'card sub' }, h('h3', {}, '📖 單元練習'), h('p', {}, '選單元和題數，每答一題立刻告訴您對錯和解說。'),
            h('div', { class: 'acts' }, unitSel, numSel,
              h('button', { class: 'primary', onclick: () => {
                const pool = B.questions.filter((q) => !unitSel.value || q.unit === unitSel.value);
                this.exam(shuffle(pool).slice(0, Number(numSel.value)), B, false, unitSel.value);
              } }, '開始練習'))))),
        hist.length ? h('section', { class: 'card' }, h('h2', {}, '最近成績'),
          h('table', { class: 'tbl' }, h('tr', {}, h('th', {}, '時間'), h('th', {}, '方式'), h('th', {}, '答對'), h('th', {}, '分數')),
            hist.slice(-10).reverse().map((r) => h('tr', {}, h('td', {}, r.at), h('td', {}, r.mode), h('td', {}, r.ok + '／' + r.total), h('td', {}, h('b', { class: r.score >= 60 ? 'ok' : 'bad' }, r.score)))))) : null);
    },

    exam(list, B, isExam, unit) {
      const main = this.main;
      main.innerHTML = '';
      const qs = list.map(prep);
      const clock = h('b', { class: 'clock' });
      const cards = qs.map((q, k) => {
        const card = h('div', { class: 'qcard' },
          h('div', { class: 'qhead' }, h('span', { class: 'qn' }, k + 1), h('span', { class: 'qt single' }, '單選'), h('b', {}, stem(q, B)), h('small', { class: 'muted' }, '　題號 ' + q.no)),
          h('div', { class: 'opts' }, q.options.map((o, i) => h('label', { class: 'opt' },
            h('input', { type: 'radio', name: 'w' + k, value: i, onchange: () => { if (!isExam) show(k); } }), h('span', { class: 'ol' }, 'ABCD'[i]), h('span', {}, o)))),
          h('div', { class: 'qres' }));
        return card;
      });
      const picked = (k) => { const x = global.UI.$('input:checked', cards[k]); return x ? Number(x.value) : -1; };
      const show = (k) => {
        const q = qs[k], card = cards[k], p = picked(k), right = p === q.answer[0];
        card.classList.add(right ? 'right' : 'wrong');
        global.UI.$$('label.opt', card).forEach((lb, i) => { lb.classList.toggle('ans', i === q.answer[0]); lb.querySelector('input').disabled = true; });
        global.UI.$('.qres', card).append(h('p', {}, h('b', {}, right ? '✅ 答對了' : '❌ 正確答案：' + 'ABCD'[q.answer[0]]), '　', q.explain));
        return right;
      };
      const result = h('div');
      const submit = h('button', { class: 'primary big', onclick: () => finish(false) }, '交卷');
      main.append(h('section', { class: 'card' },
        h('div', { class: 'acts' }, h('button', { onclick: () => global.App.go('written') }, '◀ 回學科測驗'),
          h('h2', { style: { margin: 0 } }, isExam ? '🧪 模擬考（80 題・100 分鐘）' : '📖 單元練習（' + qs.length + ' 題）'), isExam ? clock : null),
        cards, h('div', { class: 'acts' }, submit), result));
      const t0 = Date.now(), LIMIT = 100 * 60;
      clearInterval(this.timer);
      if (isExam) {
        const tick = () => {
          const left = LIMIT - Math.floor((Date.now() - t0) / 1000);
          clock.textContent = '⏱ 剩 ' + Math.floor(left / 60) + ' 分 ' + String(left % 60).padStart(2, '0') + ' 秒';
          if (left <= 0) finish(true);
        };
        tick(); this.timer = setInterval(tick, 1000);
      }
      const finish = async (timeout) => {
        const blank = qs.map((q, k) => (picked(k) < 0 ? k + 1 : 0)).filter(Boolean);
        if (!timeout && blank.length && blank.length <= 20 && !(await global.UI.confirm('第 ' + blank.join('、') + ' 題還沒作答，確定要交卷嗎？', '交卷'))) return;
        if (!timeout && blank.length > 20 && !(await global.UI.confirm('還有 ' + blank.length + ' 題沒作答，確定要交卷嗎？', '交卷'))) return;
        clearInterval(this.timer);
        let ok = 0;
        qs.forEach((q, k) => { const done = cards[k].classList.contains('right') || cards[k].classList.contains('wrong'); if (done ? cards[k].classList.contains('right') : show(k)) ok++; });
        submit.disabled = true;
        const score = Math.round((ok * 100) / qs.length);
        const wrongUnits = {};
        qs.forEach((q, k) => { if (!cards[k].classList.contains('right')) wrongUnits[q.unit] = (wrongUnits[q.unit] || 0) + 1; });
        await S.writtenDone({ mode: isExam ? '模擬考' : '單元練習' + (unit ? ' ' + unit : ''), ok, total: qs.length, score, seconds: Math.round((Date.now() - t0) / 1000), wrong: wrongUnits });
        const weak = Object.entries(wrongUnits).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([c, n]) => ((B.units.find((u) => u.code === c) || {}).name || c) + ' ' + n + ' 題');
        result.append(h('div', { class: 'card ' + (score >= 60 ? 'pass' : 'fail') },
          h('h2', {}, (timeout ? '⏰ 時間到！' : '') + (score >= 60 ? '🎉 及格！' : '再加油！') + score + ' 分（答對 ' + ok + '／' + qs.length + ' 題）'),
          weak.length ? h('p', {}, '錯比較多的單元：' + weak.join('、') + '。') : h('p', {}, '全部答對，太厲害了！'),
          h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: () => global.App.go('written') }, '回學科測驗'))));
        result.scrollIntoView({ behavior: 'smooth', block: 'center' });
      };
    },
  });
})(window);
