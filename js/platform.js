/**
 * 平台（Platform）：分辨「線上版」「電腦版」「手機 App」，並提供各自的連接層。
 * 電腦版網址帶 ?k=金鑰，由程式核心（Python＋內建 MariaDB）提供 /api/…（帳號、權限、成績、文章）。
 * 線上版／手機版沒有資料庫：成績與設定存在這台裝置（localStorage），只有一位使用者。
 */
(function (global) {
  'use strict';

  const qs = new URLSearchParams(location.search);
  const KEY = qs.get('k') || sessionStorage.getItem('cj_k') || '';
  if (KEY) sessionStorage.setItem('cj_k', KEY);

  const P = {
    desktop: !!KEY,
    key: KEY,
    sid: sessionStorage.getItem('cj_sid') || '',
    user: null,        // 登入的使用者 { uid, name, is_admin, perms }
    state: null,       // /api/state
    onLoggedOut: null,
  };

  P.setSession = (s) => { P.sid = s || ''; if (s) sessionStorage.setItem('cj_sid', s); else sessionStorage.removeItem('cj_sid'); };

  async function req(name, opts, q) {
    const url = '/api/' + name + '?k=' + encodeURIComponent(KEY) + (q || '');
    let r;
    try {
      r = await fetch(url, Object.assign({ headers: { 'X-Session': P.sid } }, opts));
    } catch (e) {
      throw new Error('無法連到程式核心（可能已關閉），請重新開啟程式');
    }
    let j = null;
    try { j = await r.json(); } catch (e) { /* 非 JSON */ }
    if (!r.ok || !j || j.ok === false) {
      const msg = (j && j.error) || ('錯誤 ' + r.status);
      if (r.status === 401 && P.onLoggedOut) P.onLoggedOut();
      throw new Error(msg);
    }
    return j.data;
  }
  P.api = (name, body) => req(name, { method: 'POST', body: JSON.stringify(body || {}), headers: { 'X-Session': P.sid, 'Content-Type': 'application/json' } });
  P.get = (name, params) => req(name, { method: 'GET' }, params ? '&' + new URLSearchParams(params).toString() : '');

  /** 權限：線上版沒有帳號，一律可用；電腦版依使用者等級（0 無、1 查詢、2 維護） */
  P.level = (func) => {
    if (!P.desktop) return 2;
    if (!P.user) return 0;
    if (P.user.is_admin) return 2;
    return Number((P.user.perms || {})[func] || 0);
  };
  P.can = (func, lvl = 1) => P.level(func) >= lvl;
  P.need = (func, lvl, what) => {
    if (!P.can(func, lvl)) throw new Error(`您沒有「${what || func}」的權限，請洽系統管理員`);
  };

  // 手機 App 外殼：iPhone／iPad（window.ZMSIOS，由 App 注入）、Android（window.ZMSAndroid）
  P.ios = !!global.ZMSIOS;
  P.android = !!global.ZMSAndroid;
  P.mobileApp = P.ios || P.android;

  /** 存檔（Blob）：Android App → 「下載/資料助秘技術士動漫」＋分享選單；iPhone／iPad App → 分享選單；網頁 → 瀏覽器下載 */
  P.saveBlob = async (blob, filename) => {
    if (P.desktop) {                      // 電腦版：存到「文件\資料助秘技術士動漫」並在檔案總管顯示
      if (blob.size > 2000000) {          // 影片等大檔：直接傳原始位元組
        const r = await fetch('/api/save_blob?k=' + encodeURIComponent(KEY) + '&name=' + encodeURIComponent(filename), { method: 'POST', headers: { 'X-Session': P.sid }, body: blob });
        const j = await r.json().catch(() => null);
        if (!r.ok || !j || !j.ok) throw new Error((j && j.error) || '存檔失敗');
        return j.data.path;
      }
      const u8 = new Uint8Array(await blob.arrayBuffer());
      let bin = '';
      for (let i = 0; i < u8.length; i += 0x8000) bin += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
      return (await P.api('save_file', { name: filename, b64: btoa(bin) })).path;
    }
    if (P.android && global.ZMSAndroid.saveBegin) {
      const A = global.ZMSAndroid;
      const b = JSON.parse(A.saveBegin(filename, blob.type || 'application/octet-stream'));
      if (b.status !== 'ok') throw new Error(b.message);
      const CH = 3 * 256 * 1024;
      for (let off = 0; off < blob.size; off += CH) {
        const u8 = new Uint8Array(await blob.slice(off, off + CH).arrayBuffer());
        let bin = '';
        for (let i = 0; i < u8.length; i += 0x8000) bin += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
        const r = JSON.parse(A.saveChunk(b.id, btoa(bin)));
        if (r.status !== 'ok') throw new Error(r.message);
      }
      const e = JSON.parse(A.saveEnd(b.id));
      if (e.status !== 'ok') throw new Error(e.message);
      return e.path;
    }
    if (P.ios) {
      const r = await fetch('/__save?name=' + encodeURIComponent(filename), { method: 'POST', body: blob });
      if (!r.ok) throw new Error('存檔失敗');
      return filename + '（已開啟分享選單）';
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    return filename;
  };

  /** 下載文字檔：電腦版存到「文件\資料助秘技術士動漫」並在檔案總管顯示；其他版本照 saveBlob */
  P.saveText = async (text, filename, mime = 'text/csv') => {
    if (P.desktop) {
      const r = await P.api('save_file', { name: filename, text });
      return r.path;
    }
    const bom = /csv/.test(mime) ? '﻿' : '';
    return P.saveBlob(new Blob([bom + text], { type: mime + ';charset=utf-8' }), filename);
  };

  /** 開外部網址（手機 App 交給系統瀏覽器） */
  P.openUrl = (url) => {
    if (P.desktop) return P.api('native', { what: 'open_url', url }).catch(() => global.open(url, '_blank'));
    if (P.android && global.ZMSAndroid.openUrl) return global.ZMSAndroid.openUrl(url);
    if (P.ios && global.ZMSIOS.openUrl) return global.ZMSIOS.openUrl(url);
    return global.open(url, '_blank', 'noopener');
  };

  /** 電腦版選檔 → [{name, text}]（線上版回傳 null，改用 <input type=file>） */
  P.pickTextFiles = async (kind) => {
    if (!P.desktop) return null;
    const paths = await P.api('native', { what: 'pick_file', kind });
    const out = [];
    for (const p of paths || []) out.push(await P.api('open_text', { path: p }));
    return out;
  };

  global.Platform = P;
})(window);
