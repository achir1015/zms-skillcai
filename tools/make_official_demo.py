"""官方示範影片清單（加密）：assets/officialdemo.enc.json

影片本身不進 repo、不放 Pages／Release，只放在使用者的 Google 雲端硬碟（共用設為「知道連結的任何人可檢視」，ID 只在這份加密清單裡）。
這裡只產生「哪個單元對應哪支雲端影片、從第幾秒開始（跳過片頭）」的清單，
用密碼加密（PBKDF2-SHA256 → AES-256-GCM，和瀏覽器 Web Crypto 相容）。公開 repo 裡只有密文，密碼不寫進任何檔案。

用法（密碼從環境變數或標準輸入給，不要寫進檔案）：
  set ZMS_DEMO_PW=…  &  python tools/make_official_demo.py
"""
import base64
import getpass
import json
import os
import secrets

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "assets", "officialdemo.enc.json")
ITER = 250000
START = 9.5          # 每支官方影片前 9 秒是片頭（Logo、單一級照顧服務員、項目名稱卡淡出），9.5 秒起是應檢人進場讀試題

# 單元 → 影片（Google 雲端硬碟檔案 ID）放在 data/officialdemo_ids.json（data/ 不進 git，ID 不公開）：
#   {"01": [{"key": "01", "label": "生命徵象測量", "drive": "<檔案 ID>", "file": "01_生命徵象測量.mp4", "trimmed": true}], "06": [女性, 男性], …}
# 雲端上放的是剪掉片頭的剪輯版（trimmed: true，從 0 秒播）；start 仍是本機原始影片要跳過的秒數。
IDS = os.path.join(HERE, "data", "officialdemo_ids.json")
# Google API 金鑰（只開 Google Drive API）：放 data/drive_api_key.txt（不進 git），加密進清單；
# 有金鑰時網頁用瀏覽器自己的播放器從 Drive API 串流（手機 Safari 也能在頁面內播、可拖時間軸）
GKEY = os.path.join(HERE, "data", "drive_api_key.txt")


def main():
    pw = os.environ.get("ZMS_DEMO_PW") or getpass.getpass("官方示範影片密碼：")
    if len(pw) < 6:
        raise SystemExit("密碼至少 6 個字")
    videos = json.load(open(IDS, encoding="utf-8"))
    plain = {"v": 1, "start": START, "units": {u: [dict(v, start=START) for v in vs] for u, vs in videos.items()}}
    if os.path.isfile(GKEY):
        plain["gkey"] = open(GKEY, encoding="utf-8").read().strip()
    salt, iv = secrets.token_bytes(16), secrets.token_bytes(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(pw.encode("utf-8"))
    data = AESGCM(key).encrypt(iv, json.dumps(plain, ensure_ascii=False).encode("utf-8"), None)
    b = lambda x: base64.b64encode(x).decode()
    json.dump({"v": 1, "kdf": "PBKDF2-SHA256", "iter": ITER, "salt": b(salt), "iv": b(iv), "data": b(data),
               "units": sorted(videos)}, open(OUT, "w", encoding="utf-8"), indent=1)
    print("寫入", OUT)


if __name__ == "__main__":
    main()
