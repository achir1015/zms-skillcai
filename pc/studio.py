"""製作工作室：重畫分鏡背景（動漫分鏡裡人物、病床、道具、字幕是另外疊上去的，這裡只畫「沒有人的場景」）。

兩種畫圖引擎（都免費）：
  * comfyui：自己電腦或區網另一台有顯示卡電腦上的 ComfyUI（官方開源節點式 AI 生成引擎，https://github.com/comfy-org/comfyui），
            用它的 HTTP API（/prompt、/history、/view）送一個文字生圖工作流程。
  * horde：AI Horde 全球志工電腦的免費雲端繪圖（匿名可用，要排隊；有自己的免費金鑰會比較快）。
畫好的圖存在資料夾 scenes/，資料表 ac_scene_image 記錄哪個分鏡換了背景。
"""
import io
import json
import os
import random
import threading
import time
import urllib.parse
import urllib.request
import uuid

from .core import BizError
from .settings import data_dir

UA = "zms-skillcai/1.0"
JOBS = {}

BG_PROMPT = {
    "ward": "hospital patient room with one hospital bed, bedside cabinet, privacy curtain, window with daylight",
    "ward_night": "hospital patient room at night, hospital bed, dim warm bedside lamp, night window",
    "station": "nurses station counter with computers and charts in a hospital ward",
    "corridor": "long hospital ward corridor with handrails and room doors",
    "bathroom": "accessible hospital bathroom with grab bars, shower chair and sink",
    "sink": "clinical hand washing sink with soap dispenser and paper towels in a hospital",
    "utility": "hospital clean utility room with shelves of medical supplies and a stainless steel cart",
    "lounge": "hospital day room lounge with sofa chairs and a large window with trees",
}
PROP_EN = {
    "ice_pack": "ice pack", "towel": "towels", "basin": "wash basin", "soap": "soap", "sanitizer": "hand sanitizer",
    "gloves": "disposable gloves", "toothbrush": "toothbrush", "mouthwash": "mouthwash", "cup": "water cup",
    "lotion": "lotion bottle", "comb": "comb", "shampoo": "shampoo", "hairdryer": "hair dryer", "bedpan": "bedpan",
    "toilet_paper": "toilet paper", "screen": "privacy curtain", "clothes": "folded clothes", "blanket": "blanket",
    "pillow": "pillows", "wheelchair": "wheelchair", "walker": "walker", "slipper": "non-slip slippers",
    "ng_syringe": "feeding syringe", "formula": "nutrition formula bottle", "bowl": "bowl", "spoon": "spoon",
    "nail_clipper": "nail clipper", "bell": "nurse call button", "urine_bag": "urine bag", "cotton": "cotton balls",
    "alcohol": "alcohol bottle", "thermometer": "thermometer", "clock": "wall clock", "record": "clipboard chart",
    "trash": "medical waste bin", "bed_rail": "bed side rails", "stethoscope": "stethoscope",
}
NEG = "people, person, man, woman, face, hands, text, watermark, logo, blurry, deformed, dark, horror"


def scenes_dir():
    d = os.path.join(data_dir(), "scenes")
    os.makedirs(d, exist_ok=True)
    return d


def scene_map(db):
    """{"01/s3": "userimg/01-s3-xxxx.webp"}：動漫播放器用來替換背景"""
    try:
        rows = db.rows("SELECT lesson, scene, file FROM ac_scene_image")
        db.close()
    except Exception:
        return {}
    return {"%s/%s" % (r["lesson"], r["scene"]): "userimg/" + r["file"] for r in rows
            if os.path.isfile(os.path.join(scenes_dir(), r["file"]))}


def default_prompt(scene):
    props = [PROP_EN[p] for p in scene.get("props", []) if p in PROP_EN]
    s = "photo of an empty modern Taiwanese hospital interior, " + BG_PROMPT.get(scene.get("bg"), BG_PROMPT["ward"])
    if props:
        s += ", with " + ", ".join(props) + " placed neatly"
    return s + ", no people, clean, soft natural light, wide angle, eye level, realistic, high detail"


def _get(url, timeout=10, data=None, headers=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def comfy_info(url):
    """ComfyUI 有沒有開、有哪些模型（checkpoint）"""
    url = url.rstrip("/")
    try:
        st = json.loads(_get(url + "/system_stats", 3))
        oi = json.loads(_get(url + "/object_info/CheckpointLoaderSimple", 5))
        ck = oi["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
        dev = (st.get("devices") or [{}])[0]
        return dict(ok=True, ckpts=ck if isinstance(ck, list) else [], device=dev.get("name", ""),
                    vram=round((dev.get("vram_total") or 0) / 1073741824, 1))
    except Exception as e:
        return dict(ok=False, error=str(e)[:200], ckpts=[])


def status(a):
    p = a.pref()
    url = p.get("comfy_url") or "http://127.0.0.1:8188"
    return dict(comfy_url=url, comfy=comfy_info(url), horde=True, ckpt=p.get("comfy_ckpt") or "")


def _save(a, lesson, scene, raw, engine, prompt):
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if im.width < 1280:
        r = 1408 / im.width
        im = im.resize((1408, int(im.height * r)), Image.LANCZOS)
    name = "%s-%s-%s.webp" % (lesson, scene, uuid.uuid4().hex[:8])
    im.save(os.path.join(scenes_dir(), name), quality=84)
    old = a.db.value("SELECT file FROM ac_scene_image WHERE lesson=%s AND scene=%s", (lesson, scene))
    a.db.exec("REPLACE INTO ac_scene_image (lesson, scene, file, engine, prompt, uid) VALUES (%s,%s,%s,%s,%s,%s)",
              (lesson, scene, name, engine, prompt, a.uid))
    a.db.close()
    if old:
        try:
            os.remove(os.path.join(scenes_dir(), old))
        except OSError:
            pass
    a.log("studio_image", "%s/%s" % (lesson, scene), engine)
    return "userimg/" + name


def _comfy(job, url, ckpt, prompt, seed):
    """ComfyUI 文字生圖（官方預設工作流程的 API 格式）"""
    url = url.rstrip("/")
    xl = any(k in ckpt.lower() for k in ("xl", "flux", "sd3", "pony", "illustrious"))
    w, h = (1344, 768) if xl else (912, 512)
    graph = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 25, "cfg": 6.5, "sampler_name": "dpmpp_2m",
                                                   "scheduler": "karras", "denoise": 1, "model": ["4", 0],
                                                   "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "zms-skillcai", "images": ["8", 0]}},
    }
    cid = uuid.uuid4().hex
    r = json.loads(_get(url + "/prompt", 30, json.dumps({"prompt": graph, "client_id": cid}).encode("utf-8"),
                        {"Content-Type": "application/json"}))
    if r.get("node_errors"):
        raise BizError("ComfyUI 工作流程錯誤：%s" % json.dumps(r["node_errors"], ensure_ascii=False)[:300])
    pid = r["prompt_id"]
    t0 = time.time()
    while True:
        if job.get("cancel"):
            raise BizError("已取消")
        time.sleep(2)
        job["msg"] = "ComfyUI 繪圖中…（%d 秒）" % (time.time() - t0)
        hist = json.loads(_get(url + "/history/" + pid, 10))
        if pid in hist:
            outs = hist[pid].get("outputs", {})
            for node in outs.values():
                for im in node.get("images", []):
                    q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""),
                                                "type": im.get("type", "output")})
                    return _get(url + "/view?" + q, 60)
            raise BizError("ComfyUI 沒有輸出圖片：%s" % json.dumps(hist[pid].get("status", {}), ensure_ascii=False)[:200])
        if time.time() - t0 > 1800:
            raise BizError("ComfyUI 超過 30 分鐘沒有完成")


def _horde(job, key, prompt):
    api = "https://aihorde.net/api/v2"
    hd = {"Content-Type": "application/json", "apikey": key or "0000000000",
          "Client-Agent": "zms-skillcai:1.0:https://github.com/achir1015/zms-skillcai"}
    body = {"prompt": prompt + " ### " + NEG,
            "params": {"steps": 28, "cfg_scale": 6, "sampler_name": "k_dpmpp_2m", "karras": True,
                       "width": 768, "height": 448, "n": 1},
            "models": ["ICBINP XL"], "nsfw": False, "censor_nsfw": True, "r2": True, "shared": False}
    jid = json.loads(_get(api + "/generate/async", 60, json.dumps(body).encode("utf-8"), hd))["id"]
    t0 = time.time()
    while True:
        if job.get("cancel"):
            raise BizError("已取消")
        time.sleep(6)
        st = json.loads(_get(api + "/generate/check/" + jid, 30, headers=hd))
        job["msg"] = "AI Horde 免費雲端排隊第 %s 位，預估還要 %s 秒" % (st.get("queue_position"), st.get("wait_time"))
        if st.get("done"):
            break
        if st.get("faulted") or time.time() - t0 > 3600:
            raise BizError("AI Horde 繪圖失敗或逾時，請稍後再試")
    res = json.loads(_get(api + "/generate/status/" + jid, 30, headers=hd))["generations"][0]
    return _get(res["img"], 120)


def start(a, body):
    from . import course
    lesson, scene = body.get("lesson") or "", body.get("scene") or ""
    u = course.unit(lesson)
    sc = next((s for s in (u or {}).get("scenes", []) if s["id"] == scene), None)
    if not sc:
        raise BizError("找不到這個分鏡")
    engine = body.get("engine") or "horde"
    prompt = (body.get("prompt") or "").strip() or default_prompt(sc)
    p = a.pref()
    jid = uuid.uuid4().hex[:12]
    job = dict(id=jid, state="run", msg="準備中…", url="", lesson=lesson, scene=scene)
    JOBS[jid] = job

    def run():
        try:
            if engine == "comfyui":
                url = body.get("comfy_url") or p.get("comfy_url") or "http://127.0.0.1:8188"
                info = comfy_info(url)
                if not info["ok"]:
                    raise BizError("連不到 ComfyUI（%s）：請先開啟 ComfyUI，或改用免費雲端 AI Horde" % url)
                ckpt = body.get("ckpt") or p.get("comfy_ckpt") or (info["ckpts"][0] if info["ckpts"] else "")
                if not ckpt:
                    raise BizError("ComfyUI 裡還沒有任何模型（checkpoint），請先下載一個模型放到 models/checkpoints")
                raw = _comfy(job, url, ckpt, prompt, random.randint(1, 2 ** 31))
            else:
                raw = _horde(job, p.get("horde_key") or "", prompt)
            job["url"] = _save(a, lesson, scene, raw, engine, prompt)
            job["state"], job["msg"] = "done", "完成"
        except Exception as e:
            job["state"], job["msg"] = "error", str(e)[:300]

    threading.Thread(target=run, daemon=True).start()
    return dict(id=jid, prompt=prompt)


def job(jid):
    j = JOBS.get(jid or "")
    if not j:
        raise BizError("找不到這個工作")
    return {k: v for k, v in j.items() if k != "cancel"}


def reset(a, lesson, scene):
    f = a.db.value("SELECT file FROM ac_scene_image WHERE lesson=%s AND scene=%s", (lesson, scene))
    a.db.exec("DELETE FROM ac_scene_image WHERE lesson=%s AND scene=%s", (lesson, scene))
    if f:
        try:
            os.remove(os.path.join(scenes_dir(), f))
        except OSError:
            pass
    a.log("studio_reset", "%s/%s" % (lesson, scene))
