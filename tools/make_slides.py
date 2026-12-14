"""單元簡報圖片：照 tools/slides/<單元>.json 的版面畫成 assets/slides/<單元>/<頁>.webp（1280×720）。

這個專案沒有現成的簡報 PDF，簡報是自己做的：文字來自講稿檔，照片用 AI 故事影片裡實際用到的寫實畫面
（data/ai/u<單元>/，只在本機；畫好的 webp 才進 repo）。用電腦上的 Chrome／Edge 無頭模式截圖。

講稿檔格式（say 是講師配音的台詞，make_slides_voice.py 讀）：
  {"unit":"01","pages":[
    {"layout":"cover"},                                     # 封面：單元名稱、故事名稱、測驗時間（自動帶）
    {"layout":"exam","title":"…"},                          # 測驗題目：情境、任務、時間、用物（自動帶 units/NN.json 的 exam）
    {"layout":"items","title":"…","points":[{"no":"03","t":"…"}, …],"scene":3},   # 評審重點，右邊放第 3 個分鏡的畫面
    {"layout":"list","title":"…","points":["…", …],"scene":14},                   # 一般條列
  …]}
  每頁都有 "say"。scene 可省略（不放照片，文字整頁寬）；也可寫 "img":"diagram:u02_heimlich" 用教學圖。

  python tools/make_slides.py            # 全部單元
  python tools/make_slides.py 01 03      # 指定單元
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
FONT = os.path.join(HERE, "tools", "fonts", "NotoSansTC-VF.ttf").replace("\\", "/")
BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
UNITS = ["%02d" % i for i in range(8)]

CSS = """
@font-face{font-family:T;src:url('file:///%s')}
*{box-sizing:border-box;margin:0;padding:0}
body{width:1280px;height:720px;overflow:hidden;font-family:T,'Noto Sans TC','Microsoft JhengHei',sans-serif;color:#22313F;background:#FBF5EA}
.hd{height:84px;background:#2F7F86;color:#fff;display:flex;align-items:center;padding:0 44px;gap:18px}
.hd .u{background:#E0A33B;color:#22313F;font-weight:800;border-radius:10px;padding:4px 14px;font-size:24px}
.hd h1{font-size:38px;font-weight:800;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hd .t{font-size:20px;opacity:.85}
.bd{position:absolute;top:84px;left:0;right:0;bottom:44px;display:flex;gap:36px;padding:26px 40px}
.txt{flex:1;display:flex;flex-direction:column;min-width:0;overflow:hidden}
.fit{margin:auto 0}
.ph{width:600px;flex:none;border-radius:18px;overflow:hidden;box-shadow:0 8px 24px rgba(34,49,63,.25);align-self:center}
.ph img{width:100%%;display:block}
.pt{display:flex;gap:14px;align-items:flex-start;font-size:var(--fs);line-height:1.38;font-weight:500}
.no{flex:none;background:#2F7F86;color:#fff;font-weight:800;border-radius:8px;padding:0 10px;font-size:calc(var(--fs) * .8);line-height:1.7;margin-top:2px}
.dot{flex:none;width:14px;height:14px;border-radius:50%%;background:#E0A33B;margin-top:calc(var(--fs) * .5)}
.ft{position:absolute;left:0;right:0;bottom:0;height:44px;display:flex;align-items:center;justify-content:space-between;padding:0 44px;font-size:18px;color:#5B6B78;border-top:2px solid #E8DCC6}
.cover{position:absolute;inset:0}
.cover img{position:absolute;right:0;top:0;height:720px;width:760px;object-fit:cover}
.cover .fade{position:absolute;left:0;top:0;bottom:0;width:820px;background:linear-gradient(90deg,#FBF5EA 62%%,rgba(251,245,234,0))}
.cover .in{position:absolute;left:64px;top:0;bottom:0;width:700px;display:flex;flex-direction:column;justify-content:center;gap:22px}
.cover .k{font-size:26px;color:#2F7F86;font-weight:800;letter-spacing:2px}
.cover h1{font-size:64px;line-height:1.2;font-weight:900}
.cover h2{font-size:36px;font-weight:600;color:#C8553D}
.cover .m{font-size:28px;color:#5B6B78;line-height:1.6}
.ex{display:grid;grid-template-columns:130px 1fr;gap:22px 22px;font-size:var(--fs);line-height:1.45}
.ex b{background:#2F7F86;color:#fff;border-radius:8px;text-align:center;font-size:calc(var(--fs) * .85);padding:4px 0;align-self:start}
"""


def page_html(body):
    # 字太多就一級一級縮小，直到整段放得下
    fit = ("<script>document.fonts.ready.then(()=>{const t=document.querySelector('.txt'),f=document.querySelector('.fit');"
           "if(!t||!f)return;let s=parseFloat(f.style.getPropertyValue('--fs'));"
           "while(t.scrollHeight>t.clientHeight+1&&s>18){s-=1;f.style.setProperty('--fs',s+'px');}});</script>")
    return "<!doctype html><html><head><meta charset='utf-8'><style>%s</style></head><body>%s%s</body></html>" % (CSS % FONT, body, fit)


def esc(s):
    return html.escape(str(s))


def frames_for(uid):
    """每個分鏡在故事影片裡第一個用到的畫面（這些都檢查過）"""
    import ai_film as F
    _, _, shots = F.plan(uid)
    first = {}
    for s in shots:
        m = re.match(r"\d\d-s(\d+)-\d+", s["v"])
        if m and not s.get("still") and int(m.group(1)) not in first:
            first[int(m.group(1))] = s["frame"]
    return first


def img_uri(uid, p, frames):
    src = p.get("img")
    if src and src.startswith("diagram:"):
        f = os.path.join(HERE, "data", "ai", "diagrams", src[8:] + ".png")
    elif src:
        f = os.path.join(HERE, "data", "ai", "u" + uid, src + ".png")
    elif p.get("scene"):
        name = frames.get(int(p["scene"]))
        if not name:
            raise SystemExit("單元 %s 第 %s 個分鏡找不到畫面" % (uid, p["scene"]))
        f = os.path.join(HERE, "data", "ai", "u" + uid, name + ".png")
    else:
        return None
    if not os.path.isfile(f):
        raise SystemExit("找不到圖片：" + f)
    return "file:///" + f.replace("\\", "/")


def fs_for(lines):
    """字多就縮小字級，盡量一頁放得下"""
    n = sum(len(x) for x in lines) + 12 * len(lines)
    return 42 if n < 120 else 38 if n < 170 else 34 if n < 230 else 31 if n < 300 else 28 if n < 380 else 25


def render_page(unit, uid, k, n, p, frames):
    head = "<div class='hd'><span class='u'>單元 %s</span><h1>%s</h1><span class='t'>%s</span></div>" % (
        uid, esc(p.get("title", "")), esc(unit["title"]))
    foot = "<div class='ft'><span>資料助秘長期照顧服務員技術士考試動漫CAI</span><span>%d／%d</span></div>" % (k + 1, n)
    lay = p.get("layout", "items")
    uri = img_uri(uid, p, frames)
    if lay == "cover":
        ex = unit.get("exam", {})
        meta = "　".join(x for x in ["測驗時間 %s" % ex["time"] if ex.get("time") and re.search(r"\d", ex["time"]) else "",
                                      "術科編號 %s" % ex["code"] if ex.get("code") else ""] if x) or "七項術科共通的基本功"
        im = "<img src='%s'>" % uri if uri else ""
        return page_html("<div class='cover'>%s<div class='fade'></div><div class='in'><div class='k'>長期照顧服務員技術士・術科</div>"
                         "<h1>%s</h1><h2>故事：%s</h2><div class='m'>%s<br>評審項目共 %d 項</div></div></div>%s" % (
                             im, esc(unit["title"]), esc(unit.get("story_title", "")), esc(meta), len(unit.get("audit", [])), foot))
    if lay == "exam":
        ex = unit["exam"]
        rows = [("情境", ex.get("situation")), ("任務", ex.get("task")), ("時間", ex.get("time")), ("用物", ex.get("supplies"))]
        rows = [(a, b) for a, b in rows if b]
        fs = fs_for([b for _, b in rows])
        inner = "<div class='ex fit' style='--fs:%dpx'>%s</div>" % (fs, "".join("<b>%s</b><div>%s</div>" % (a, esc(b)) for a, b in rows))
    else:
        pts = p.get("points", [])
        texts = [x["t"] if isinstance(x, dict) else x for x in pts]
        fs = fs_for(texts) - (0 if not uri else 2)
        rows = []
        for x in pts:
            if isinstance(x, dict) and x.get("no"):
                rows.append("<div class='pt'><span class='no'>%s</span><span>%s</span></div>" % (esc(x["no"]), esc(x["t"])))
            else:
                rows.append("<div class='pt'><span class='dot'></span><span>%s</span></div>" % esc(x["t"] if isinstance(x, dict) else x))
        inner = "<div class='fit' style='--fs:%dpx;display:flex;flex-direction:column;gap:22px'>%s</div>" % (fs, "".join(rows))
    ph = "<div class='ph' style='width:%dpx'><img src='%s'></div>" % (600 if len(p.get('points', [])) <= 4 else 500, uri) if uri else ""
    return page_html(head + "<div class='bd'><div class='txt'>%s</div>%s</div>" % (inner, ph) + foot)


def shoot(htm, out_png):
    br = next((b for b in BROWSERS if os.path.isfile(b)), None)
    if not br:
        raise SystemExit("找不到 Chrome／Edge")
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, "p.html")
        open(f, "w", encoding="utf-8").write(htm)
        subprocess.run([br, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--force-device-scale-factor=1", "--window-size=1280,720", "--virtual-time-budget=4000",
                        "--user-data-dir=" + os.path.join(td, "u"), "--screenshot=" + out_png, "file:///" + f.replace("\\", "/")],
                       check=True, capture_output=True, timeout=120)


def build(uid):
    spec = json.load(open(os.path.join(HERE, "tools", "slides", uid + ".json"), encoding="utf-8"))
    unit = json.load(open(os.path.join(HERE, "assets", "units", uid + ".json"), encoding="utf-8"))
    frames = frames_for(uid)
    out = os.path.join(HERE, "assets", "slides", uid)
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith(".webp"):
            os.remove(os.path.join(out, f))
    pages = spec["pages"]
    with tempfile.TemporaryDirectory() as td:
        for k, p in enumerate(pages):
            png = os.path.join(td, "%02d.png" % (k + 1))
            shoot(render_page(unit, uid, k, len(pages), p, frames), png)
            Image.open(png).convert("RGB").resize((1280, 720)).save(os.path.join(out, "%02d.webp" % (k + 1)), "WEBP", quality=82)
    print("單元", uid, "簡報", len(pages), "頁")


if __name__ == "__main__":
    for u in [a for a in sys.argv[1:] if re.fullmatch(r"\d\d", a)] or UNITS:
        build(u)
