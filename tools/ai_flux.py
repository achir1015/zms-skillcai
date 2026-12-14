"""器材細節特寫：用 FLUX.1-dev（Hugging Face 免費 ZeroGPU）文字直接生圖。

這類畫面只有雙手和器材（洗頭板、污水桶、彎盆、牙齒模型），沒有人臉，
所以不需要人物參考照，也不會讓人物臉孔突然換人。FLUX 比較照文字擺位置。
"""
import os
import shutil
import time

from gradio_client import Client

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "data", "ai")
STYLE = ("Cinematic still from a high-end Chinese 3D CG animated film (donghua): semi-realistic stylized rendering, "
         "soft volumetric light, shallow depth of field, harmonious muted teal, cream and warm amber palette, "
         "clean Taiwanese hospital ward. No text, no letters, no watermark. ")
_client = None


def client():
    global _client
    if _client is None:
        tok = open(os.path.join(HERE, "data", "hf_token.txt"), encoding="utf-8").read().strip()
        _client = Client("black-forest-labs/FLUX.1-dev", token=tok, verbose=False)
    return _client


def generate(name, prompt, seed=1234, style=True):
    out = os.path.join(OUT, name + ".png")
    t = time.time()
    res = client().predict(prompt=(STYLE if style else "") + prompt, seed=seed, randomize_seed=False,
                           width=1280, height=720, guidance_scale=3.5, num_inference_steps=28, api_name="/infer")
    src = res[0] if isinstance(res, (list, tuple)) else res
    src = src.get("path") if isinstance(src, dict) else src
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if src.lower().endswith(".png"):
        shutil.copy(src, out)
    else:
        from PIL import Image
        Image.open(src).convert("RGB").save(out)
    print("ok", out, "%d 秒" % (time.time() - t))
    return out
