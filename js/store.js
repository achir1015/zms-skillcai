/* 資料存取：電腦版 → 程式核心（MariaDB，有帳號與權限）；線上版／手機版 → 這台裝置的 localStorage。
 * 畫面只呼叫 Store.*，不用管現在是哪一種版本。 */
(function (global) {
  'use strict';
  const P = global.Platform;
  const LS = 'zms-skillcai.v1';
  const EMPTY = () => ({ progress: {}, sessions: [], events: [], exercises: [], drafts: {}, snippets: [], pref: {}, seq: 1 });

  function load() {
    try { return Object.assign(EMPTY(), JSON.parse(localStorage.getItem(LS) || '{}')); } catch (e) { return EMPTY(); }
  }
  function save(d) {
    if (d.events.length > 6000) d.events = d.events.slice(-6000);
    if (d.exercises.length > 800) d.exercises = d.exercises.slice(-800);
    try { localStorage.setItem(LS, JSON.stringify(d)); } catch (e) { d.events = d.events.slice(-1500); d.exercises = d.exercises.slice(-200); localStorage.setItem(LS, JSON.stringify(d)); }
  }
  const pad = (n) => String(n).padStart(2, '0');
  const stamp = (t, sec) => { const d = new Date(t); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes()) + (sec ? ':' + pad(d.getSeconds()) : ''); };
  const now = () => stamp(Date.now());

  const S = {};
  S.local = () => !P.desktop;

  // ---------------------------------------------------------------- 進度
  S.progress = async function (uid) {
    if (P.desktop) return P.get('progress', uid ? { uid } : null);
    const d = load();
    let resume = null;
    const ds = Object.entries(d.drafts).sort((a, b) => (a[1].updated_at < b[1].updated_at ? 1 : -1));
    for (const [lid, dr] of ds) if ((d.progress[lid] || {}).status !== 'passed') { resume = { lesson: lid, stage: dr.stage, at: dr.updated_at }; break; }
    return { progress: d.progress, resume };
  };

  S.openLesson = async function (lid) {
    if (P.desktop) return P.api('lesson_open', { lesson: lid });
    const d = load();
    const Cs = global.Course;
    const i = Cs.index(lid);
    // 術科單元彼此獨立，任何單元都能直接上課（不用先通過上一單元）
    if (!d.progress[lid]) d.progress[lid] = { status: 'learning', stage: 'explain', attempts: 0, asks: 0, seconds: 0, started_at: now(), passed_at: '' };
    for (const s of d.sessions) if (!s.ended_at) { s.ended_at = now(); s.result = 'break'; }
    const sid = d.seq++;
    d.sessions.push({ id: sid, uid: 'me', lesson: lid, started_at: now(), ended_at: '', seconds: 0, pauses: 0, result: '' });
    const draft = d.drafts[lid] || null;
    d.events.push({ id: d.seq++, session_id: sid, lesson: lid, kind: 'start', content: draft ? '繼續上課' : '開始上課', at: stamp(Date.now(), 1) });
    save(d);
    const ex = draft && draft.exercise_id ? d.exercises.find((x) => x.id === draft.exercise_id) || null : null;
    return { session_id: sid, draft, exercise: ex, progress: d.progress[lid] };
  };

  S.event = async function (sid, lid, kind, content, detail) {
    if (P.desktop) return P.api('event', { sid, lesson: lid, kind, content, detail });
    const d = load();
    d.events.push({ id: d.seq++, session_id: sid, lesson: lid, kind, content: String(content || '').slice(0, 4000), at: stamp(Date.now(), 1) });
    const pr = d.progress[lid];
    if (pr && kind === 'ask') pr.asks++;
    if (pr && kind === 'submit') pr.attempts++;
    if (kind === 'pause') { const s = d.sessions.find((x) => x.id === sid); if (s) s.pauses++; }
    save(d);
  };

  S.tick = async function (sid, lid, seconds, stage) {
    if (P.desktop) return P.api('tick', { sid, lesson: lid, seconds, stage });
    const d = load();
    const s = d.sessions.find((x) => x.id === sid);
    if (s) s.seconds += seconds;
    if (d.progress[lid]) { d.progress[lid].seconds += seconds; if (stage) d.progress[lid].stage = stage; }
    save(d);
  };

  S.endSession = async function (sid, lid, result) {
    if (P.desktop) return P.api('session_end', { sid, lesson: lid, result });
    const d = load();
    const s = d.sessions.find((x) => x.id === sid);
    if (s && !s.ended_at) { s.ended_at = now(); s.result = result || 'break'; }
    save(d);
  };

  S.saveDraft = async function (lid, dr) {
    if (P.desktop) return P.api('draft', Object.assign({ lesson: lid }, dr));
    const d = load();
    d.drafts[lid] = Object.assign({}, dr, { updated_at: now() });
    save(d);
  };

  // ---------------------------------------------------------------- 測驗
  /** 交卷：r = { ok, total, passed, detail:[{q 原題號, picked, ok}] }；答錯的題目記成 error（附評審題號），通過時回傳 next＝下一單元 */
  S.finishQuiz = async function (sid, lid, r) {
    const u = global.Course.full[lid];
    const wrong = (r.detail || []).filter((d) => !d.ok).map((d) => {
      const q = u ? u.quiz[d.q] : null;
      return q ? '答錯：' + (q.items && q.items.length ? '題號 ' + q.items.join('、') + '｜' : '') + q.q : '答錯第 ' + (d.q + 1) + ' 題';
    });
    if (P.desktop) return P.api('quiz_done', { sid, lesson: lid, ok: r.ok, total: r.total, detail: r.detail, wrong });
    for (const w of wrong) await S.event(sid, lid, 'error', w);
    await S.event(sid, lid, 'submit', '交卷：答對 ' + r.ok + '／' + r.total + ' 題' + (r.passed ? '（通過）' : '（未通過）'));
    const out = { passed: !!r.passed };
    const d = load();
    const pr = d.progress[lid];
    if (pr) { pr.best = Math.max(pr.best || 0, Math.round((r.ok * 100) / r.total)); }
    save(d);
    if (r.passed) {
      const d2 = load();
      const p2 = d2.progress[lid]; if (p2) { p2.status = 'passed'; p2.passed_at = p2.passed_at || now(); }
      delete d2.drafts[lid];
      save(d2);
      await S.event(sid, lid, 'pass', '通過本單元');
      await S.endSession(sid, lid, 'passed');
      const n = global.Course.next(lid);
      out.next = n ? n.id : '';
    } else await S.event(sid, lid, 'fail', '未達 ' + Math.round(global.Course.passRate * 100) + ' 分');
    return out;
  };

  // ---------------------------------------------------------------- 學科線上測驗
  S.writtenDone = async function (r) {
    if (P.desktop) return P.api('written_done', r);
    const d = load();
    d.written = d.written || [];
    d.written.push(Object.assign({ at: now() }, r));
    if (d.written.length > 200) d.written = d.written.slice(-200);
    save(d);
  };
  S.writtenHistory = async function (uid) {
    if (P.desktop) return P.get('written_history', uid ? { uid } : null);
    return load().written || [];
  };

  // ---------------------------------------------------------------- 學習紀錄
  S.summary = async function (uid) {
    if (P.desktop) return P.get('summary', uid ? { uid } : null);
    const d = load();
    const counts = {};
    for (const e of d.events) counts[e.kind] = (counts[e.kind] || 0) + 1;
    const lim = stamp(Date.now() - 30 * 86400000);
    const byDay = {};
    for (const s of d.sessions) if (s.started_at >= lim) { const k = s.started_at.slice(5, 10).replace('-', '/'); byDay[k] = (byDay[k] || 0) + s.seconds; }
    const last = d.sessions.length ? d.sessions[d.sessions.length - 1].started_at : '';
    return { user: { uid: 'me', name: '我', dept: '' }, sessions: d.sessions.length, seconds: d.sessions.reduce((a, s) => a + s.seconds, 0), counts,
      daily: Object.keys(byDay).sort().map((k) => ({ d: k, secs: byDay[k] })), progress: d.progress, last };
  };
  S.sessions = async function (o = {}) {
    if (P.desktop) return P.get('sessions', o);
    const d = load();
    let rows = d.sessions.slice().reverse();
    if (o.lesson) rows = rows.filter((s) => s.lesson === o.lesson);
    return rows.slice(0, 300).map((s) => {
      const ev = d.events.filter((e) => e.session_id === s.id);
      return Object.assign({}, s, { asks: ev.filter((e) => e.kind === 'ask').length, errors: ev.filter((e) => e.kind === 'error').length, hints: ev.filter((e) => e.kind === 'hint').length });
    });
  };
  S.events = async function (o = {}) {
    if (P.desktop) return P.get('events', Object.assign({}, o, { kinds: (o.kinds || []).join(',') }));
    let rows = load().events.slice().reverse();
    if (o.lesson) rows = rows.filter((e) => e.lesson === o.lesson);
    if (o.session_id) rows = rows.filter((e) => e.session_id === o.session_id);
    if (o.kinds && o.kinds.length) rows = rows.filter((e) => o.kinds.includes(e.kind));
    return rows.slice(0, o.limit || 500);
  };
  S.classOverview = async function (dept) { return P.desktop ? P.get('class', dept ? { dept } : null) : { rows: [], depts: [] }; };
  S.resetLesson = async function (uid, lid) {
    if (P.desktop) return P.api('reset_lesson', { uid, lesson: lid });
    const d = load(); delete d.progress[lid]; delete d.drafts[lid]; save(d);
  };

  // ---------------------------------------------------------------- 虛擬練習場（舊版範例程式，保留相容）
  S.snippets = async function () { return P.desktop ? P.get('snippets') : load().snippets.slice().reverse(); };
  S.saveSnippet = async function (s) {
    if (P.desktop) return (await P.api('snippet_save', s)).id;
    const d = load();
    if (s.id) { const x = d.snippets.find((y) => y.id === s.id); if (x) Object.assign(x, s, { updated_at: now() }); }
    else { s.id = d.seq++; s.updated_at = now(); d.snippets.push(s); }
    save(d); return s.id;
  };
  S.deleteSnippet = async function (id) {
    if (P.desktop) return P.api('snippet_delete', { id });
    const d = load(); d.snippets = d.snippets.filter((x) => x.id !== id); save(d);
  };

  // ---------------------------------------------------------------- AI 助秘
  S.aiSettings = async function () {
    if (P.desktop) return P.get('ai_settings');
    const p = load().pref;
    const k = p.ai_key || '';
    return { my_key: k ? k.slice(0, 7) + '…' + k.slice(-4) : '', company_key: '', model: p.ai_model || '', can_edit: true, ready: !!k };
  };
  S.saveAI = async function (o) {
    if (P.desktop) return P.api('ai_settings', o);
    const d = load();
    if (o.my_key !== undefined && o.my_key !== null) d.pref.ai_key = o.my_key.trim();
    if (o.model !== undefined && o.model !== null) d.pref.ai_model = o.model.trim();
    save(d);
    return S.aiSettings();
  };
  /** 呼叫 Claude：電腦版由程式核心代為呼叫（金鑰在資料庫）；線上版從瀏覽器直接呼叫（金鑰只存在這台裝置） */
  S.ai = async function (req) {
    if (P.desktop) return P.api('ai', req);
    const p = load().pref;
    if (!p.ai_key) throw new Error('還沒有設定 Claude API 金鑰：請到「系統 → AI 助秘設定」填入自己的金鑰。');
    const model = p.ai_model || 'claude-opus-5-5';
    const body = { model, max_tokens: req.max_tokens || 4000, system: req.system, messages: req.messages, output_config: { effort: req.effort || 'low' } };
    if (req.schema) body.output_config.format = { type: 'json_schema', schema: req.schema };
    const headers = { 'content-type': 'application/json', 'x-api-key': p.ai_key, 'anthropic-version': '2023-06-01', 'anthropic-dangerous-direct-browser-access': 'true' };
    if (['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-fable-5-2'].includes(model)) { headers['anthropic-beta'] = 'server-side-fallback-2026-07-01'; body.fallbacks = 'default'; }
    let r;
    try { r = await fetch('https://api.anthropic.com/v1/messages', { method: 'POST', headers, body: JSON.stringify(body) }); } catch (e) { throw new Error('連不上 AI 服務，請確認網路。'); }
    const j = await r.json().catch(() => null);
    if (!r.ok) {
      const m = (j && j.error && j.error.message) || ('錯誤 ' + r.status);
      if (r.status === 401) throw new Error('Claude API 金鑰不正確或已失效，請到「系統 → AI 助秘設定」重新填寫。');
      if (r.status === 429) throw new Error('AI 使用量暫時到上限了，請稍等一下再問。');
      if (/credit|billing/i.test(m)) throw new Error('Claude API 帳戶的額度不足，請到 Claude Console 儲值。');
      throw new Error('AI 服務錯誤：' + m);
    }
    if (j.stop_reason === 'refusal') throw new Error('AI 助秘無法回答這個問題，換個方式問問看。');
    return { text: (j.content || []).filter((b) => b.type === 'text').map((b) => b.text).join(''), model: j.model };
  };

  // ---------------------------------------------------------------- 偏好、備份、虛擬範例（線上版）
  S.pref = async function (patch) {
    if (P.desktop && P.user) return patch ? P.api('pref', patch) : P.get('pref');
    const d = load();
    if (patch) { Object.assign(d.pref, patch); save(d); }
    const out = Object.assign({}, d.pref); delete out.ai_key; return out;
  };
  S.exportLocal = () => { const d = load(); delete d.pref.ai_key; return JSON.stringify(d); };
  S.importLocal = (text) => { const x = JSON.parse(text); if (!x.progress || !Array.isArray(x.events)) throw new Error('不是本系統的備份檔'); const d = load(); const key = d.pref.ai_key; Object.assign(d, x); if (key) d.pref.ai_key = key; save(d); };
  S.clearLocal = () => { const d = load(); const key = d.pref.ai_key; const n = EMPTY(); if (key) n.pref.ai_key = key; save(n); };
  /** 線上版虛擬範例：先通過前 3 個術科單元＋學科模擬考 3 次、帶上課紀錄、發問與錯誤（可清除） */
  S.localDemo = function (on) {
    const d = load();
    const isDemo = (x) => x.demo;
    d.sessions = d.sessions.filter((x) => !isDemo(x)); d.events = d.events.filter((x) => !isDemo(x));
    for (const k of Object.keys(d.progress)) if (d.progress[k].demo) delete d.progress[k];
    d.written = (d.written || []).filter((x) => !isDemo(x));
    if (on) {
      const ls = global.Course.lessons.slice(0, 4);
      let t = Date.now() - 12 * 86400000;
      const wr = ['答錯：題號 05｜洗手時要搓揉多久？', '答錯：題號 13｜測量脈搏要數多久？', '答錯：題號 06｜哈姆立克法的施力位置？'];
      ls.forEach((L, i) => {
        const passed = i < 3;
        t += 36 * 3600000;
        const sid = d.seq++;
        const secs = 900 + i * 140;
        d.sessions.push({ id: sid, uid: 'me', lesson: L.id, started_at: stamp(t), ended_at: stamp(t + secs * 1000 + 120000), seconds: secs, pauses: i % 2, result: passed ? 'passed' : 'break', demo: 1 });
        const ev = [['start', '開始學習'], ['explain', '讀故事：第一章'], ['explain', '讀故事：第二章'], ['demo', '看完故事影片'], ['quiz', '開始測驗（12 題）'], ['error', wr[i % 3]], ['submit', passed ? '交卷：答對 11／12 題（通過）' : '交卷：答對 8／12 題（未通過）']];
        ev.push(passed ? ['pass', '通過本單元'] : ['fail', '未達 80 分']);
        ev.forEach((e, k) => d.events.push({ id: d.seq++, session_id: sid, lesson: L.id, kind: e[0], content: e[1], at: stamp(t + k * 120000, 1), demo: 1 }));
        d.progress[L.id] = { status: passed ? 'passed' : 'learning', stage: 'quiz', attempts: passed ? 1 : 1, asks: 0, seconds: secs, started_at: stamp(t), passed_at: passed ? stamp(t + secs * 1000) : '', demo: 1 };
      });
      [44, 51, 58].forEach((ok, i) => d.written.push({ mode: '模擬考', ok, total: 80, score: Math.round(ok * 100 / 80), seconds: 4200 - i * 500, wrong: {}, at: stamp(Date.now() - (3 - i) * 86400000), demo: 1 }));
    }
    save(d);
  };
  S.hasLocalDemo = () => Object.values(load().progress).some((p) => p.demo);

  global.Store = S;
})(window);
