"""器材位置教學圖：位置、方向、角度、高度要一字不差的特寫，用向量圖自己畫（AI 畫不準專業器材）。

  python tools/make_diagrams.py            # 全部重畫
  python tools/make_diagrams.py u02_basin  # 只畫一張

每張圖 1280×720，存到 data/ai/diagrams/<名稱>.png；分鏡表 inserts 用 {"svg": "<名稱>"} 引用，
影片裡做成「靜態圖動畫」（慢慢推近）。用電腦上的 Chrome／Edge 無頭模式把 SVG 轉成 PNG。
配色跟 AI 國漫一致：奶油底、藍綠、暖琥珀；文字用 Noto Sans TC。
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "data", "ai", "diagrams")
FONT = os.path.join(HERE, "tools", "fonts", "NotoSansTC-VF.ttf").replace("\\", "/")
BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]

BG = "#FBF5EA"; INK = "#22313F"; TEAL = "#2F7F86"; TEAL_L = "#BFE0DD"; AMBER = "#E0A33B"; RED = "#C8553D"
SKIN = "#F1CDB0"; SKIN_D = "#D9A988"; HAIR = "#B9B9B9"; STEEL = "#C9D2D8"; STEEL_D = "#8E9BA5"


def page(title, body, sub=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<defs>
 <style>@font-face{{font-family:T;src:url('file:///{FONT}')}} text{{font-family:T,'Noto Sans TC','Microsoft JhengHei',sans-serif;fill:{INK}}}
 .lab{{font-size:30px;font-weight:700}} .sm{{font-size:24px;font-weight:500}} .ttl{{font-size:38px;font-weight:800}}</style>
 <marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="{RED}"/></marker>
 <linearGradient id="steel" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#EEF3F6"/><stop offset=".55" stop-color="{STEEL}"/><stop offset="1" stop-color="{STEEL_D}"/></linearGradient>
 <pattern id="gown" width="22" height="22" patternUnits="userSpaceOnUse"><rect width="22" height="22" fill="#F7FAFC"/><circle cx="6" cy="6" r="2.4" fill="#8DB6D9"/><circle cx="17" cy="17" r="2.4" fill="#8DB6D9"/></pattern>
 <pattern id="stripe" width="18" height="18" patternUnits="userSpaceOnUse"><rect width="18" height="18" fill="#F4F8FC"/><rect width="7" height="18" fill="#7FA3CF"/></pattern>
</defs>
<rect width="1280" height="720" fill="{BG}"/>
<rect x="0" y="0" width="1280" height="76" fill="{TEAL}"/>
<text x="40" y="51" class="ttl" style="fill:#fff">{title}</text>
<text x="1240" y="49" class="sm" style="fill:#E8F4F3" text-anchor="end">{sub}</text>
{body}
</svg>"""


def label(x, y, text, tx, ty, anchor="start", cls="lab"):
    """紅色箭頭從文字指到 (x, y)"""
    return (f'<line x1="{tx}" y1="{ty}" x2="{x}" y2="{y}" stroke="{RED}" stroke-width="4" marker-end="url(#ar)"/>'
            f'<text x="{tx + (10 if anchor == "start" else -10)}" y="{ty - 10}" class="{cls}" text-anchor="{anchor}">{text}</text>')


def load_all():
    """讀 tools/diagrams/uNN.py 裡所有 uNN_ 開頭的函式"""
    import importlib
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    out = {}
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diagrams")
    for f in sorted(os.listdir(d)):
        if f.startswith("u") and f.endswith(".py"):
            m = importlib.import_module("diagrams." + f[:-3])
            out.update({k: v for k, v in vars(m).items() if k.startswith("u") and k[1:3].isdigit() and callable(v)})
    return out




def browser():
    for b in BROWSERS:
        if os.path.isfile(b):
            return b
    raise SystemExit("找不到 Chrome 或 Edge，無法把教學圖轉成 PNG")


def render(name):
    os.makedirs(OUT, exist_ok=True)
    svg = load_all()[name]()
    tmp = os.path.join(tempfile.gettempdir(), "zmsac_%s.svg" % name)
    open(tmp, "w", encoding="utf-8").write(svg)
    open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8").write(svg)
    png = os.path.join(OUT, name + ".png")
    subprocess.run([browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                    "--window-size=1280,720", "--screenshot=" + png, "file:///" + tmp.replace("\\", "/")],
                   check=True, capture_output=True, timeout=120)
    print("ok", png)
    return png


if __name__ == "__main__":
    for n in (sys.argv[1:] or list(load_all())):
        render(n)
