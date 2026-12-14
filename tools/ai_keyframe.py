"""AI 國漫關鍵畫面：用 Qwen-Image-Edit（Hugging Face 免費 ZeroGPU Space）把人物設定圖的角色畫進醫院場景。

  python tools/ai_keyframe.py 測試名稱 "英文提示" 背景代碼 角色1 [角色2 ...] [--lora Light-Migration] [--seed 1234]

輸入圖：第 1 張是場景背景（決定輸出比例 16:9），後面是角色全身立繪（透明背景先鋪白底）。
輸出：data/ai/<名稱>.png。Hugging Face 權杖只從 data/hf_token.txt 或環境變數 HF_TOKEN 讀，不寫進程式。
"""
import base64
import io
import json
import os
import sys
import time

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPACE = "prithivMLmods/Qwen-Image-Edit-2511-LoRAs-Fast"
OUT = os.path.join(HERE, "data", "ai")


def token():
    t = os.environ.get("HF_TOKEN")
    if t:
        return t.strip()
    p = os.path.join(HERE, "data", "hf_token.txt")
    return open(p, encoding="utf-8").read().strip() if os.path.isfile(p) else None


def b64(im, fmt="JPEG", maxd=1024):
    im = im.copy()
    im.thumbnail((maxd, maxd), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format=fmt, quality=92)
    return "data:image/%s;base64,%s" % ("jpeg" if fmt == "JPEG" else "png", base64.b64encode(buf.getvalue()).decode())


def on_white(path):
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB")


def bg_image(code):
    if os.path.isfile(code):                     # 直接給一張圖（例如參考影片的畫格）當第一張圖
        return Image.open(code).convert("RGB")
    for p in (os.path.join(HERE, "assets", "bg", code + ".webp"), os.path.join(HERE, "assets", "bg", "ward.webp")):
        if os.path.isfile(p):
            im = Image.open(p).convert("RGB")
            w, h = im.size                      # 裁成 16:9
            nh = int(w * 9 / 16)
            if nh <= h:
                top = (h - nh) // 2
                im = im.crop((0, top, w, top + nh))
            return im
    return Image.new("RGB", (1280, 720), (220, 232, 228))


def generate(name, prompt, bg, cast, lora="Light-Migration", seed=1234, steps=8, guidance=1.0):
    from gradio_client import Client
    def ref(c):                                  # 先找 data/ai 裡轉好的國漫版角色，沒有才用原始立繪
        if c.endswith("@face"):                  # 臥床病人的大頭照（只給長相，全景不會照抄房間）
            return os.path.join(OUT, c[:-5] + "_face.png")
        if c.endswith("@bed"):                   # 臥床病人用固定的「躺在床上」參考照（依人物設定圖產生），不會多畫一個站著的
            return os.path.join(OUT, c[:-4] + "_bed.png")
        p = os.path.join(OUT, c + ".png")
        return p if os.path.isfile(p) else os.path.join(HERE, "assets", "cast", c + "_front.png")
    imgs = [b64(bg_image(bg))] + [b64(on_white(ref(c))) for c in cast]
    cl = Client(SPACE, token=token(), verbose=False)
    t0 = time.time()
    r = cl.predict(json.dumps(imgs), prompt, lora, seed, False, guidance, steps, api_name="/edit_image")
    if not isinstance(r, dict) or r.get("status") != "success":
        raise RuntimeError("產生失敗：%s" % (r if not isinstance(r, dict) else r.get("message") or r.get("status")))
    data = r["image"].split(",", 1)[1]
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, name + ".png")
    open(out, "wb").write(base64.b64decode(data))
    print("ok %s %.0f 秒 seed=%s" % (out, time.time() - t0, r.get("seed")))
    return out


if __name__ == "__main__":
    a = [x for x in sys.argv[1:]]
    lora = "Light-Migration"
    seed = 1234
    if "--lora" in a:
        i = a.index("--lora"); lora = a[i + 1]; del a[i:i + 2]
    if "--seed" in a:
        i = a.index("--seed"); seed = int(a[i + 1]); del a[i:i + 2]
    generate(a[0], a[1], a[2], a[3:], lora=lora, seed=seed)
