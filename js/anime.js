/**
 * 動漫分鏡播放器（Canvas 1280×720）：醫院背景、角色立繪（使用者提供的人物設定分鏡圖切出來的）、病床、道具、
 * 虛擬鏡頭（誰說話推近誰）、跟著聲音動的身體、走路進場、情緒小圖示、會跳的道具卡、光圈換場、窗光與光點，
 * 評審重點字幕、對話框（逐字出現）、每句台詞的真人配音（assets/voice/u/<單元>-<分鏡>-<句>.mp3）。
 * 配音檔還沒有的句子照字數估時間、只顯示字幕。可以錄成影片（MediaRecorder：能錄 MP4 就錄 MP4，否則 WebM）。
 *
 *   const pl = Anime.create(容器, 單元資料, { style: 'toon'|'real', onScene, onLine, onEnd, sceneBg(unitId, sceneId) });
 *   pl.play(); pl.pause(); pl.toggle(); pl.goScene(i); pl.next(); pl.prev(); pl.setRate(1.25); pl.destroy();
 *   const blob = await pl.record(onProgress)   // 從頭播到尾並錄影
 */
(function (global) {
  'use strict';
  const W = 1280, H = 720;
  const FONT = '"Microsoft JhengHei", "PingFang TC", "Noto Sans TC", "Heiti TC", sans-serif';
  const POS = { L: 250, C: 640, R: 1030 };
  const imgCache = {};

  function loadImg(src) {
    if (!src) return Promise.resolve(null);
    if (!imgCache[src]) {
      imgCache[src] = new Promise((res) => {
        const im = new Image();
        im.onload = () => res(im);
        im.onerror = () => res(null);
        im.src = src;
      });
    }
    return imgCache[src];
  }
  const ease = (t) => (t <= 0 ? 0 : t >= 1 ? 1 : 1 - Math.pow(1 - t, 3));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  function rr(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }
  function wrap(ctx, text, maxW) {
    const out = [];
    let cur = '';
    for (const ch of String(text)) {
      if (ctx.measureText(cur + ch).width > maxW && cur) {
        if ('，。、！？；：」』）'.includes(ch)) { cur += ch; continue; }   // 標點不放行首
        out.push(cur); cur = ch;
      } else cur += ch;
    }
    if (cur) out.push(cur);
    return out;
  }

  function create(host, unit, opts) {
    opts = opts || {};
    const C = global.Course;
    const canvas = document.createElement('canvas');
    canvas.width = W; canvas.height = H;
    canvas.className = 'anime-canvas';
    host.append(canvas);
    const ctx = canvas.getContext('2d');
    const canFilter = 'filter' in ctx;

    const st = {
      style: opts.style || 'toon', playing: false, scene: 0, line: -1, rate: 1,
      clock: 0, last: 0, sceneT0: 0, lineT0: 0, lineDur: 3, lineDone: false, wait: 0,
      ended: false, intro: true, introT0: 0, dead: false, imgs: {}, voiceOk: true,
      cam: { x: 640, y: 360, z: 1 }, amp: 0, ampT: 0, anchors: {}, lean: {},
    };
    const audio = new Audio();
    audio.preload = 'auto';
    let actx = null, dest = null;

    // ------------------------------------------------------------ 圖片
    const castKeys = new Set();
    unit.scenes.forEach((s) => s.cast.forEach((c) => castKeys.add(c.who)));
    async function loadAll() {
      const style = st.style;
      const suf = style === 'toon' ? '_toon' : '';
      const jobs = [];
      for (const k of castKeys) {
        jobs.push(loadImg('assets/cast/' + k + '_front' + suf + '.png').then((im) => (st.imgs[k + '_front'] = im)));
        jobs.push(loadImg('assets/cast/' + k + '_face' + suf + '.png').then((im) => (st.imgs[k + '_face'] = im)));
      }
      for (const s of unit.scenes) {
        const custom = opts.sceneBg && opts.sceneBg(unit.id, s.id);
        const src = custom || ('assets/bg/' + s.bg + suf + '.webp');
        jobs.push(loadImg(src).then(async (im) => {
          if (!im && suf) im = await loadImg('assets/bg/' + s.bg + '.webp');
          st.imgs['bg_' + s.id] = im;
        }));
      }
      await Promise.all(jobs);
    }
    const ready = loadAll();

    // ------------------------------------------------------------ 時間與台詞
    function curScene() { return unit.scenes[st.scene]; }
    function estimate(text) { return clamp(String(text).length * 0.24 + 0.8, 2.2, 12); }

    function startLine(i) {
      const sc = curScene();
      st.line = i;
      st.lineT0 = st.clock;
      st.lineDone = false;
      const ln = sc.lines[i];
      st.lineDur = estimate(ln.text) / st.rate;
      if (opts.onLine) opts.onLine(st.scene, i, ln);
      if (st.voiceOk) {
        audio.src = 'assets/voice/u/' + ln.v + '.mp3';
        audio.playbackRate = st.rate;
        audio.onloadedmetadata = () => { if (st.line === i && isFinite(audio.duration)) st.lineDur = audio.duration / st.rate + 0.15; };
        audio.onended = () => { if (st.line === i) { st.lineDone = true; st.wait = st.clock; } };
        audio.onerror = () => { /* 這句還沒有配音：照字數估時間 */ };
        if (st.playing) audio.play().catch(() => 0);
      }
    }
    function startScene(i) {
      st.scene = clamp(i, 0, unit.scenes.length - 1);
      st.sceneT0 = st.clock;
      st.cam = { x: 640, y: 360, z: 1 };    // 換場時鏡頭回到全景（光圈打開時看得到整個場景）
      st.line = -1;
      st.ended = false;
      audio.pause();
      if (opts.onScene) opts.onScene(st.scene, curScene());
    }

    function step(dt) {
      st.clock += dt;
      if (st.intro) {
        if (st.clock - st.introT0 > 3.2) { st.intro = false; startScene(st.scene); }
        return;
      }
      if (st.ended) return;
      const sc = curScene();
      const since = st.clock - st.sceneT0;
      if (st.line < 0) { if (since > 1.1) startLine(0); return; }
      const el = st.clock - st.lineT0;
      const done = st.lineDone ? st.clock - st.wait > 0.35 : el > st.lineDur + 0.45;
      if (!done) return;
      if (st.line + 1 < sc.lines.length) startLine(st.line + 1);
      else if (st.scene + 1 < unit.scenes.length) startScene(st.scene + 1);
      else { st.ended = true; st.endT0 = st.clock; audio.pause(); if (opts.onEnd) opts.onEnd(); }
    }

    // ------------------------------------------------------------ 繪圖
    // 配色：同一組醫院色調（青綠牆、米白、暖木、深藍灰字），所有字卡、道具卡、病床都從這裡取色，彼此相襯
    const PAL = {
      ink: '#1f2d3d', inkSoft: '#3d4b5c', cream: '#f7f2e9', creamDeep: '#ece3d3', teal: '#2f7f86', tealSoft: '#d6e8e6',
      wood: '#a77c55', amber: '#d29a3e', amberSoft: '#fbf1dc', sheet: '#f4f6f5', quilt1: '#8fb3b9', quilt2: '#5f8f98',
      rail: '#c4cdd2', ok: '#4f9a6a', ng: '#c4573f',
    };
    // 布料紋理（細斜紋＋雜點）：做一次，之後用 pattern 疊在被子、床單上
    const fabric = (() => {
      const c = document.createElement('canvas'); c.width = c.height = 64;
      const g = c.getContext('2d');
      for (let i = 0; i < 64; i += 4) { g.strokeStyle = 'rgba(255,255,255,' + (0.05 + (i % 8) * 0.01) + ')'; g.lineWidth = 1.2; g.beginPath(); g.moveTo(i, 0); g.lineTo(i + 64, 64); g.moveTo(i - 64, 0); g.lineTo(i, 64); g.stroke(); }
      for (let i = 0; i < 260; i++) { g.fillStyle = 'rgba(0,0,0,' + Math.random() * 0.06 + ')'; g.fillRect(Math.random() * 64, Math.random() * 64, 1, 1); }
      return ctx.createPattern(c, 'repeat');
    })();
    // 漂浮的光點（白天是陽光裡的灰塵，夜晚是暗暗的微光）
    const motes = Array.from({ length: 26 }, (_, i) => ({ x: Math.random() * W, y: Math.random() * H, r: 1 + Math.random() * 2.4, s: 6 + Math.random() * 14, p: i * 1.7 }));
    const backOut = (t) => { t = clamp(t, 0, 1); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
    const lineEl = () => (st.line >= 0 ? st.clock - st.lineT0 : 0);

    function drawBg(sc, t) {
      const im = st.imgs['bg_' + sc.id];
      if (im) {
        const z = 1.04 + 0.03 * Math.min(1, t / 16);
        const dir = (st.scene % 2 ? -1 : 1) * 14 * Math.min(1, t / 16);
        const s = Math.max(W / im.width, H / im.height) * z;
        const w = im.width * s, h = im.height * s;
        ctx.drawImage(im, (W - w) / 2 + dir, (H - h) / 2, w, h);
      } else {
        // 還沒有背景圖：畫一間有透視、牆腳線、窗光的病房
        const night = sc.bg === 'ward_night';
        const g = ctx.createLinearGradient(0, 0, 0, 470);
        g.addColorStop(0, night ? '#24324d' : '#e3ece8'); g.addColorStop(1, night ? '#33435f' : '#cfe0db');
        ctx.fillStyle = g; ctx.fillRect(0, 0, W, 470);
        const f = ctx.createLinearGradient(0, 470, 0, H);
        f.addColorStop(0, night ? '#4a5568' : '#d9d2c4'); f.addColorStop(1, night ? '#2d3748' : '#b9b09f');
        ctx.fillStyle = f; ctx.beginPath(); ctx.moveTo(0, 470); ctx.lineTo(W, 470); ctx.lineTo(W, H); ctx.lineTo(0, H); ctx.fill();
        ctx.strokeStyle = 'rgba(0,0,0,.06)'; ctx.lineWidth = 2;
        for (let k = -6; k <= 6; k++) { ctx.beginPath(); ctx.moveTo(640 + k * 70, 470); ctx.lineTo(640 + k * 260, H); ctx.stroke(); }
        ctx.fillStyle = night ? '#3b4a66' : '#b8c9c3'; ctx.fillRect(0, 462, W, 10);
        // 窗戶與窗光
        ctx.fillStyle = night ? '#101a33' : '#f5fbff'; rr(ctx, 120, 90, 300, 220, 10); ctx.fill();
        ctx.strokeStyle = night ? '#55657f' : '#ffffff'; ctx.lineWidth = 10; rr(ctx, 120, 90, 300, 220, 10); ctx.stroke();
        ctx.lineWidth = 6; ctx.beginPath(); ctx.moveTo(270, 90); ctx.lineTo(270, 310); ctx.stroke();
        if (night) { ctx.fillStyle = '#f8f1d8'; ctx.beginPath(); ctx.arc(360, 150, 22, 0, Math.PI * 2); ctx.fill(); }
        ctx.fillStyle = night ? 'rgba(255,255,255,.12)' : 'rgba(255,255,255,.5)'; ctx.font = 'bold 54px ' + FONT; ctx.textAlign = 'center';
        ctx.fillText(C.BG[sc.bg] || '', 860, 230); ctx.textAlign = 'left';
      }
      if (sc.bg === 'ward_night') { ctx.fillStyle = 'rgba(16,26,60,.2)'; ctx.fillRect(0, 0, W, H); }
    }

    // 光線與氣氛：白天斜斜的窗光，晚上四周暗角；加上慢慢飄的光點
    function drawLight(sc, t) {
      const night = sc.bg === 'ward_night';
      ctx.save();
      if (!night) {
        ctx.globalCompositeOperation = 'screen';
        const sway = Math.sin(t * 0.25) * 40;
        const g = ctx.createLinearGradient(80 + sway, 0, 700 + sway, 720);
        g.addColorStop(0, 'rgba(255,244,214,.32)'); g.addColorStop(0.45, 'rgba(255,244,214,.08)'); g.addColorStop(1, 'rgba(255,244,214,0)');
        ctx.fillStyle = g; ctx.beginPath(); ctx.moveTo(60 + sway, 0); ctx.lineTo(420 + sway, 0); ctx.lineTo(900 + sway, H); ctx.lineTo(380 + sway, H); ctx.fill();
        ctx.globalCompositeOperation = 'source-over';
      }
      const v = ctx.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 0.95);
      v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, night ? 'rgba(8,12,30,.55)' : 'rgba(40,30,20,.22)');
      ctx.fillStyle = v; ctx.fillRect(0, 0, W, H);
      for (const m of motes) {
        const x = (m.x + Math.sin(t * 0.3 + m.p) * 30) % W, y = (m.y - t * m.s + H * 10) % H;
        ctx.fillStyle = night ? 'rgba(190,210,255,' + (0.12 + 0.1 * Math.sin(t + m.p)) + ')' : 'rgba(255,250,230,' + (0.18 + 0.12 * Math.sin(t + m.p)) + ')';
        ctx.beginPath(); ctx.arc(x, y, m.r, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();
    }

    function speaking(who) {
      const sc = curScene();
      const ln = st.line >= 0 ? sc.lines[st.line] : null;
      return ln && ln.who === who ? ln : null;
    }

    function drawBed(c, t) {
      const x = c.x || 640, y = 470;
      const bw = 620, bh = 150;
      const breath = Math.sin(t * 1.5) * 3;
      ctx.save();
      ctx.translate(x - bw / 2, y);
      // 地上的柔和影子
      const sh = ctx.createRadialGradient(bw / 2, bh + 60, 10, bw / 2, bh + 60, bw * 0.6);
      sh.addColorStop(0, 'rgba(30,25,20,.35)'); sh.addColorStop(1, 'rgba(30,25,20,0)');
      ctx.fillStyle = sh; ctx.beginPath(); ctx.ellipse(bw / 2, bh + 60, bw * 0.62, 40, 0, 0, Math.PI * 2); ctx.fill();
      // 床腳、輪子
      ctx.fillStyle = '#8e99a1'; ctx.fillRect(22, bh + 24, 12, 66); ctx.fillRect(bw - 34, bh + 24, 12, 66);
      ctx.fillStyle = '#3d4650'; [28, bw - 28].forEach((cx) => { ctx.beginPath(); ctx.arc(cx, bh + 94, 12, 0, Math.PI * 2); ctx.fill(); });
      // 床架（金屬漸層）
      const fr = ctx.createLinearGradient(0, 40, 0, bh + 40);
      fr.addColorStop(0, '#dfe5e8'); fr.addColorStop(0.5, PAL.rail); fr.addColorStop(1, '#9aa5ac');
      ctx.fillStyle = fr; rr(ctx, -10, 46, bw + 20, bh - 10, 18); ctx.fill();
      // 床墊與床單（曲線、布紋）
      const sheet = ctx.createLinearGradient(0, 10, 0, 100);
      sheet.addColorStop(0, '#ffffff'); sheet.addColorStop(1, '#dde3e1');
      ctx.fillStyle = sheet; ctx.beginPath(); ctx.moveTo(0, 40); ctx.bezierCurveTo(bw * 0.3, 14, bw * 0.7, 18, bw, 30); ctx.lineTo(bw, 96); ctx.bezierCurveTo(bw * 0.6, 104, bw * 0.3, 102, 0, 96); ctx.closePath(); ctx.fill();
      ctx.fillStyle = fabric; ctx.fill();
      // 抬高的床頭靠背（圓角、側面陰影）
      const bk = ctx.createLinearGradient(20, -120, 190, 40);
      bk.addColorStop(0, '#f3f5f4'); bk.addColorStop(1, '#cfd8d6');
      ctx.fillStyle = bk; ctx.beginPath(); ctx.moveTo(14, 44); ctx.bezierCurveTo(30, -40, 60, -118, 96, -124); ctx.lineTo(186, -124); ctx.bezierCurveTo(196, -60, 182, 0, 172, 44); ctx.closePath(); ctx.fill();
      // 床欄（圓管＋高光）
      ctx.strokeStyle = '#b5c0c6'; ctx.lineWidth = 9; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(230, 30); ctx.bezierCurveTo(300, 8, 440, 8, 520, 26); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,.7)'; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(240, 26); ctx.bezierCurveTo(300, 6, 440, 6, 510, 22); ctx.stroke();
      // 枕頭（立體漸層）
      const pg = ctx.createRadialGradient(110, -86, 8, 125, -70, 90);
      pg.addColorStop(0, '#ffffff'); pg.addColorStop(1, '#d9e0de');
      ctx.fillStyle = pg; ctx.beginPath(); ctx.ellipse(125, -70, 80, 42, -0.35, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
      // 病人的臉（照片裁成柔邊橢圓），講話時跟著聲音動
      const face = st.imgs[c.who + '_face'];
      const sp = speaking(c.who);
      const bob = sp ? -st.amp * 7 + Math.sin(t * 2.2) * 1 : Math.sin(t * 1.5) * 1.2;
      const tilt = sp ? Math.sin(t * 2.6) * 0.04 : Math.sin(t * 0.7) * 0.015;
      const fx = x - bw / 2 + 128, fy = y - 140 + bob;
      if (face) {
        ctx.save();
        ctx.translate(fx, fy); ctx.rotate(tilt - 0.08);
        ctx.shadowColor = 'rgba(40,30,20,.35)'; ctx.shadowBlur = 14;
        ctx.beginPath(); ctx.ellipse(0, 0, 74, 92, 0, 0, Math.PI * 2); ctx.fillStyle = PAL.creamDeep; ctx.fill();
        ctx.shadowBlur = 0; ctx.clip();
        const s = 200 / face.width;
        ctx.drawImage(face, -100, -92, face.width * s, face.height * s);
        ctx.restore();
        if (sp) {
          ctx.strokeStyle = C.who(c.who).color; ctx.lineWidth = 4 + st.amp * 3; ctx.globalAlpha = 0.85;
          ctx.beginPath(); ctx.ellipse(fx, fy, 79, 97, tilt - 0.08, 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1;
        }
      }
      // 被子：會隨呼吸起伏，有針織紋與摺痕
      ctx.save(); ctx.translate(x - bw / 2, y);
      const g = ctx.createLinearGradient(0, -60, 0, 90);
      g.addColorStop(0, PAL.quilt1); g.addColorStop(1, PAL.quilt2);
      ctx.fillStyle = g; ctx.beginPath(); ctx.moveTo(150, -40 - breath); ctx.bezierCurveTo(260, -78 - breath, 430, -64 - breath * 0.6, bw + 8, -12);
      ctx.lineTo(bw + 8, 84); ctx.bezierCurveTo(400, 96, 250, 92, 118, 84); ctx.bezierCurveTo(108, 40, 120, 0, 150, -40 - breath); ctx.closePath(); ctx.fill();
      ctx.fillStyle = fabric; ctx.fill();
      // 被子翻邊
      ctx.fillStyle = 'rgba(255,255,255,.55)'; ctx.beginPath(); ctx.moveTo(148, -38 - breath); ctx.bezierCurveTo(200, -60 - breath, 240, -64 - breath, 290, -64 - breath);
      ctx.lineTo(292, -44 - breath); ctx.bezierCurveTo(240, -44 - breath, 196, -36 - breath, 156, -18 - breath); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = 'rgba(255,255,255,.22)'; ctx.lineWidth = 3;
      for (let k = 0; k < 4; k++) { ctx.beginPath(); ctx.moveTo(250 + k * 88, -52 + k * 9 - breath * 0.6); ctx.bezierCurveTo(262 + k * 90, 0, 240 + k * 92, 40, 250 + k * 95, 78); ctx.stroke(); }
      ctx.strokeStyle = 'rgba(20,40,50,.18)'; ctx.lineWidth = 2;
      for (let k = 0; k < 4; k++) { ctx.beginPath(); ctx.moveTo(258 + k * 88, -48 + k * 9 - breath * 0.6); ctx.bezierCurveTo(270 + k * 90, 4, 248 + k * 92, 44, 258 + k * 95, 80); ctx.stroke(); }
      ctx.restore();
      return { x: fx, y: fy - 100, fy: fy, head: { x: fx, y: fy - 100 } };
    }

    // 從台詞內容判斷情緒，頭上冒出小圖示
    function emoteOf(ln) {
      const t = String(ln.text);
      if (ln.act === 'wrong') return '❗';
      if (ln.act === 'ok') return '👍';
      if (/謝謝|感謝|多謝/.test(t)) return '💗';
      if (/不好意思|對不起|抱歉|歹勢/.test(t)) return '💦';
      if (/痛|不舒服|難受/.test(t)) return '😣';
      if (/發燒|好熱|燙/.test(t)) return '🌡️';
      if (/冷|發抖/.test(t)) return '🥶';
      if (/[？?]$/.test(t.trim())) return '❓';
      if (/記得|注意|一定要|千萬/.test(t)) return '💡';
      return '';
    }
    function drawEmote(head, ln, el) {
      const e = emoteOf(ln);
      if (!e || !head) return;
      const k = backOut(el * 3);
      if (k <= 0) return;
      const side = head.x < 640 ? 1 : -1;
      const x = head.x + side * 112, y = head.y + 60 + Math.sin(el * 3) * 5;
      ctx.save(); ctx.translate(x, y); ctx.scale(k, k);
      ctx.fillStyle = 'rgba(255,255,255,.95)'; ctx.shadowColor = 'rgba(31,45,61,.25)'; ctx.shadowBlur = 10;
      ctx.beginPath(); ctx.ellipse(0, 0, 34, 30, 0, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.moveTo(-side * 16, 20); ctx.lineTo(-side * 34, 36); ctx.lineTo(-side * 2, 26); ctx.fill();
      ctx.shadowBlur = 0; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.font = '34px "Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif'; ctx.fillText(e, 0, 2);
      ctx.restore();
    }

    function drawPerson(c, t, enter) {
      const im = st.imgs[c.who + '_front'];
      if (!im) return null;
      const sp = speaking(c.who);
      const act = sp ? sp.act || 'talk' : '';
      const el = sp ? lineEl() : 0;
      const fh = H * 1.32;
      const s = fh / im.height;
      const w = im.width * s;
      let x = c.x, y = 34;
      // 進場：一步一步走進來（左右擺、上下踩步）
      const e = ease(enter);
      let walkBob = 0, walkSway = 0;
      if (e < 1) {
        x = x + (c.x < 640 ? -1 : 1) * (1 - e) * 560;
        walkBob = -Math.abs(Math.sin(enter * Math.PI * 3.2)) * 16 * (1 - e);
        walkSway = Math.sin(enter * Math.PI * 3.2) * 0.035 * (1 - e);
      }
      // 身體朝向：說話的人微微傾向畫面中間（對著聽的人），聽的人微微轉向說話的人
      const ln = st.line >= 0 ? curScene().lines[st.line] : null;
      const spk = ln && st.anchors[ln.who];
      let leanT = 0;
      if (sp) leanT = (c.x < 640 ? 1 : -1) * 0.022;
      else if (spk && ln.who !== c.who) leanT = (spk.x > x ? 1 : -1) * 0.014;
      if (act === 'point') leanT *= 1.8;
      st.lean[c.who] = (st.lean[c.who] || 0) + (leanT - (st.lean[c.who] || 0)) * 0.08;
      let rot = st.lean[c.who] + walkSway;
      let sy = 1;
      // 說話：跟著聲音大小上下動、身體微微伸展
      if (sp) { y -= st.amp * 9; sy = 1 + st.amp * 0.012; }
      if (act === 'nod') y += Math.max(0, Math.sin(el * 8)) * 10 * Math.max(0, 1 - el / 2.5);
      if (act === 'ok') y -= Math.max(0, Math.sin(el * 9)) * 20 * Math.max(0, 1 - el / 0.7);
      if (act === 'wrong') { x += Math.sin(el * 34) * 4 * Math.max(0, 1 - el / 1.2); rot += Math.sin(el * 20) * 0.01 * Math.max(0, 1 - el); }
      y += Math.sin(t * 1.4 + c.x) * 1.6 + walkBob;      // 呼吸
      rot += Math.sin(t * 0.6 + c.x * 0.01) * 0.006;      // 重心輕輕移動
      const dim = ln && ln.who !== 'narrator' && !sp;
      ctx.save();
      // 腳邊柔和影子，讓人站在地上
      const pivotY = y + fh * 0.78;
      ctx.translate(x, pivotY); ctx.rotate(rot); ctx.scale(1, sy);
      if (canFilter) ctx.filter = dim ? 'brightness(0.84) saturate(0.88) contrast(0.97)' : 'brightness(1.03) saturate(1.04)';
      ctx.drawImage(im, -w / 2, -(pivotY - y), w, fh);
      ctx.restore();
      if (canFilter) ctx.filter = 'none';
      const head = { x: x, y: y + 70 };
      if (sp && act !== 'walk') {
        // 聲音波紋
        ctx.save(); ctx.strokeStyle = C.who(c.who).color; ctx.lineCap = 'round';
        for (let k = 1; k <= 3; k++) {
          const a = clamp(st.amp * 2 - (k - 1) * 0.25, 0, 1);
          if (a <= 0) continue;
          ctx.globalAlpha = a * 0.75; ctx.lineWidth = 4;
          const side = c.x < 640 ? 1 : -1;
          ctx.beginPath(); ctx.arc(x + side * 70, y + 150, 16 + k * 12, side > 0 ? -0.6 : Math.PI - 0.6, side > 0 ? 0.6 : Math.PI + 0.6); ctx.stroke();
        }
        ctx.restore();
      }
      return { x, y: y + 40, fy: y + 260, act, head };
    }

    function badge(x, y, ok, el) {
      const k = backOut(el * 2.5);
      const r = (34 + Math.sin(el * 8) * 2) * k;
      if (r <= 0) return;
      ctx.save();
      ctx.fillStyle = ok ? PAL.ok : PAL.ng;
      ctx.shadowColor = 'rgba(0,0,0,.3)'; ctx.shadowBlur = 10;
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
      ctx.shadowBlur = 0; ctx.strokeStyle = 'rgba(255,255,255,.9)'; ctx.lineWidth = 3; ctx.stroke();
      ctx.fillStyle = '#fff'; ctx.font = 'bold ' + Math.round(44 * k) + 'px ' + FONT; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(ok ? '✓' : '✗', x, y + 2);
      if (ok) {   // 做對了：灑一點小星星
        for (let i = 0; i < 8; i++) {
          const a = i / 8 * Math.PI * 2, d = 40 + el * 70;
          ctx.globalAlpha = clamp(1 - el / 1.2, 0, 1); ctx.fillStyle = i % 2 ? PAL.amber : '#ffffff';
          ctx.beginPath(); ctx.arc(x + Math.cos(a) * d, y + Math.sin(a) * d, 4, 0, Math.PI * 2); ctx.fill();
        }
      }
      ctx.restore();
    }

    // 道具卡：彈出來、輕輕漂浮；台詞講到哪個道具，那張卡就跳起來放大
    function drawProps(sc, t, pointFrom) {
      const ps = sc.props || [];
      if (!ps.length) return;
      const ln = st.line >= 0 ? sc.lines[st.line] : null;
      const n = ps.length;
      const x0 = W - 30 - n * 118;
      let hot = null;
      ps.forEach((p, k) => {
        const [emo, label] = C.PROPS[p] || ['❔', p];
        const e = backOut((t - 0.5 - k * 0.22) * 2.2);
        if (e <= 0) return;
        const said = ln && label && (String(ln.text).includes(label) || (label.length > 2 && String(ln.text).includes(label.slice(0, 2))));
        const el = lineEl();
        const jump = said ? Math.max(0, Math.sin(Math.min(el, 0.6) * Math.PI / 0.6)) * 18 : 0;
        const cx = x0 + k * 118 + 56, cy = 176 + Math.sin(t * 1.6 + k) * 4 - jump;
        const sc2 = e * (said ? 1.18 : 1) * (pointFrom ? 1 + Math.sin(t * 8) * 0.04 : 1);
        if (said) hot = { x: cx, y: cy };
        ctx.save();
        ctx.translate(cx, cy); ctx.scale(sc2, sc2); ctx.rotate(Math.sin(t * 1.2 + k * 2) * 0.03);
        const bg = ctx.createRadialGradient(-14, -18, 6, 0, 0, 54);
        bg.addColorStop(0, '#ffffff'); bg.addColorStop(1, PAL.cream);
        ctx.fillStyle = bg; ctx.shadowColor = 'rgba(31,45,61,.28)'; ctx.shadowBlur = said ? 22 : 12;
        ctx.beginPath(); ctx.arc(0, 0, 50, 0, Math.PI * 2); ctx.fill();
        ctx.shadowBlur = 0;
        ctx.strokeStyle = said ? PAL.amber : 'rgba(47,127,134,.35)'; ctx.lineWidth = said ? 5 : 2; ctx.stroke();
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.font = '50px "Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif'; ctx.fillText(emo, 0, -4);
        ctx.font = 'bold 19px ' + FONT;
        const lw = Math.max(108, ctx.measureText(label).width + 26);
        rr(ctx, -lw / 2, 52, lw, 30, 15); ctx.fillStyle = said ? PAL.amber : PAL.teal; ctx.fill();
        ctx.fillStyle = '#fff'; ctx.fillText(label, 0, 68);
        ctx.restore();
      });
      const from = pointFrom || null;
      if (from) {
        const to = hot || { x: x0 + 10, y: 176 };
        ctx.save();
        ctx.strokeStyle = 'rgba(210,154,62,.95)'; ctx.lineWidth = 6; ctx.lineCap = 'round'; ctx.setLineDash([14, 10]); ctx.lineDashOffset = -t * 40;
        ctx.beginPath(); ctx.moveTo(from.x, from.y); ctx.quadraticCurveTo((from.x + to.x) / 2, Math.min(from.y, to.y) - 90, to.x, to.y + 40); ctx.stroke();
        ctx.restore();
      }
    }

    function drawPoint(sc, t) {
      const e = backOut((t - 0.3) * 1.8);
      if (e <= 0 || !sc.point) return;
      ctx.save();
      ctx.globalAlpha = clamp(e, 0, 1);
      ctx.font = 'bold 26px ' + FONT;
      const label = '評審重點' + (sc.items && sc.items.length ? '　題號 ' + sc.items.join('、') : '');
      const tw = Math.max(ctx.measureText(sc.point).width, ctx.measureText(label).width * 0.75) + 48;
      const x = 22 - (1 - e) * 80, y = 22;
      ctx.shadowColor = 'rgba(31,45,61,.22)'; ctx.shadowBlur = 14;
      rr(ctx, x, y, tw, 92, 18);
      const g = ctx.createLinearGradient(x, y, x, y + 92); g.addColorStop(0, '#fffdf8'); g.addColorStop(1, PAL.amberSoft);
      ctx.fillStyle = g; ctx.fill(); ctx.shadowBlur = 0;
      rr(ctx, x, y, 10, 92, 5); ctx.fillStyle = PAL.amber; ctx.fill();
      // 掃過去的一道光
      const sx = x + ((t * 220) % (tw + 300)) - 150;
      const sg = ctx.createLinearGradient(sx - 60, 0, sx + 60, 0);
      sg.addColorStop(0, 'rgba(255,255,255,0)'); sg.addColorStop(0.5, 'rgba(255,255,255,.55)'); sg.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.save(); rr(ctx, x, y, tw, 92, 18); ctx.clip(); ctx.fillStyle = sg; ctx.fillRect(x, y, tw, 92); ctx.restore();
      ctx.fillStyle = '#9a6a1f'; ctx.font = 'bold 19px ' + FONT; ctx.fillText('📌 ' + label, x + 24, y + 33);
      ctx.fillStyle = PAL.ink; ctx.font = 'bold 26px ' + FONT; ctx.fillText(sc.point, x + 24, y + 72);
      ctx.restore();
    }

    function drawDialog(sc) {
      if (st.line < 0) return;
      const ln = sc.lines[st.line];
      const who = C.who(ln.who);
      const el = st.clock - st.lineT0;
      const shown = Math.ceil(String(ln.text).length * clamp(el / Math.max(0.6, st.lineDur * 0.85), 0, 1));
      const txt = String(ln.text).slice(0, shown);
      const nar = ln.who === 'narrator';
      const pop = backOut(el * 5);
      const x = 70, y = 540 + (1 - clamp(pop, 0, 1)) * 24, w = W - 140, h = 150;
      ctx.save();
      ctx.globalAlpha = clamp(el * 6, 0, 1);
      rr(ctx, x, y, w, h, 24);
      const g = ctx.createLinearGradient(0, y, 0, y + h);
      if (nar) { g.addColorStop(0, 'rgba(31,45,61,.9)'); g.addColorStop(1, 'rgba(20,30,44,.92)'); } else { g.addColorStop(0, 'rgba(255,253,248,.97)'); g.addColorStop(1, 'rgba(247,242,233,.97)'); }
      ctx.fillStyle = g; ctx.shadowColor = 'rgba(31,45,61,.3)'; ctx.shadowBlur = 18; ctx.fill();
      ctx.shadowBlur = 0;
      if (!nar) { ctx.strokeStyle = who.color; ctx.lineWidth = 3; ctx.stroke(); rr(ctx, x, y + 14, 8, h - 28, 4); ctx.fillStyle = who.color; ctx.fill(); }
      // 名牌（小頭像＋名字）
      const name = nar ? '旁白' : who.name + (who.role ? '・' + who.role : '');
      ctx.font = 'bold 24px ' + FONT;
      const face = !nar && st.imgs[ln.who + '_face'];
      const nx = x + 26 - (1 - clamp(pop, 0, 1)) * 30;
      const nw = ctx.measureText(name).width + 36 + (face ? 44 : 0);
      rr(ctx, nx, y - 24, nw, 46, 23); ctx.fillStyle = nar ? PAL.inkSoft : who.color; ctx.fill();
      if (face) {
        ctx.save(); ctx.beginPath(); ctx.arc(nx + 24, y - 1, 19, 0, Math.PI * 2); ctx.clip();
        const s = 52 / face.width; ctx.drawImage(face, nx + 24 - 26, y - 1 - 22, face.width * s, face.height * s); ctx.restore();
        ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(nx + 24, y - 1, 19, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.fillStyle = '#fff'; ctx.textBaseline = 'middle'; ctx.fillText(name, nx + 18 + (face ? 44 : 0), y + 1);
      ctx.textBaseline = 'alphabetic';
      ctx.font = (nar ? '' : 'bold ') + '34px ' + FONT;
      ctx.fillStyle = nar ? '#f7f2e9' : PAL.ink;
      wrap(ctx, txt, w - 80).slice(0, 3).forEach((s, k) => ctx.fillText(s, x + 40, y + 66 + k * 44));
      // 字打完了：右下角小三角形一閃一閃
      if (shown >= String(ln.text).length) { ctx.globalAlpha = 0.5 + 0.5 * Math.sin(st.clock * 6); ctx.fillStyle = nar ? '#f7f2e9' : who.color; ctx.beginPath(); ctx.moveTo(x + w - 46, y + h - 34); ctx.lineTo(x + w - 26, y + h - 34); ctx.lineTo(x + w - 36, y + h - 22); ctx.fill(); }
      ctx.restore();
    }

    function drawSceneCard(sc, t) {
      const a = t < 0.25 ? t / 0.25 : t > 1.15 ? Math.max(0, 1 - (t - 1.15) / 0.35) : 1;
      if (a <= 0) return;
      ctx.save();
      ctx.globalAlpha = a;
      const sl = (1 - ease(t * 3)) * 120;
      const g = ctx.createLinearGradient(0, 300, W, 410);
      g.addColorStop(0, 'rgba(31,45,61,.0)'); g.addColorStop(0.2, 'rgba(31,45,61,.78)'); g.addColorStop(0.8, 'rgba(31,45,61,.78)'); g.addColorStop(1, 'rgba(31,45,61,0)');
      ctx.fillStyle = g; ctx.fillRect(0, 300, W, 110);
      ctx.fillStyle = PAL.amber; ctx.fillRect(W / 2 - 60 - sl, 404, 120, 4);
      ctx.fillStyle = '#f3d9a6'; ctx.font = 'bold 26px ' + FONT; ctx.textAlign = 'center';
      ctx.fillText('分鏡 ' + (st.scene + 1) + '／' + unit.scenes.length, W / 2 - sl, 342);
      ctx.fillStyle = '#fff'; ctx.font = 'bold 40px ' + FONT; ctx.fillText(sc.title || '', W / 2 + sl, 392);
      ctx.restore();
    }

    // 換場：圓形光圈從中間打開
    function drawIris(t) {
      if (t >= 0.8) return;
      const r = ease(t / 0.8) * Math.hypot(W, H) * 0.6;
      ctx.save();
      ctx.fillStyle = PAL.ink;
      ctx.beginPath(); ctx.rect(0, 0, W, H); ctx.arc(W / 2, H / 2, Math.max(1, r), 0, Math.PI * 2, true); ctx.fill('evenodd');
      ctx.restore();
    }

    function drawIntro(t) {
      const g = ctx.createLinearGradient(0, 0, W, H);
      g.addColorStop(0, '#24506b'); g.addColorStop(1, '#2f7f86');
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      // 背景緩慢移動的柔和圓形
      for (let i = 0; i < 6; i++) {
        const cx = (i * 260 + t * 18 * (i % 2 ? 1 : -1)) % (W + 200), cy = 120 + (i % 3) * 230;
        const rg = ctx.createRadialGradient(cx, cy, 0, cx, cy, 160);
        rg.addColorStop(0, 'rgba(255,255,255,.10)'); rg.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.fillStyle = rg; ctx.fillRect(cx - 160, cy - 160, 320, 320);
      }
      ctx.save();
      // 出場人物頭像一個一個彈出來
      const cs = unit.cast || [];
      cs.forEach((k, i) => {
        const face = st.imgs[k + '_face'];
        const e = backOut((t - 0.5 - i * 0.18) * 2.4);
        if (!face || e <= 0) return;
        const cx = W / 2 + (i - (cs.length - 1) / 2) * 150, cy = 500 + Math.sin(t * 2 + i) * 3;
        ctx.save(); ctx.translate(cx, cy); ctx.scale(e, e);
        ctx.shadowColor = 'rgba(0,0,0,.3)'; ctx.shadowBlur = 14; ctx.fillStyle = PAL.cream; ctx.beginPath(); ctx.arc(0, 0, 64, 0, Math.PI * 2); ctx.fill(); ctx.shadowBlur = 0;
        ctx.beginPath(); ctx.arc(0, 0, 60, 0, Math.PI * 2); ctx.clip();
        const s = 160 / face.width; ctx.drawImage(face, -80, -70, face.width * s, face.height * s); ctx.restore();
        ctx.strokeStyle = C.who(k).color; ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(cx, cy, 63 * e, 0, Math.PI * 2); ctx.stroke();
        ctx.globalAlpha = clamp(e, 0, 1);
        ctx.fillStyle = '#fff'; ctx.font = 'bold 20px ' + FONT; ctx.textAlign = 'center'; ctx.fillText(C.who(k).name, cx, cy + 92);
        ctx.globalAlpha = 1;
      });
      ctx.textAlign = 'center';
      ctx.globalAlpha = ease(t * 1.5);
      ctx.fillStyle = '#f3d9a6'; ctx.font = 'bold 30px ' + FONT; ctx.fillText('單元 ' + unit.id + '　' + unit.title, W / 2, 200 - (1 - ease(t * 1.5)) * 20);
      ctx.fillStyle = '#fff'; ctx.font = 'bold 72px ' + FONT; ctx.shadowColor = 'rgba(0,0,0,.25)'; ctx.shadowBlur = 12;
      ctx.fillText(unit.story_title, W / 2, 300 + (1 - ease(t * 1.3)) * 30);
      ctx.shadowBlur = 0;
      ctx.font = '22px ' + FONT; ctx.fillStyle = 'rgba(255,255,255,.85)'; ctx.fillText('資料助秘長期照顧服務員技術士考試動漫CAI', W / 2, 360);
      ctx.restore();
    }

    function drawEnd(t) {
      ctx.save();
      ctx.globalAlpha = ease(t * 1.5);
      ctx.fillStyle = 'rgba(31,45,61,.82)'; ctx.fillRect(0, 0, W, H);
      ctx.textAlign = 'center'; ctx.fillStyle = '#f3d9a6'; ctx.font = 'bold 34px ' + FONT;
      ctx.fillText('— 完 —', W / 2, 250);
      ctx.fillStyle = '#fff'; ctx.font = 'bold 52px ' + FONT; ctx.fillText(unit.story_title, W / 2, 330);
      ctx.font = '26px ' + FONT; ctx.fillText('接下來到「④ 測驗」檢查自己學會了沒有', W / 2, 400);
      ctx.restore();
    }

    // 虛擬鏡頭：誰說話就慢慢推近誰；旁白時拉遠、緩緩平移；做錯時輕微晃動
    function camTarget(sc, t) {
      const ln = st.line >= 0 ? sc.lines[st.line] : null;
      const a = ln && st.anchors[ln.who];
      if (!ln || ln.who === 'narrator' || !a) return { x: 640 + Math.sin(t * 0.12) * 30, y: 360, z: 1.0 + Math.min(1, t / 20) * 0.03 };
      const z = ln.act === 'point' || ln.act === 'wrong' || ln.act === 'ok' ? 1.2 : 1.13;
      return { x: a.x, y: clamp(a.fy || 330, 280, 420), z };
    }

    function render(dt) {
      ctx.clearRect(0, 0, W, H);
      if (st.intro) { drawIntro(st.clock - st.introT0); return; }
      const sc = curScene();
      const t = st.clock - st.sceneT0;
      // 聲音大小（講話時跟著動）
      if (analyser && !audio.paused) {
        analyser.getByteTimeDomainData(abuf);
        let sum = 0; for (let i = 0; i < abuf.length; i++) { const v = (abuf[i] - 128) / 128; sum += v * v; }
        st.ampT = clamp(Math.sqrt(sum / abuf.length) * 5, 0, 1);
      } else if (st.line >= 0 && !audio.paused) {
        st.ampT = 0.35 + 0.35 * Math.abs(Math.sin(st.clock * 11) * Math.sin(st.clock * 3.7));
      } else st.ampT = 0;
      st.amp += (st.ampT - st.amp) * 0.35;
      // 鏡頭
      const tg = camTarget(sc, t);
      const k = 1 - Math.exp(-(dt || 0.016) * 1.8);
      const cam = st.cam;
      cam.x += (tg.x - cam.x) * k; cam.y += (tg.y - cam.y) * k; cam.z += (tg.z - cam.z) * k;
      const hw = W / 2 / cam.z, hh = H / 2 / cam.z;
      const cx = clamp(cam.x, hw, W - hw), cy = clamp(cam.y, hh, H - hh);
      const ln = st.line >= 0 ? sc.lines[st.line] : null;
      const shake = ln && ln.act === 'wrong' ? Math.max(0, 1 - lineEl() / 0.5) * 6 : 0;
      ctx.save();
      ctx.translate(W / 2 + (Math.random() - 0.5) * shake, H / 2 + (Math.random() - 0.5) * shake);
      ctx.scale(cam.z, cam.z); ctx.translate(-cx, -cy);
      drawBg(sc, t);
      const people = sc.cast.map((c) => Object.assign({}, c, { x: POS[c.at] || POS.C }));
      const bed = people.find((c) => c.at === 'bed');
      const stand = people.filter((c) => c.at !== 'bed');
      if (bed) bed.x = stand.some((c) => c.at === 'R') && !stand.some((c) => c.at === 'L') ? 560 : 700;
      const seen = {};
      for (const c of stand) { if (seen[c.at]) c.x += 230 * (c.x < 640 ? 1 : -1); seen[c.at] = 1; }
      const anchors = {};
      if (bed) anchors[bed.who] = drawBed(bed, st.clock);
      stand.sort((a, b) => Math.abs(b.x - 640) - Math.abs(a.x - 640));
      stand.forEach((c, i) => {
        const ln0 = sc.lines.findIndex((l) => l.who === c.who);
        const walks = ln0 >= 0 && sc.lines[ln0].act === 'walk';
        const enter = walks ? (st.line >= ln0 ? (st.clock - (st.line === ln0 ? st.lineT0 : st.sceneT0 - 9)) * 1.4 : 0) : (t - i * 0.15) * 1.7;
        if (walks && st.line < ln0) return;
        anchors[c.who] = drawPerson(c, st.clock, enter);
      });
      st.anchors = anchors;
      const sp = ln;
      if (sp && anchors[sp.who]) drawEmote(anchors[sp.who].head, sp, lineEl());
      if (sp && (sp.act === 'wrong' || sp.act === 'ok') && anchors[sp.who]) badge(anchors[sp.who].x + 90, anchors[sp.who].y + 60, sp.act === 'ok', lineEl());
      ctx.restore();
      drawLight(sc, t);
      // 指向道具的線要換算成畫面座標
      let pointer = null;
      if (sp && sp.act === 'point' && anchors[sp.who]) {
        const a = anchors[sp.who];
        pointer = { x: (a.x - cx) * cam.z + W / 2, y: (a.y + 120 - cy) * cam.z + H / 2 };
      }
      drawProps(sc, t, pointer);
      if (ln && ln.act === 'wrong') { const a = Math.max(0, 1 - lineEl() / 0.8) * 0.25; if (a > 0) { ctx.fillStyle = 'rgba(196,87,63,' + a + ')'; ctx.fillRect(0, 0, W, H); } }
      drawPoint(sc, t);
      drawDialog(sc);
      drawIris(t);
      if (t < 1.6) drawSceneCard(sc, t);
      if (st.ended) drawEnd(st.clock - st.endT0);
    }

    function frame(now) {
      if (st.dead) return;
      const dt = st.last ? Math.min(0.1, (now - st.last) / 1000) : 0;
      st.last = now;
      if (st.playing) step(dt);
      render(dt);
      requestAnimationFrame(frame);
    }
    ready.then(() => requestAnimationFrame(frame));

    // 聲音分析（講話時身體跟著聲音動）：只有網頁是 http(s) 時才接，file:// 的手機 App 接了會變無聲
    let analyser = null, abuf = null;
    function ensureAudioGraph() {
      if (actx || !/^https?:/.test(location.protocol)) return;
      try {
        actx = new (global.AudioContext || global.webkitAudioContext)();
        const src = actx.createMediaElementSource(audio);
        analyser = actx.createAnalyser(); analyser.fftSize = 512; abuf = new Uint8Array(analyser.fftSize);
        dest = actx.createMediaStreamDestination();
        src.connect(analyser); analyser.connect(actx.destination); src.connect(dest);
      } catch (e) { actx = null; analyser = null; }
    }

    // ------------------------------------------------------------ 控制
    const api = {
      canvas, ready,
      get scene() { return st.scene; }, get line() { return st.line; }, get playing() { return st.playing; }, get ended() { return st.ended; },
      play() {
        ensureAudioGraph();
        if (actx && actx.state === 'suspended') actx.resume().catch(() => 0);
        if (st.ended) { st.intro = false; startScene(0); }
        st.playing = true;
        if (st.line >= 0 && !st.lineDone && audio.src) audio.play().catch(() => 0);
        if (opts.onState) opts.onState(true);
      },
      pause() { st.playing = false; audio.pause(); if (opts.onState) opts.onState(false); },
      toggle() { st.playing ? api.pause() : api.play(); },
      goScene(i) { st.intro = false; startScene(i); },
      next() { if (st.intro) { st.intro = false; startScene(0); } else if (st.scene + 1 < unit.scenes.length) startScene(st.scene + 1); },
      prev() { st.intro = false; startScene(Math.max(0, st.scene - (st.line < 1 && st.scene > 0 ? 1 : 0))); },
      skipLine() { if (st.line >= 0) { st.lineDone = true; st.wait = st.clock - 1; audio.pause(); } },
      setRate(r) { st.rate = r; audio.playbackRate = r; },
      async setStyle(s) { st.style = s; await loadAll(); },
      destroy() { st.dead = true; audio.pause(); audio.src = ''; canvas.remove(); if (actx) actx.close().catch(() => 0); },

      /** 錄影：從片頭播到片尾，回傳影片 Blob（MP4 或 WebM） */
      async record(onProgress) {
        await ready;
        if (!global.MediaRecorder || !canvas.captureStream) throw new Error('這個瀏覽器不支援錄影');
        if (!actx) {
          actx = new (global.AudioContext || global.webkitAudioContext)();
          const src = actx.createMediaElementSource(audio);
          dest = actx.createMediaStreamDestination();
          src.connect(dest); src.connect(actx.destination);
        }
        await actx.resume();
        const stream = new MediaStream([...canvas.captureStream(30).getVideoTracks(), ...dest.stream.getAudioTracks()]);
        const types = ['video/mp4;codecs=avc1.42E01E,mp4a.40.2', 'video/mp4', 'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm'];
        const mime = types.find((t) => MediaRecorder.isTypeSupported(t)) || '';
        const rec = new MediaRecorder(stream, mime ? { mimeType: mime, videoBitsPerSecond: 3500000 } : undefined);
        const chunks = [];
        rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
        const stopped = new Promise((res) => (rec.onstop = res));
        const prevEnd = opts.onEnd, prevScene = opts.onScene;
        let endWait = null;
        const finished = new Promise((res) => (endWait = res));
        opts.onEnd = () => { setTimeout(endWait, 2200); };
        opts.onScene = (i, sc) => { if (onProgress) onProgress(i, unit.scenes.length); if (prevScene) prevScene(i, sc); };
        st.rate = 1; st.intro = true; st.introT0 = st.clock; st.ended = false; st.scene = 0; st.line = -1;
        rec.start(1000);
        api.play();
        api._recording = rec;
        api._cancel = endWait;
        await finished;
        rec.stop();
        await stopped;
        opts.onEnd = prevEnd; opts.onScene = prevScene;
        api._recording = null;
        api.pause();
        return new Blob(chunks, { type: (mime || 'video/webm').split(';')[0] });
      },
      cancelRecord() { if (api._cancel) api._cancel(); },
    };
    st.introT0 = 0;
    return api;
  }

  global.Anime = { create, W, H };
})(window);
