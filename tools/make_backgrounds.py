"""產生動漫分鏡的醫院背景圖：assets/bg/<代號>.webp

免費優先：用 AI Horde（全球志工電腦的免費 AI 繪圖網路，匿名金鑰，不在這台筆電跑 GPU）。
也可以改用自己電腦的 ComfyUI（程式內「製作工作室」可以接 ComfyUI 重畫）。
用法：python tools/make_backgrounds.py [代號 ...]   （已存在的略過；加 --force 重畫）
"""
import base64
import io
import json
import os
import sys
import time
import urllib.request

from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets", "bg")
API = "https://aihorde.net/api/v2"
HEAD = {"Content-Type": "application/json", "apikey": "0000000000", "User-Agent": "zms-skillcai/1.0",
        "Client-Agent": "zms-skillcai:1.0:https://github.com/achir1015/zms-skillcai"}
COMMON = ("photo of an empty modern Taiwanese hospital interior, no people, clean, soft natural light, "
          "wide angle, eye level, realistic, high detail, ")
NEG = "people, person, man, woman, face, text, watermark, logo, cartoon, anime, illustration, blurry, deformed, dark, horror"
BGS = {
    "ward": "patient room with one hospital bed with white sheets and blue blanket, bedside cabinet, privacy curtain, window with daylight, light green walls",
    "ward_night": "patient room at night, hospital bed, dim warm bedside lamp, window with night city, calm blue tones",
    "station": "nurses station counter with computers and charts, hospital ward hallway behind, bright",
    "corridor": "long hospital ward corridor with handrails, room doors, clean floor, bright",
    "bathroom": "accessible hospital bathroom with grab bars, shower chair, sink, white tiles",
    "sink": "clinical hand washing sink with soap dispenser and paper towels, hand hygiene poster, hospital",
    "utility": "hospital clean utility room with shelves of supplies, stainless steel cart, cabinets",
    "lounge": "hospital day room lounge with sofa chairs and large window with green trees view, warm daylight",
}


def call(path, body=None):
    for k in range(8):
        try:
            req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None,
                                         headers=HEAD, method="POST" if body else "GET")
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            if e.code in (429, 500, 502, 503) and k < 7:
                time.sleep(5 * (k + 1))
                continue
            raise RuntimeError("%s %s" % (e.code, msg))
        except Exception:
            if k < 7:
                time.sleep(5 * (k + 1))
                continue
            raise


def gen(key, prompt, model="ICBINP XL"):
    body = {"prompt": COMMON + prompt + " ### " + NEG,
            "params": {"steps": 28, "cfg_scale": 6, "sampler_name": "k_dpmpp_2m", "karras": True,
                       "width": 768, "height": 448, "n": 1, "post_processing": ["RealESRGAN_x2plus"]},
            "models": [model], "nsfw": False, "censor_nsfw": True, "r2": True, "shared": False}
    try:
        jid = call("/generate/async", body)["id"]
    except RuntimeError as e:
        if "post" in str(e).lower() or "kudos" in str(e).lower():
            body["params"].pop("post_processing")
            jid = call("/generate/async", body)["id"]
        else:
            raise
    t0 = time.time()
    while True:
        time.sleep(8)
        st = call("/generate/check/" + jid)
        print("  %s 排隊 %s、預估 %s 秒" % (key, st.get("queue_position"), st.get("wait_time")), flush=True)
        if st.get("done"):
            break
        if st.get("faulted") or time.time() - t0 > 3600:
            raise RuntimeError("失敗或逾時")
    res = call("/generate/status/" + jid)["generations"][0]
    data = urllib.request.urlopen(urllib.request.Request(res["img"], headers={"User-Agent": "zms-skillcai"}), timeout=120).read()
    im = Image.open(io.BytesIO(data)).convert("RGB")
    if im.width < 1280:
        im = im.resize((1408, 768), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
    im.save(os.path.join(OUT, key + ".webp"), quality=82)
    print("完成", key, im.size, flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    keys = [a for a in sys.argv[1:] if not a.startswith("--")] or list(BGS)
    for k in keys:
        if os.path.exists(os.path.join(OUT, k + ".webp")) and "--force" not in sys.argv:
            continue
        for attempt in range(3):
            try:
                gen(k, BGS[k])
                break
            except Exception as e:
                print("錯誤", k, e, flush=True)
                time.sleep(20)


if __name__ == "__main__":
    main()
