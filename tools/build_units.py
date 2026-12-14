"""整理 8 個術科單元內容（00 共通技術洗手＋01～07 七項術科）（assets/units/NN.json）→ 檢查並產生 assets/units/index.json。

  * 評審項目（audit）直接寫在各單元 JSON（依全華書中的評審表與關鍵性扣分，以自己的話整理）
  * 測驗題的題號統一成 items 陣列（寫作時有 item、items、also、逗號分隔幾種寫法）
  * 檢查：每個題號都有故事章節、分鏡、測驗題涵蓋；代號都合法；台詞長度
  * 每句台詞給一個語音檔代號 v（<單元>-<分鏡>-<第幾句>），內容改了代號不變，語音檔用雜湊判斷要不要重錄
用法：python tools/build_units.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNITS = os.path.join(HERE, "assets", "units")
DATA_JS = ""  # 本系統不用外部稽核表

WHO = {"narrator", "nurse_f", "nurse_m", "cg_m", "cg_f", "patient_f", "patient_m", "family_f", "family_m"}
BG = {"ward", "ward_night", "station", "corridor", "bathroom", "sink", "utility", "lounge"}
AT = {"L", "C", "R", "bed"}
PROPS = set("""ice_pack towel basin water soap body_soap sanitizer gloves mask apron toothbrush mouthwash cup straw swab lotion comb
shampoo hairdryer bedpan toilet_paper screen clothes blanket pillow wheelchair walker gait_belt slipper ng_syringe formula
bowl spoon bib nail_clipper nail_file restraint bell catheter urine_bag cotton alcohol thermometer clock record id_band
trash bed_rail stethoscope oil""".split())


def audit_table():
    if not DATA_JS or not os.path.isfile(DATA_JS):
        return None
    s = open(DATA_JS, encoding="utf-8").read()
    s = s[s.index("{"):s.rindex("}") + 1]
    d = json.loads(s)
    return {u["no"]: u for u in d["units"]}


def norm_items(q):
    out = []
    for k in ("item", "items", "also"):
        v = q.get(k)
        if v is None:
            continue
        if isinstance(v, str):
            v = re.split(r"[,，、\s]+", v)
        out += [str(x).strip().zfill(2) for x in v if str(x).strip()]
    seen = []
    for x in out:
        if x not in seen:
            seen.append(x)
    return seen


def main():
    table = audit_table()
    old_index = {}
    ip = os.path.join(UNITS, "index.json")
    if os.path.isfile(ip):
        old_index = {u["id"]: u for u in json.load(open(ip, encoding="utf-8"))["units"]}
    index, problems, n_lines = [], [], 0
    for n in range(0, 8):
        uid = "%02d" % n
        p = os.path.join(UNITS, uid + ".json")
        if not os.path.isfile(p):
            problems.append(uid + "：缺檔（尚未撰寫）")
            continue
        u = json.load(open(p, encoding="utf-8-sig"))
        if table:
            t = table[uid]
            u["title"] = t["title"]
            u["audit"] = [{k: it[k] for k in ("no", "text", "sub") if k in it} for it in t["items"]]
        nos = [a["no"] for a in u.get("audit", [])]
        # 測驗題號
        for q in u["quiz"]:
            q["items"] = norm_items(q)
            q.pop("item", None)
            q.pop("also", None)
            if q["type"] not in ("single", "multi") or len(q["options"]) != 4:
                problems.append("%s 測驗題型或選項數不對：%s" % (uid, q["q"][:20]))
            if not q["answer"] or any(not 0 <= a < 4 for a in q["answer"]):
                problems.append("%s 答案索引不對：%s" % (uid, q["q"][:20]))
            if q["type"] == "single" and len(q["answer"]) != 1:
                problems.append("%s 單選題有多個答案：%s" % (uid, q["q"][:20]))
        # 分鏡
        for si, sc in enumerate(u["scenes"]):
            sc["id"] = "s%d" % (si + 1)
            if sc["bg"] not in BG:
                problems.append("%s %s 背景代號 %s" % (uid, sc["id"], sc["bg"]))
            for c in sc["cast"]:
                if c["who"] not in WHO or c.get("at") not in AT:
                    problems.append("%s %s 角色或位置 %s" % (uid, sc["id"], c))
            for pr in sc.get("props", []):
                if pr not in PROPS:
                    problems.append("%s %s 道具 %s" % (uid, sc["id"], pr))
            sc["items"] = [str(x).zfill(2) for x in sc.get("items", [])]
            for li, ln in enumerate(sc["lines"]):
                if ln["who"] not in WHO:
                    problems.append("%s %s 說話者 %s" % (uid, sc["id"], ln["who"]))
                ln["v"] = "%s-%s-%d" % (uid, sc["id"], li + 1)
                n_lines += 1
                if len(ln["text"]) > 48:
                    problems.append("%s %s 台詞太長：%s" % (uid, sc["id"], ln["text"]))
        for ch in u["book"]:
            ch["items"] = [str(x).zfill(2) for x in ch.get("items", [])]
        # 涵蓋
        for no in nos:
            for part, key in (("book", "故事章節"), ("scenes", "分鏡"), ("quiz", "測驗")):
                if not any(no in x.get("items", []) for x in u[part]):
                    problems.append("%s 題號 %s 沒有%s涵蓋" % (uid, no, key))
        json.dump(u, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        cover = (old_index.get(uid) or {}).get("cover") or ""
        index.append(dict(id=uid, title=u["title"], story_title=u["story_title"], summary=u["summary"], cast=u["cast"],
                          chapters=len(u["book"]), scenes=len(u["scenes"]), quiz=len(u["quiz"]), items=len(nos),
                          lines=sum(len(s["lines"]) for s in u["scenes"]), cover=cover, exam=u.get("exam") or {}))
    json.dump({"units": index, "pass_rate": 0.8}, open(ip, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("單元 %d 個、台詞 %d 句" % (len(index), n_lines))
    for x in problems:
        print("！", x)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
