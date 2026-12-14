"""教學假人 → 真人（補救用）：只重畫假人頭部，衣服、器材、姿勢原樣保留

做法（參考「遮罩＋局部重繪」）：
  1. 找假人的臉（YuNet 調低門檻才抓得到），往外擴成頭部遮罩
  2. FLUX.1-Fill（Hugging Face 免費 Space）只重畫遮罩內，畫成真的長者
  3. 本機換臉把那張臉換成本單元的固定病人
抓不到假人的臉就回傳 None，交回原本的 Qwen 重畫。

  python tools/mannequin.py in.png out.png patient_f
"""
import os, sys, tempfile, shutil
import numpy as np
import cv2
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
FILL = "black-forest-labs/FLUX.1-Fill-dev"
LOOKS = {"patient_f": "a real living elderly Taiwanese grandmother about 75 years old, grey hair in a low bun, kind wrinkled face, natural skin",
         "patient_m": "a real living elderly Taiwanese grandfather about 75 years old, short grey hair, thin metal glasses, wrinkled natural skin"}


def head_mask(img):
    import faceswap as F
    h, w = img.shape[:2]
    fs = F.detect(img, 0.3)
    if not fs:
        return None
    k = max(fs, key=lambda t: np.ptp(t[1][:, 0]))[1]          # 最大的那張臉（假人通常在床上、臉朝上）
    cx, cy = k[:, 0].mean(), k[:, 1].mean()
    r = max(np.ptp(k[:, 0]), np.ptp(k[:, 1]), 20) * 2.6       # 五官範圍 → 整個頭（含頭髮、耳朵、脖子）
    m = np.zeros((h, w), np.uint8)
    cv2.ellipse(m, (int(cx), int(cy - r * 0.15)), (int(r), int(r * 1.15)), 0, 0, 360, 255, -1)
    return m


def to_real(src, out, patient, seed=7):
    from gradio_client import Client, handle_file
    import ai_keyframe as K
    import faceswap as F
    img = cv2.imdecode(np.fromfile(src, np.uint8), cv2.IMREAD_COLOR)
    m = head_mask(img)
    if m is None:
        return None
    h, w = img.shape[:2]
    tdir = tempfile.mkdtemp(prefix="zmsmq_")
    bg, layer = os.path.join(tdir, "bg.png"), os.path.join(tdir, "mask.png")
    Image.fromarray(img[:, :, ::-1]).save(bg)
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[m > 0] = (255, 255, 255, 255)                         # 塗白的地方＝要重畫
    Image.fromarray(rgba, "RGBA").save(layer)
    W, H = (1024, int(1024 * h / w) // 16 * 16) if w >= h else (int(1024 * w / h) // 16 * 16, 1024)
    c = Client(FILL, token=K.token(), verbose=False)
    res, _ = c.predict({"background": handle_file(bg), "layers": [handle_file(layer)], "composite": handle_file(bg)},
                       "Photorealistic photo. The head of the patient lying in the hospital bed is %s, eyes gently closed or calm, "
                       "real human skin with pores and wrinkles, real hair. Not a mannequin, not a doll, no plastic." % LOOKS.get(patient, LOOKS["patient_f"]),
                       seed, False, W, H, 30, 28, api_name="/infer")
    r = cv2.imdecode(np.fromfile(res, np.uint8), cv2.IMREAD_COLOR)
    r = cv2.resize(r, (w, h), interpolation=cv2.INTER_LANCZOS4)
    soft = cv2.GaussianBlur(m, (0, 0), 6)[:, :, None] / 255.0  # 只取遮罩內、邊緣柔化，其餘保持原圖
    mix = (r * soft + img * (1 - soft)).astype(np.uint8)
    fs = F.detect(mix, 0.5)
    if fs:                                                      # 臉換成本單元的固定病人
        k = min(fs, key=lambda t: np.hypot(*(t[1].mean(0) - np.argwhere(m > 0).mean(0)[::-1])))[1]
        mix = F.swap_face(mix, k, F.latent_of(patient))
    ok, buf = cv2.imencode(".png", mix)
    buf.tofile(out)
    shutil.rmtree(tdir, ignore_errors=True)
    return out


if __name__ == "__main__":
    print(to_real(sys.argv[1], sys.argv[2], sys.argv[3]) or "找不到假人的臉")
