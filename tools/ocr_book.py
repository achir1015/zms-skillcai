"""把全華書（iPad 截圖 PDF，無文字層）OCR 成文字，只給撰稿參考用。

輸出到 data/book/（data/ 已在 .gitignore，書的文字絕不 commit）。
用法：.venv/Scripts/python.exe tools/ocr_book.py [單元資料夾關鍵字…]
"""
import sys, pathlib
import pymupdf
import numpy as np
from rapidocr_onnxruntime import RapidOCR

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT.parent / "全華"
OUT = ROOT / "data" / "book"


def page_lines(engine, page):
    pix = page.get_pixmap(dpi=130)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3]
    res, _ = engine(img)
    if not res:
        return []
    # 依座標排成行：先上下、同一行再左右
    boxes = sorted(((b[0][1], b[0][0], t) for b, t, s in res if s > 0.5))
    lines, cur, y0 = [], [], None
    for y, x, t in boxes:
        if y0 is not None and abs(y - y0) > 12:
            lines.append(" ".join(t for _, t in sorted(cur)))
            cur = []
        if not cur:
            y0 = y
        cur.append((x, t))
    if cur:
        lines.append(" ".join(t for _, t in sorted(cur)))
    return lines


def main():
    keys = sys.argv[1:]
    OUT.mkdir(parents=True, exist_ok=True)
    engine = RapidOCR()
    pdfs = sorted(SRC.rglob("*.pdf"))
    for pdf in pdfs:
        name = pdf.parent.name if pdf.parent != SRC else pdf.stem
        if pdf.parent == SRC and "--all" not in keys:
            continue  # 整本書預設不跑（太大），要跑加 --all
        if keys and keys != ["--all"] and not any(k in str(pdf) for k in keys):
            continue
        if "男性" in str(pdf.parent):
            continue  # 與女性資料夾的 PDF 完全相同
        dst = OUT / f"{name}.txt"
        if dst.exists():
            print("略過（已存在）", dst.name); continue
        doc = pymupdf.open(pdf)
        out = []
        for i, page in enumerate(doc):
            out.append(f"===== 第 {i + 1} 頁 =====")
            out.extend(page_lines(engine, page))
            print(name, i + 1, "/", len(doc), flush=True)
        dst.write_text("\n".join(out), encoding="utf-8")
        print("完成", dst)


if __name__ == "__main__":
    main()
