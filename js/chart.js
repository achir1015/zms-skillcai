/* 簡單折線圖（成績進步曲線）：canvas 自己畫，不用外部函式庫，深淺色都清楚。 */
(function (global) {
  'use strict';
  global.LineChart = function (canvas, labels, series, opt = {}) {
    const dpr = global.devicePixelRatio || 1;
    const W = canvas.clientWidth || 600, H = canvas.clientHeight || 240;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const g = canvas.getContext('2d');
    g.scale(dpr, dpr);
    g.clearRect(0, 0, W, H);
    const L = 44, R = 14, T = 14, B = 30;
    const max = Math.max(10, ...series.flatMap((s) => s.data)) * 1.1;
    g.font = '12px "Microsoft JhengHei", sans-serif';
    g.strokeStyle = '#e2e8f0'; g.fillStyle = '#64748b'; g.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = T + (H - T - B) * i / 4;
      g.beginPath(); g.moveTo(L, y); g.lineTo(W - R, y); g.stroke();
      g.fillText(Math.round(max * (1 - i / 4)), 6, y + 4);
    }
    const n = labels.length;
    const X = (i) => L + (n <= 1 ? (W - L - R) / 2 : (W - L - R) * i / (n - 1));
    const step = Math.max(1, Math.ceil(n / 10));
    labels.forEach((t, i) => { if (i % step === 0) g.fillText(t, X(i) - 14, H - 10); });
    series.forEach((s) => {
      g.strokeStyle = s.color; g.fillStyle = s.color; g.lineWidth = 2.5;
      g.beginPath();
      s.data.forEach((v, i) => { const x = X(i), y = T + (H - T - B) * (1 - v / max); if (i) g.lineTo(x, y); else g.moveTo(x, y); });
      g.stroke();
      s.data.forEach((v, i) => { g.beginPath(); g.arc(X(i), T + (H - T - B) * (1 - v / max), 3, 0, 7); g.fill(); });
    });
    if (opt.empty && !n) { g.fillStyle = '#94a3b8'; g.font = '15px "Microsoft JhengHei", sans-serif'; g.fillText(opt.empty, W / 2 - 80, H / 2); }
  };
})(window);
