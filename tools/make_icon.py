"""產生程式圖示（網址列小圖示、建立捷徑、安裝檔、手機主畫面都用這一組）：

* icons/icon-512.png、icon-192.png、maskable-512.png、apple-touch-icon.png、favicon-32.png
* favicon.ico（網頁）、packaging/icon.ico（Windows 執行檔與捷徑，含 16～256）

深藍到紫色圓角方塊（和稽核動漫的青綠色區分）；中間是技術士證書（紅色「合格」印章），左上「動漫」場記板、右上紅色醫療十字，
右下角金色圓形徽章「CAI」，上方小字「照服技術士」，左下角「資料助秘」標籤。字型 tools/fonts/NotoSansTC-VF.ttf（思源黑體，OFL）。
用法：python tools/make_icon.py
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def font(size, weight="Black"):
    for p in (os.path.join(HERE, "tools", "fonts", "NotoSansTC-VF.ttf"), r"C:\Windows\Fonts\msjhbd.ttc"):
        try:
            f = ImageFont.truetype(p, size)
            try:
                f.set_variation_by_name(weight)
            except Exception:
                pass
            return f
        except Exception:
            continue
    return ImageFont.load_default()


def keycap(img, x, y, w, ch, size, top=(255, 255, 255), side=(150, 165, 190), ink=(22, 70, 140)):
    """立體鍵帽：底部側面（厚度）＋頂面漸層＋文字。"""
    depth = int(w * 0.13)
    r = int(w * 0.2)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x + 10, y + depth + 24, x + w + 10, y + w + depth + 24], radius=r, fill=(0, 0, 0, 130))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x, y + depth, x + w, y + w + depth], radius=r, fill=side + (255,))
    face = Image.new("RGBA", (w, w))
    fd = ImageDraw.Draw(face)
    for yy in range(w):
        fd.line([(0, yy), (w, yy)], fill=lerp(top, lerp(top, (205, 214, 228), 0.9), yy / w) + (255,))
    m = Image.new("L", (w, w), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, w - 1], radius=r, fill=255)
    img.paste(face, (x, y), m)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x + 6, y + 6, x + w - 6, y + w * 0.45], radius=r - 6, outline=(255, 255, 255, 120), width=4)
    d.text((x + w / 2, y + w / 2 + 4), ch, font=font(size), fill=ink + (255,), anchor="mm")


def draw(size_px=S, maskable=False, tag=True):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        gd.line([(0, y), (S, y)], fill=lerp((24, 60, 140), (110, 50, 160), y / S) + (255,))
    mask = Image.new("L", (S, S), 0)
    if maskable:
        ImageDraw.Draw(mask).rectangle([0, 0, S, S], fill=255)
    else:
        ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=255)
    img.paste(grad, (0, 0), mask)
    gloss = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).ellipse([-200, -560, S + 200, 380], fill=(255, 255, 255, 30))
    img = Image.alpha_composite(img, Image.composite(gloss, Image.new("RGBA", (S, S)), mask))
    k = 0.8 if maskable else 1.0

    def T(v):
        return int(S / 2 + (v - S / 2) * k)
    # 技術士證書＋動漫場記板＋醫療十字
    def shadow(box, rad, blur=20, off=(12, 26), alpha=140):
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([box[0] + off[0], box[1] + off[1], box[2] + off[0], box[3] + off[1]], radius=rad, fill=(0, 0, 0, alpha))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    # 技術士證書（米白證書＋金框＋「技術士」＋紅色印章＋綬帶）
    cb = (T(270), T(270), T(760), T(800))
    shadow(cb, int(36 * k))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(cb, radius=int(36 * k), fill=(255, 250, 235, 255), outline=(201, 150, 40, 255), width=int(14 * k))
    d.rounded_rectangle([cb[0] + int(30 * k), cb[1] + int(30 * k), cb[2] - int(30 * k), cb[3] - int(30 * k)], radius=int(20 * k), outline=(214, 175, 90, 255), width=int(5 * k))
    d.text((T(545), T(455)), "技術士", font=font(int(100 * k)), fill=(120, 40, 20, 255), anchor="mm")
    for i in range(3):
        y = T(545) + int(i * 52 * k)
        d.rounded_rectangle([T(340), y - int(9 * k), T(690) - int((i % 2) * 90 * k), y + int(9 * k)], radius=int(9 * k), fill=(214, 200, 170, 255))
    sx, sy, sr = T(470), T(700), int(62 * k)                                                     # 紅色印章
    d.rounded_rectangle([sx - sr, sy - sr, sx + sr, sy + sr], radius=int(14 * k), fill=(200, 30, 40, 235))
    d.text((sx, sy + int(2 * k)), "合格", font=font(int(50 * k)), fill=(255, 245, 235, 255), anchor="mm")
    # 動漫場記板（左上）
    cx0, cy0, cw, ch = T(130), T(180), int(300 * k), int(210 * k)
    shadow((cx0, cy0, cx0 + cw, cy0 + ch), int(24 * k), 16, (10, 18), 130)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([cx0, cy0 + int(60 * k), cx0 + cw, cy0 + ch], radius=int(22 * k), fill=(30, 41, 59, 255))
    d.text((cx0 + cw / 2, cy0 + int(140 * k)), "動漫", font=font(int(92 * k)), fill=(255, 255, 255, 255), anchor="mm")
    top = Image.new("RGBA", img.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(top)
    td.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + int(58 * k)], radius=int(12 * k), fill=(30, 41, 59, 255))
    for j in range(5):
        xx = cx0 + int((20 + j * 60) * k)
        td.polygon([(xx, cy0 + 4 * k), (xx + 30 * k, cy0 + 4 * k), (xx + 10 * k, cy0 + 54 * k), (xx - 20 * k, cy0 + 54 * k)], fill=(255, 255, 255, 255))
    img.alpha_composite(top.rotate(-12, center=(cx0, cy0 + 60 * k), resample=Image.BICUBIC))
    d = ImageDraw.Draw(img)
    # 醫療十字（右上）
    mx, my, mr = T(800), T(260), int(95 * k)
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(255, 255, 255, 255), outline=(220, 38, 38, 255), width=int(10 * k))
    a1, a2 = int(22 * k), int(60 * k)
    d.rectangle([mx - a1, my - a2, mx + a1, my + a2], fill=(220, 38, 38, 255))
    d.rectangle([mx - a2, my - a1, mx + a2, my + a1], fill=(220, 38, 38, 255))
    # CAI 徽章
    cx, cy, r = T(770), T(730), int(140 * k)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - r + 8, cy - r + 18, cx + r + 8, cy + r + 18], fill=(0, 0, 0, 120))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 180, 40, 255), outline=(255, 255, 255, 255), width=int(14 * k))
    d.text((cx, cy + int(4 * k)), "CAI", font=font(int(112 * k)), fill=(124, 45, 18, 255), anchor="mm")
    if not maskable:
        d.text((S / 2, 118), "照服技術士", font=font(80, "Bold"), fill=(255, 255, 255, 235), anchor="mm")
    if tag:
        d.rounded_rectangle([T(90), T(836), T(460), T(944)], radius=int(40 * k), fill=(255, 255, 255, 240))
        d.text((T(275), T(890)), "資料助秘", font=font(int(82 * k)), fill=(22, 70, 140, 255), anchor="mm")
    return img.resize((size_px, size_px), Image.LANCZOS)


def main():
    icons = os.path.join(HERE, "icons")
    os.makedirs(icons, exist_ok=True)
    os.makedirs(os.path.join(HERE, "packaging"), exist_ok=True)
    big = draw(1024)
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(icons, "icon-512.png"))
    big.resize((192, 192), Image.LANCZOS).save(os.path.join(icons, "icon-192.png"))
    draw(512, maskable=True).save(os.path.join(icons, "maskable-512.png"))
    a = Image.new("RGBA", (180, 180), (22, 70, 140, 255))
    a.alpha_composite(big.resize((180, 180), Image.LANCZOS))
    a.convert("RGB").save(os.path.join(icons, "apple-touch-icon.png"))
    small = draw(1024, tag=False)                 # 小尺寸不放「資料助秘」字（太小看不清）
    small.resize((32, 32), Image.LANCZOS).save(os.path.join(icons, "favicon-32.png"))
    ico_big = [big.resize((s, s), Image.LANCZOS) for s in (256, 128, 64, 48)]
    ico_small = [small.resize((s, s), Image.LANCZOS) for s in (32, 24, 16)]
    ico_big[0].save(os.path.join(HERE, "packaging", "icon.ico"), sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
                    append_images=ico_big[1:] + ico_small)
    small.resize((48, 48), Image.LANCZOS).save(os.path.join(HERE, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
    print("完成")


if __name__ == "__main__":
    main()
