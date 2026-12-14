"""預覽參考影片特寫的裁切結果：剪出片段後抽 4 格拼成一張圖，確認畫面（不露臉、沒有原影片字幕／台標、看得清楚重點）。

  python tools/ref_preview.py 03 "檔名.mp4" 61.5 68 [x y w h]
  → data/ai/refprev/03_61.5.jpg（裁切比例 x y w h 都是 0～1，預設整個畫面）
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_film  # noqa: E402
from PIL import Image  # noqa: E402

uid, f, a, b = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
crop = [float(x) for x in sys.argv[5:9]] if len(sys.argv) >= 9 else None
out_dir = os.path.join(ai_film.HERE, "data", "ai", "refprev")
os.makedirs(out_dir, exist_ok=True)
tmp = os.path.join(out_dir, "_tmp%d.mp4" % os.getpid())
r = {"start": a, "end": b}
if crop:
    r["crop"] = crop
ai_film.ref_cut(ai_film.ref_video(uid, f), r, b - a, tmp, os.path.join(out_dir, "_tmp%d.png" % os.getpid()))
n = 4
d = ai_film.dur(tmp)
sheet = Image.new("RGB", (640 * 2, 360 * 2))
for i in range(n):
    p = os.path.join(out_dir, "_f%d_%d.png" % (os.getpid(), i))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % (d * (i + 0.5) / n), "-i", tmp, "-frames:v", "1", p], check=True)
    sheet.paste(Image.open(p).convert("RGB").resize((640, 360)), ((i % 2) * 640, (i // 2) * 360))
dst = os.path.join(out_dir, "%s_%s.jpg" % (uid, a))
sheet.save(dst, quality=85)
print("ok", dst, "長度 %.1f 秒" % d)
