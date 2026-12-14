"""Viggle Video Remix：把參考影片片段裡的人，換成本單元既定人物（全身＋衣服，保留原背景與動作）

金鑰只放 data/viggle_key.txt 或環境變數 VIGGLE_API_KEY（不進程式碼、不進 repo）。
計價：1 積分／秒／人（1 積分 = 0.01 美元），失敗會退還。結果 24 小時後刪除，所以做好立刻下載。

  python tools/viggle.py in.mp4 cg_f out.mp4
"""
import os, sys, time, json
import requests

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://apis.viggle.ai/v1"


class NoCredit(Exception):
    pass


def key():
    k = os.environ.get("VIGGLE_API_KEY")
    if not k:
        p = os.path.join(HERE, "data", "viggle_key.txt")
        k = open(p, encoding="utf-8").read().strip() if os.path.isfile(p) else ""
    if not k:
        raise RuntimeError("沒有 Viggle 金鑰（data/viggle_key.txt）")
    return k


def char_image(who):
    for p in (os.path.join(HERE, "assets", "cast", who + "_front.png"),
              os.path.join(HERE, "data", "ai", "cast", who + ".png")):
        if os.path.isfile(p):
            return p
    raise FileNotFoundError(who)


def remix(clip, who, out, timeout=1800):
    """clip：已剪好的參考影片片段（mp4，無聲）；who：人物代號；out：輸出 mp4。已存在就跳過"""
    if os.path.isfile(out):
        return out
    H = {"Authorization": "Bearer " + key()}
    with open(clip, "rb") as v, open(char_image(who), "rb") as im:
        r = requests.post(API + "/renders", headers=H, timeout=900,
                          files={"image": (who + ".png", im, "image/png"), "motion_video": ("clip.mp4", v, "video/mp4")},
                          data={"background_mode": "original"})
    if r.status_code == 402:
        raise NoCredit("Viggle 積分不足")
    if r.status_code >= 300:
        raise RuntimeError("Viggle 送出失敗 %s %s" % (r.status_code, r.text[:300]))
    rid = r.json()["id"]
    t0 = time.time()
    while True:
        time.sleep(8)
        j = requests.get(API + "/videos/" + rid, headers=H, timeout=60).json()
        st = j.get("status")
        if st == "ready":
            break
        if st in ("failed", "cancelled"):
            raise RuntimeError("Viggle 失敗：%s" % json.dumps(j.get("error"), ensure_ascii=False))
        if time.time() - t0 > timeout:
            raise RuntimeError("Viggle 逾時 " + rid)
    url = j.get("video_url") or (API + "/renders/%s/download" % rid)
    d = requests.get(url, headers=H if url.startswith(API) else None, timeout=300)
    d.raise_for_status()
    tmp = out + ".part"
    open(tmp, "wb").write(d.content)
    os.replace(tmp, out)
    print("  Viggle 換人物 %s %.0f 秒" % (os.path.basename(out), time.time() - t0))
    return out


if __name__ == "__main__":
    remix(sys.argv[1], sys.argv[2], sys.argv[3])
