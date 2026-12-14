"""把資料助秘照顧服務員學科測驗（zms-care-quiz）的內建題庫轉成本系統的學科題庫。

來源：E:\\照顧服務員學科\\zms-care-quiz\\assets\\seed\\bank.json.gz（勞動部公告學科題庫＋AI 解說）
輸出：assets/written/bank.json（線上版、手機版、電腦版共用）
用法：python tools/import_written.py [來源 bank.json.gz]
"""
import gzip, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(r"E:\照顧服務員學科\zms-care-quiz\assets\seed\bank.json.gz")
OUT = ROOT / "assets" / "written" / "bank.json"


def main():
    d = json.load(gzip.open(SRC, "rt", encoding="utf-8"))
    imgs = {str(i["id"]): "data:image/png;base64," + i["png"]["b64"] for i in d["qb_image"]}
    units = [{"code": u["code"], "name": u["name"]} for u in d["qb_unit"] if u["code"] != "99"]
    qs = []
    for q in d["qb_question"]:
        if q["deleted"] or not q["active"] or q["unit"] == "99":
            continue
        qs.append({
            "id": q["id"], "unit": q["unit"], "no": q["bank_no"], "q": q["stem"],
            "options": [q["opt1"], q["opt2"], q["opt3"], q["opt4"]],
            "answer": [int(q["answer"]) - 1], "pin": q.get("pin_last", 0),
            "explain": q.get("explain_text") or "", "years": [q["first_year"], q["last_year"]],
        })
    src = [s["title"] for s in d["qb_source"] if s["kind"] == "BANK"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"source": "資料助秘照顧服務員學科測驗內建題庫（" + "、".join(src[:3]) + "）",
                               "units": units, "images": imgs, "questions": qs}, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    print(f"{len(qs)} 題、{len(units)} 個單元、{len(imgs)} 張圖 → {OUT}  {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
