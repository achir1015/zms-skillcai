/* 單元資料：assets/units/index.json（8 個術科單元的目錄）＋ NN.json（故事學習本、動漫分鏡、測驗題、評審題號）。
 * 沿用 Course 這個名稱（lessons＝單元），學習紀錄、系統頁面共用。 */
(function (global) {
  'use strict';
  const C = { lessons: [], byId: {}, full: {}, passRate: 0.8 };
  let loading = null;

  // 角色：代號 → 姓名、職稱、名牌顏色
  C.CAST = {
    narrator: { name: '旁白', role: '', color: '#4a5866' },
    nurse_f: { name: '林曉晴', role: '護理師', color: '#3b6ea5' },
    nurse_m: { name: '陳宇翔', role: '護理師', color: '#2f7f86' },
    cg_m: { name: '王建民', role: '照顧服務員', color: '#c0703a' },
    cg_f: { name: '黃美玲', role: '照顧服務員', color: '#a8573a' },
    patient_f: { name: '張秀英', role: '病人（張阿嬤）', color: '#7a5ea8' },
    patient_m: { name: '李明德', role: '病人（李阿公）', color: '#5a63a8' },
    family_f: { name: '張雅婷', role: '家屬（孫女）', color: '#b0567a' },
    family_m: { name: '李俊傑', role: '家屬（孫子）', color: '#4f8a5b' },
  };
  C.BG = { ward: '病房', ward_night: '夜間病房', station: '護理站', corridor: '病房走廊', bathroom: '病房浴室', sink: '洗手台', utility: '準備室', lounge: '交誼廳' };
  C.PROPS = {
    ice_pack: ['🧊', '冰枕'], towel: ['🧣', '毛巾'], basin: ['🥣', '臉盆'], water: ['💧', '溫水'], soap: ['🧴', '洗手液'], body_soap: ['🧼', '肥皂'], sanitizer: ['🧴', '酒精乾洗手'],
    gloves: ['🧤', '手套'], mask: ['😷', '口罩'], apron: ['🥼', '隔離衣'], toothbrush: ['🪥', '牙刷'], mouthwash: ['🫗', '漱口水'], cup: ['🥛', '水杯'],
    straw: ['🥤', '吸管'], swab: ['🦯', '棉棒'], lotion: ['🧴', '乳液'], comb: ['🪮', '梳子'], shampoo: ['🧴', '洗髮精'], hairdryer: ['💨', '吹風機'],
    bedpan: ['🚽', '便盆'], toilet_paper: ['🧻', '衛生紙'], screen: ['🚪', '圍簾'], clothes: ['👕', '衣服'], blanket: ['🛌', '被子'], pillow: ['🛏️', '枕頭'],
    wheelchair: ['🦽', '輪椅'], walker: ['🦯', '助行器'], gait_belt: ['🎗️', '移位腰帶'], slipper: ['🥿', '防滑鞋'], ng_syringe: ['💉', '灌食空針'],
    formula: ['🍼', '灌食配方'], bowl: ['🥣', '碗'], spoon: ['🥄', '湯匙'], bib: ['🧣', '圍兜'], nail_clipper: ['✂️', '指甲剪'], nail_file: ['💅', '指甲銼'],
    restraint: ['🎗️', '約束帶'], bell: ['🔔', '呼叫鈴'], catheter: ['🩺', '導尿管'], urine_bag: ['🫙', '尿袋'], cotton: ['☁️', '棉球'], alcohol: ['🧪', '酒精'],
    thermometer: ['🌡️', '體溫計'], clock: ['⏰', '時間'], record: ['📋', '紀錄單'], id_band: ['🪪', '手圈'], trash: ['🗑️', '感染垃圾桶'], bed_rail: ['🛡️', '床欄'],
    stethoscope: ['🩺', '聽診器'], oil: ['🫒', '嬰兒油'],
  };

  C.load = function () {
    if (!loading) {
      loading = (async () => {
        const idx = await fetch('assets/units/index.json', { cache: 'no-cache' }).then((r) => r.json());
        C.passRate = idx.pass_rate || 0.8;
        C.lessons = idx.units;
        for (const L of C.lessons) C.byId[L.id] = L;
        return C;
      })();
    }
    return loading;
  };
  /** 完整單元內容（故事、分鏡、測驗） */
  C.unit = async function (id) {
    if (!C.full[id]) C.full[id] = await fetch('assets/units/' + id + '.json', { cache: 'no-cache' }).then((r) => { if (!r.ok) throw new Error('找不到單元 ' + id); return r.json(); });
    return C.full[id];
  };

  C.lesson = (id) => C.byId[id];
  C.index = (id) => C.lessons.findIndex((L) => L.id === id);
  C.next = (id) => C.lessons[C.index(id) + 1] || null;
  C.prev = (id) => C.lessons[C.index(id) - 1] || null;
  C.who = (k) => C.CAST[k] || { name: k, role: '', color: '#334155' };

  /** 測驗：題目順序、選項順序每次打亂（答案跟著換） */
  C.makeQuiz = function (u) {
    const qs = u.quiz.map((q, i) => {
      const order = shuffle(q.options.map((_, k) => k));
      return { i, type: q.type, q: q.q, options: order.map((k) => q.options[k]), answer: q.answer.map((a) => order.indexOf(a)).sort(), explain: q.explain, items: q.items || [] };
    });
    return shuffle(qs);
  };
  function shuffle(a) { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
  C.shuffle = shuffle;

  global.Course = C;
})(window);
