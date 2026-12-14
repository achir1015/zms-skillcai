"""批次產生寫實故事影片：一個單元做完再做下一個。

  python tools/ai_film_all.py 01 02 03 ...      # 不給單元＝01～17 全部
免費 GPU 額度用完（ai_film.py 結束碼 2）就等 30 分鐘再試，已完成的鏡頭會沿用。
每做完一個單元，就把影片複製到筆電已安裝的程式裡（有安裝才複製），重開程式就看得到。
"""
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALLED = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ZMSSkillCAI", "_internal", "site", "assets", "film")


def log(*a):
    print(time.strftime("%m-%d %H:%M"), *a, flush=True)


PREVIEW = os.path.join(os.path.dirname(HERE), "寫實影片預覽")   # E:\照顧服務員稽核項目\寫實影片預覽：做好的單元集中在這裡，方便預覽


def install(uid):
    src = os.path.join(HERE, "assets", "film")
    os.makedirs(PREVIEW, exist_ok=True)
    try:
        import json
        title = json.load(open(os.path.join(HERE, "assets", "units", uid + ".json"), encoding="utf-8")).get("title", "")
    except Exception:
        title = ""
    name = "單元%s_%s.mp4" % (uid, title) if title else "單元%s.mp4" % uid
    shutil.copy(os.path.join(src, uid + ".mp4"), os.path.join(PREVIEW, name.replace("/", "、").replace("\\", "、")))
    if os.path.isdir(os.path.dirname(INSTALLED)):
        os.makedirs(INSTALLED, exist_ok=True)
        for ext in (".mp4", ".json"):
            shutil.copy(os.path.join(src, uid + ext), INSTALLED)
    log("單元 %s 完成，已放進安裝版與預覽資料夾：%s" % (uid, name))


def main():
    """結束碼：0 完成、2 GPU 額度用完（等 30 分鐘）、3 關鍵畫面等人工檢查（先做下一個單元，之後回來）"""
    queue = [a for a in sys.argv[1:] if a.isdigit()] or ["%02d" % i for i in range(1, 18)]
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    fails = {}
    while queue:
        waiting = []
        for uid in list(queue):
            log("開始單元", uid)
            r = subprocess.run([sys.executable, os.path.join(HERE, "tools", "ai_film.py"), uid], cwd=HERE, env=env)
            if r.returncode == 0:
                queue.remove(uid)
                install(uid)
            elif r.returncode == 3:
                log("單元 %s 關鍵畫面等檢查" % uid)
                waiting.append(uid)
            elif r.returncode == 2:
                log("單元 %s 沒做完（GPU 額度用完），30 分鐘後再試" % uid)
                time.sleep(1800)
                break
            else:
                fails[uid] = fails.get(uid, 0) + 1
                log("單元 %s 失敗（結束碼 %d，第 %d 次）" % (uid, r.returncode, fails[uid]))
                if fails[uid] >= 6:
                    queue.remove(uid)
                    log("單元 %s 一直失敗，先跳過" % uid)
                time.sleep(300)
                break
        else:
            if waiting and len(waiting) == len(queue):
                time.sleep(600)                        # 全部都在等檢查
    log("全部結束")


if __name__ == "__main__":
    main()
