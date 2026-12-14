"""單元簡報的講師配音（七種語言）＋ assets/slides/<單元>.json

講稿：tools/slides/<單元>.json（台灣華語）、tools/slides/<單元>.<語言>.json（en id vi th ja ko 翻譯）
  格式 {"unit":"01","pages":[{"say":"…"}, …]}，頁數要等於 assets/slides/<單元>/ 的圖片張數。
配音：assets/voice/s/<語言>/<單元>-<頁>.mp3
  * zh、en、ja：IndexTTS-2.5（真人聲音樣本 mature_female 零樣本複製，和故事旁白同一個人）
  * id、vi、th、ko：IndexTTS 不支援 → 免費的微軟神經語音（edge-tts，需要 pip install edge-tts）
已產生且講稿沒變的頁面會略過。HF 權杖同 make_voice.py（環境變數 HF_TOKEN 或 data/hf_token.txt）。

用法：python tools/make_slides_voice.py [語言…] [單元…]      例：python tools/make_slides_voice.py zh 01 02
"""
import asyncio
import hashlib
import json
import os
import random
import re
import string
import subprocess
import sys
import tempfile
import time
import shutil
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_voice as mv  # noqa: E402

HERE = mv.HERE
SRC = os.path.join(HERE, "tools", "slides")
OUT = os.path.join(HERE, "assets", "voice", "s")
MANIFEST = os.path.join(OUT, "manifest.json")
LANGS = ["zh", "en", "id", "vi", "th", "ja", "ko"]
INDEX = {"zh": "ZH", "en": "EN", "ja": "JA"}
EDGE = {"id": "id-ID-GadisNeural", "vi": "vi-VN-HoaiMyNeural", "th": "th-TH-NiwatNeural", "ko": "ko-KR-SunHiNeural"}
SEC_PER_CHAR = {"zh": 0.42, "ja": 0.32, "en": 0.16}
VOICE = "mature_female"


def synth_index(text, lang):
    url = "https://achir1015.github.io/xiaoke-tts/voices/%s.mp3" % VOICE
    voice = {"path": url, "url": url, "orig_name": VOICE + ".mp3", "meta": {"_type": "gradio.FileData"}}
    data = ["Same as the voice reference", voice, text, INDEX[lang], None, 0.65] + [0] * 8 + ["", False, 120, 1 / 1.05] + \
        [True, 0.8, 30, 0.8, 0, 3, 10, 1500]
    session = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(11))
    body = json.dumps({"data": data, "fn_index": mv.fn_index(), "session_hash": session, "event_data": None,
                       "trigger_id": None}).encode("utf-8")
    urllib.request.urlopen(urllib.request.Request(mv.SPACE + "/gradio_api/queue/join", data=body,
                                                  headers=mv.headers({"Content-Type": "application/json"})), timeout=60).read()
    result = None
    req = urllib.request.Request(mv.SPACE + "/gradio_api/queue/data?session_hash=" + session, headers=mv.headers())
    with urllib.request.urlopen(req, timeout=400) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("data:"):
                try:
                    msg = json.loads(line[5:])
                except ValueError:
                    continue
                if msg.get("msg") == "process_completed":
                    result = msg
                    break
    if not result:
        raise RuntimeError("雲端引擎中斷連線")
    if not result.get("success"):
        raise RuntimeError(str((result.get("output") or {}).get("error") or result.get("title") or "未知錯誤"))
    out = result["output"]["data"][0]
    v = out.get("value") if isinstance(out, dict) and isinstance(out.get("value"), dict) else out
    url = v.get("url") or (mv.SPACE + "/gradio_api/file=" + v["path"])
    with urllib.request.urlopen(urllib.request.Request(url, headers=mv.headers()), timeout=120) as r:
        return r.read()


def synth_edge(text, lang, path):
    import edge_tts
    tmpdir = tempfile.mkdtemp()

    def one(t, out, tries):
        for k in range(tries):
            try:
                asyncio.run(edge_tts.Communicate(t, EDGE[lang], rate="-5%").save(out))
                if os.path.getsize(out) > 0:
                    return True
            except Exception:
                pass
            time.sleep(2 + k * 3)
        return False

    try:
        whole = os.path.join(tmpdir, "all.mp3")
        if one(text, whole, 2):
            src = ["-i", whole]
        else:
            # 微軟語音偶爾整段不回應（越南語、泰語特別常見）→ 一句一句念再接起來
            sents = [s for s in re.split(r"(?<=[.!?。！？])\s+|\s+(?=\S{0,0})(?<=[,，])", text) if s.strip()]
            if len(sents) < 2:
                sents = [s for s in re.split(r"(?<=[.!?,，。])\s+", text) if s.strip()]
            parts = []
            for n, s in enumerate(sents):
                p = os.path.join(tmpdir, "p%03d.mp3" % n)
                if not (one(s, p, 6) or one(s.rstrip(".!?,"), p, 6)):
                    raise RuntimeError("No audio：" + s[:40])
                parts.append(p)
            lst = os.path.join(tmpdir, "list.txt")
            open(lst, "w", encoding="utf-8").write("".join("file '%s'\n" % p.replace("\\", "/") for p in parts))
            src = ["-f", "concat", "-safe", "0", "-i", lst]
        subprocess.run([mv.ffmpeg(), "-y", "-loglevel", "error"] + src + ["-af", "loudnorm=I=-16",
                        "-ac", "1", "-ar", "24000", "-b:a", "40k", path], check=True)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def shrink(path):
    """外語配音手機版從線上串流、線上版有 1GB 上限 → 壓成 40kbps（中文保留 64kbps 內附在 App）"""
    tmp = path + ".tmp.mp3"
    subprocess.run([mv.ffmpeg(), "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", "24000", "-b:a", "40k", tmp], check=True)
    os.replace(tmp, path)


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def speak(text, lang):
    t = re.sub(r"\s+", " ", text).strip()
    if lang == "zh":
        t = mv.say(t)
    return t


def load(uid, lang):
    p = os.path.join(SRC, uid + (".json" if lang == "zh" else "." + lang + ".json"))
    if not os.path.isfile(p):
        return None
    return [x["say"] for x in json.load(open(p, encoding="utf-8"))["pages"]]


def build_json(uid):
    n = len([f for f in os.listdir(os.path.join(HERE, "assets", "slides", uid)) if f.endswith(".webp")])
    pages = [{} for _ in range(n)]
    for lang in LANGS:
        says = load(uid, lang)
        if not says:
            continue
        if len(says) != n:
            print("!! 頁數不符", uid, lang, len(says), "≠", n)
            continue
        for k, t in enumerate(says):
            pages[k][lang] = t
    json.dump({"unit": uid, "pages": pages}, open(os.path.join(HERE, "assets", "slides", uid + ".json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


def main():
    args = sys.argv[1:]
    langs = [a for a in args if a in LANGS] or LANGS
    units = [a for a in args if re.fullmatch(r"\d\d", a)] or ["%02d" % i for i in range(8)]
    for uid in units:
        build_json(uid)
    made = 0
    for lang in langs:
        # 每種語言一份紀錄檔，不同語言可以同時跑
        mf = MANIFEST if lang == "zh" else os.path.join(OUT, "manifest-%s.json" % lang)
        # 同一種語言想分單元同時跑：設 SLIDES_TAG，各行程寫自己的紀錄檔 manifest-<語言>-<標記>.json；讀的時候全部合併
        tag = os.environ.get("SLIDES_TAG")
        done = {}
        for f in sorted(os.listdir(OUT)):
            if f == os.path.basename(mf) or (lang != "zh" and f.startswith("manifest-%s-" % lang) and f.endswith(".json")):
                done.update(json.load(open(os.path.join(OUT, f), encoding="utf-8")))
        if tag:
            mf = os.path.join(OUT, "manifest-%s-%s.json" % (lang, tag))
            done.update(json.load(open(mf, encoding="utf-8")) if os.path.isfile(mf) else {})
        os.makedirs(os.path.join(OUT, lang), exist_ok=True)
        for uid in units:
            says = load(uid, lang)
            if not says:
                continue
            for k, text in enumerate(says):
                key = "%s/%s-%02d" % (lang, uid, k + 1)
                path = os.path.join(OUT, key + ".mp3")
                t = speak(text, lang)
                hsh = hashlib.sha1((lang + VOICE + t).encode("utf-8")).hexdigest()
                if done.get(key) == hsh and os.path.isfile(path):
                    continue
                for tries in range(6):
                    try:
                        if lang in EDGE:
                            synth_edge(t, lang, path)
                        else:
                            mv.to_mp3(synth_index(t, lang), path)
                            d = duration(path)
                            if d > max(6.0, len(t) * SEC_PER_CHAR[lang] * 1.6):       # IndexTTS 偶爾念個不停
                                os.remove(path)
                                raise RuntimeError("語音長度異常（%.1f 秒）" % d)
                            if lang != "zh":
                                shrink(path)
                        break
                    except Exception as e:
                        print("retry", key, e, flush=True)
                        if re.search(r"quota|exceeded|runs limit", str(e), re.I):
                            raise SystemExit("免費 GPU 額度用完了，請稍後再執行（已完成的會保留）")
                        time.sleep(5 + tries * 8)
                else:
                    raise SystemExit("語音產生失敗：" + key)
                done[key] = hsh
                json.dump(done, open(mf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                made += 1
                print("ok", key, os.path.getsize(path), flush=True)
    print("新產生", made, "頁配音")


if __name__ == "__main__":
    main()
