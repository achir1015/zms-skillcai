"""單元資料（assets/units/*.json，和網頁共用）：17 個照顧服務技術術科單元。

每個單元：官方評審題號（audit）、故事學習本（book）、動漫分鏡（scenes）、測驗題（quiz）。格式見 docs/內容格式.md。
"""
import json
import os

from .settings import resource_dir


def units_dir():
    for base in (os.path.join(resource_dir(), "site"), resource_dir(),
                 os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
        d = os.path.join(base, "assets", "units")
        if os.path.isfile(os.path.join(d, "index.json")):
            return d
    raise FileNotFoundError("找不到單元資料 assets/units")


_CACHE = {}


def load():
    """回傳 {"lessons": [單元目錄...依順序], "pass_rate": 0.8}（沿用 lessons 這個名稱，學習紀錄共用）"""
    if "c" not in _CACHE:
        idx = json.load(open(os.path.join(units_dir(), "index.json"), encoding="utf-8"))
        _CACHE["c"] = {"lessons": idx["units"], "pass_rate": idx.get("pass_rate", 0.8)}
    return _CACHE["c"]


def lesson(lid):
    return next((L for L in load()["lessons"] if L["id"] == lid), None)


def unit(lid):
    """完整單元內容"""
    p = os.path.join(units_dir(), "%s.json" % lid)
    return json.load(open(p, encoding="utf-8")) if os.path.isfile(p) else None


def next_lesson(lid):
    ls = load()["lessons"]
    for i, L in enumerate(ls):
        if L["id"] == lid and i + 1 < len(ls):
            return ls[i + 1]
    return None
