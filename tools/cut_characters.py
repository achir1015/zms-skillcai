"""從使用者提供的「人物設定分鏡圖」切出 8 位角色：正面全身、側面全身、臉部特寫（去背 PNG）。
用法：python tools/cut_characters.py [來源圖]   → assets/cast/<代號>_front.png、_side.png、_face.png
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "人物設定分鏡圖.jpeg")
OUT = os.path.join(HERE, "assets", "cast")
# 分鏡圖上 4×2 格的順序
ORDER = ["nurse_f", "nurse_m", "cg_m", "patient_f", "patient_m", "cg_f", "family_f", "family_m"]


def deshadow(reg, m, y, h):
    """腳下地板陰影去掉（GrabCut 只做下方 20%），再把緊貼腳的白鞋補回來。畫面另外畫柔和的影子。"""
    y0 = y + int(h * 0.80)
    sub = reg[y0:y + h + 1].astype(np.uint8)
    mm = m[y0:y + h + 1]
    px = sub.astype(np.int16)
    chroma = px.max(axis=2) - px.min(axis=2)
    bright = px.mean(axis=2)
    gc = np.where(mm > 0, cv2.GC_PR_FGD, cv2.GC_BGD).astype(np.uint8)
    gc[(mm > 0) & (chroma < 10) & (bright > 175) & (bright < 236)] = cv2.GC_PR_BGD
    gc[(mm > 0) & ((chroma > 25) | (bright < 120))] = cv2.GC_FGD
    bgm, fgm = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(cv2.cvtColor(sub, cv2.COLOR_RGB2BGR), gc, None, bgm, fgm, 4, cv2.GC_INIT_WITH_MASK)
    core = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 1, 0).astype(np.uint8) & mm
    core = cv2.morphologyEx(core, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    near = cv2.dilate(core, np.ones((25, 25), np.uint8))
    # 白鞋比背景還亮，差值門檻抓不到：用邊緣（鞋子輪廓）圍起來的區域補回來
    edges = cv2.Canny(cv2.GaussianBlur(bright.astype(np.uint8), (3, 3), 0), 18, 45)
    shut = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)) // 255
    ff = shut.copy()
    pad = np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), np.uint8)
    for sx, sy in ((0, ff.shape[0] - 1), (ff.shape[1] - 1, ff.shape[0] - 1), (0, 0), (ff.shape[1] - 1, 0)):
        if ff[sy, sx] == 0:
            cv2.floodFill(ff, pad, (sx, sy), 1)
    shoe = (shut | (1 - ff)).astype(np.uint8)
    white = (((mm > 0) | (shoe > 0)) & (bright >= 215) & (near > 0)).astype(np.uint8)
    white = cv2.morphologyEx(white, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    out = cv2.morphologyEx(core | white, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)) & (mm | white)
    m = m.copy()
    m[y0:y + h + 1] = out
    m[y0:y + h + 1] |= 0
    return m


def main():
    os.makedirs(OUT, exist_ok=True)
    im = np.array(Image.open(SRC).convert("RGB")).astype(np.int16)
    H, W = im.shape[:2]
    s = W / 2000.0
    bg = np.array([246, 245, 240])
    diff = np.abs(im - bg).sum(axis=2)
    # 格子：欄起點（以 2000 寬為準）
    cols = [28, 518, 1008, 1499]
    rows = [(160, 588), (660, 1092)]
    k = 0
    for r0, r1 in rows:
        for c in cols:
            x0, x1, y0, y1 = int((c + 8) * s), int((c + 465) * s), int(r0 * s), int(r1 * s)
            reg = im[y0:y1, x0:x1]
            d = diff[y0:y1, x0:x1]
            fg = (d > 28).astype(np.uint8)
            fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
            n, lab, st, _ = cv2.connectedComponentsWithStats(fg)
            comps = sorted([i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] > 4000], key=lambda i: st[i, cv2.CC_STAT_LEFT])
            names = ["front", "side", "face"]
            for nm, i in zip(names, comps[:3]):
                x, y, w, h = st[i, :4]
                m = (lab == i).astype(np.uint8)
                if nm != "face":
                    # 填補內部孔洞（白色衣物、鞋子）
                    m = deshadow(reg, m, y, h)
                    ff = m.copy()
                    pad = np.zeros((m.shape[0] + 2, m.shape[1] + 2), np.uint8)
                    cv2.floodFill(ff, pad, (0, 0), 1)
                    m = m | (1 - ff)
                    m = cv2.erode(m, np.ones((2, 2), np.uint8))
                    alpha = cv2.GaussianBlur(m.astype(np.float32) * 255, (3, 3), 0)
                    rgb = reg
                else:
                    alpha = (m * 255).astype(np.float32)
                    alpha[y:y + h, x:x + w] = 255   # 特寫是整張方形照片
                    rgb = reg
                rgba = np.dstack([rgb.astype(np.uint8), alpha.astype(np.uint8)])[y:y + h, x:x + w]
                Image.fromarray(rgba, "RGBA").save(os.path.join(OUT, "%s_%s.png" % (ORDER[k], nm)), optimize=True)
            print(ORDER[k], [tuple(st[i, :4]) for i in comps[:3]])
            k += 1


if __name__ == "__main__":
    main()
