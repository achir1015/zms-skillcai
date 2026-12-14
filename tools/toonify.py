"""把寫實人物與背景轉成「動漫風」（色塊化＋描邊），檔名加 _toon。
用法：python tools/toonify.py   （處理 assets/cast/*.png 與 assets/bg/*.webp，已存在的略過；--force 重做）
"""
import glob
import os
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def toon_rgb(rgb, lines=True, k=14):
    img = rgb.copy()
    for _ in range(2):
        img = cv2.bilateralFilter(img, 9, 60, 9)
    # 色塊化（k-means 量化）
    Z = img.reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.0)
    _, lab, cen = cv2.kmeans(Z, k, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    q = cen.astype(np.uint8)[lab.flatten()].reshape(img.shape)
    q = cv2.addWeighted(q, 0.75, img, 0.25, 0)
    hsv = cv2.cvtColor(q, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.25, 0, 255)
    hsv[..., 2] = np.clip(hsv[..., 2] * 1.05 + 6, 0, 255)
    q = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
    if lines:
        g = cv2.bilateralFilter(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), 9, 40, 9)
        e = cv2.Canny(g, 45, 110)
        n, lab, st, _ = cv2.connectedComponentsWithStats((e > 0).astype(np.uint8), connectivity=8)
        keep = np.zeros(n, bool)
        keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 14          # 去掉小雜點（臉上皺紋、布紋）
        e = keep[lab]
        q[e] = (q[e] * 0.4).astype(np.uint8)
    return q


def main():
    force = "--force" in sys.argv
    for p in glob.glob(os.path.join(HERE, "assets", "cast", "*.png")):
        if p.endswith("_toon.png"):
            continue
        out = p[:-4] + "_toon.png"
        if os.path.exists(out) and not force:
            continue
        im = np.array(Image.open(p).convert("RGBA"))
        rgb = toon_rgb(im[..., :3], k=12)
        a = im[..., 3]
        # 外輪廓描邊
        edge = cv2.morphologyEx((a > 128).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        rgb[edge > 0] = (40, 34, 40)
        Image.fromarray(np.dstack([rgb, a]), "RGBA").save(out, optimize=True)
        print(os.path.basename(out))
    for p in glob.glob(os.path.join(HERE, "assets", "bg", "*.webp")):
        if p.endswith("_toon.webp"):
            continue
        out = p[:-5] + "_toon.webp"
        if os.path.exists(out) and not force:
            continue
        rgb = np.array(Image.open(p).convert("RGB"))
        Image.fromarray(toon_rgb(rgb, lines=False, k=18)).save(out, quality=82)
        print(os.path.basename(out))


if __name__ == "__main__":
    main()
