"""AI 國漫樣片：把一個單元的分鏡腳本做成有動作、有真人配音、有字幕的 MP4。

  python tools/ai_film.py 01            # 產生（已做好的鏡頭會沿用，額度用完下次再跑會接著做）
  python tools/ai_film.py 01 --s2v      # 說話鏡頭改用 Wan2.2-S2V 對嘴（較慢、較耗額度）

流程：
  1. 關鍵畫面（Qwen-Image-Edit，人物設定圖當參考）：每個分鏡一張全景＋每位說話者一張近景
  2. 動態（Wan2.2 圖生影片，Hugging Face 免費 ZeroGPU）：旁白用全景動作、台詞用說話者近景
  3. 合成（本機 FFmpeg）：放大到 1280×720、配上真人語音、燒入字幕（置中白字黑邊）、稽核重點、片頭片尾
輸出 assets/film/<單元>.mp4；中間檔在 data/ai/u<單元>/。權杖只讀 data/hf_token.txt 或環境變數 HF_TOKEN。
"""
import json
import zlib
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_keyframe as K  # noqa: E402

HERE = K.HERE
FONT_SRC = os.path.join(HERE, "tools", "fonts", "NotoSansTC-VF.ttf")
NAMES = {"narrator": "", "nurse_f": "林曉晴", "nurse_m": "陳宇翔", "cg_m": "王建民", "cg_f": "黃美玲",
         "patient_f": "張阿嬤", "patient_m": "李阿公", "family_f": "張雅婷", "family_m": "李俊傑"}
ACT = {"wrong": "then looks a little embarrassed", "ok": "then smiles warmly and gives a small thumbs-up",
       "nod": "and nods while speaking", "point": "and points with one hand while explaining", "walk": "while walking in"}
I2V = "Saravutw/WAN2.2_I2V_LIGHTNING_4-8step_custom"
S2V = "Wan-AI/Wan2.2-S2V"
NEG = "blurry, low quality, deformed face, extra fingers, watermark, text, bad anatomy, extra people, shaky camera, flicker"


LOOK = {   # 臥床病人在全景只靠文字，外觀要寫清楚
    "patient_f": "a frail 80-year-old Taiwanese grandmother, NOT a young woman, grey hair in a low bun, kind wrinkled face, white hospital gown with a small blue pattern, lavender knit cardigan",
    "patient_m": "a frail 80-year-old Taiwanese grandfather, NOT a young man, wrinkled face, short grey hair, thin metal glasses, blue-and-white striped pajamas",
}
RETAKE = {}
FIXES = {}    # 全景畫好後的第二次修改（名稱 → (提示, 參考圖)）
WIDE_FIX = {}  # 全景畫好後再修一次：床上病人換成正確的人、拿掉多出來穿睡衣站著的人（名稱 → 病人代號）
FLUX = {}     # 特寫插入鏡頭中要用 FLUX 畫的（名稱 → 文字）
SWAP = {}     # 參考影片換人鏡頭（名稱 → {file, t, crop, who, motion}）
REFCUT = {}   # 特寫插入鏡頭中從參考影片剪的真實片段（名稱 → {file, start, end, crop}）
DIAG = {}     # 特寫插入鏡頭中的教學圖（名稱 → tools/diagrams 的圖名）
WIDE_BED_REF = False   # 寫實版：全景也給臥床病人參考照（檢查關鍵畫面時若出現兩個病人，再改回 False）
USE_VIGGLE = bool(os.environ.get("VIGGLE_API_KEY")) or os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "viggle_key.txt"))   # 換人物鏡頭改用 Viggle（積分制，不佔 GPU 額度）
MANNEQUIN = (" The patient in image 1 is a plastic training mannequin (doll head, molded plastic hair, painted face). It MUST become the story's real living "
             "elderly patient from the reference image: real human skin with wrinkles and pores, real grey hair, natural eyes and lips. "
             "Absolutely no mannequin, no doll, no plastic, no dental model look.")
UNIT_PATIENT = []   # 本單元的病人（假人片段用）
USE_FLUX = False   # FLUX 畫專業器材（彎盆、洗頭槽）不準，改用教學圖；保留程式以後可再試   # 分鏡表 "retake": 數字 → 換一個亂數種子重畫這個分鏡


class QuotaOut(Exception):
    pass


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("FFmpeg 失敗：" + r.stderr[-800:])
    return r.stdout


def dur(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def retry(fn, what):
    for k in range(4):
        try:
            return fn()
        except Exception as e:      # 額度用完就停，其他錯誤稍等再試
            msg = str(e)
            if any(s in msg.lower() for s in ("quota", "exceeded", "runs limit", "gpu limit", "zerogpu")):
                raise QuotaOut(msg)
            print("  重試", what, msg[:200])
            time.sleep(10 + k * 15)
    raise RuntimeError("一直失敗：" + what)


def i2v(img, prompt, seconds, out):
    from gradio_client import Client, handle_file
    if os.path.isfile(out):
        return out

    def go():
        c = Client(I2V, token=K.token(), verbose=False)
        r = c.predict(handle_file(img), None, prompt, 4, NEG, max(2.0, min(5.0, seconds)), 1, 1, 42, False, 5,
                      "UniPCMultistep", 3.0, 16, False, True, api_name="/generate_video")
        shutil.copy(r[0]["video"] if isinstance(r[0], dict) else r[0], out)
    t = time.time()
    retry(go, os.path.basename(out))
    print("  動態", os.path.basename(out), "%.0f 秒" % (time.time() - t))
    return out


def s2v(img, audio, out):
    from gradio_client import Client, handle_file
    if os.path.isfile(out):
        return out

    def go():
        c = Client(S2V, token=K.token(), verbose=False)
        r = c.predict(handle_file(img), handle_file(audio), "480P", api_name="/predict")
        shutil.copy(r["video"] if isinstance(r, dict) else r, out)
    t = time.time()
    retry(go, os.path.basename(out))
    print("  對嘴", os.path.basename(out), "%.0f 秒" % (time.time() - t))
    return out


def keyframe(work, name, prompt, bg, cast):
    out = os.path.join(work, name + ".png")
    if os.path.isfile(out):
        return out
    if bg.startswith("@swap:"):                  # 先從參考影片抽出那一格（可裁切），當第一張圖
        r = SWAP[bg[6:]]
        src = os.path.join(work, "src_" + name + ".png")
        if not os.path.isfile(src):
            x, y, w, h = r.get("crop") or (0, 0, 1, 1)
            run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % float(r["t"]), "-i", ref_video(CUR_UID[0], r["file"]),
                 "-frames:v", "1", "-vf", "crop=iw*%.4f:ih*%.4f:iw*%.4f:ih*%.4f" % (w, h, x, y), src])
        bg = src
        if r.get("inpaint"):                     # 補救：Qwen 重畫後仍看得到假人 → 只局部重畫假人頭部（tools/mannequin.py）
            import mannequin
            pat = next((w for w in r.get("who", []) if w.startswith("patient")), (UNIT_PATIENT or ["patient_f"])[0])
            if retry(lambda: mannequin.to_real(src, out, pat), name):
                print("  畫面", name, "（假人局部重畫）")
                return out
    t = time.time()
    p = retry(lambda: K.generate("u_tmp_" + os.path.basename(work) + "_" + name, prompt, bg, cast, seed=__import__("zlib").crc32((name + RETAKE.get(name, "")).encode()) % 100000), name)
    shutil.move(p, out)
    print("  畫面", name, "%.0f 秒" % (time.time() - t))
    if name in FIXES:                           # 分鏡表 "fix"：畫好後再局部修改一次（例：閉上眼睛、移到地板）
        fp, frefs = FIXES[name]
        q = retry(lambda: K.generate("u_tmp_" + os.path.basename(work) + "_" + name + "_fx", fp, out, frefs,
                                     seed=__import__("zlib").crc32((name + "fx" + RETAKE.get(name, "")).encode()) % 100000), name)
        shutil.move(q, out)
        print("  畫面", name, "已二次修改")
    for w in WIDE_FIX.get(name, []):            # 第二次局部修改：只換床上的病人（編輯模型做「替換」比一次畫對準）
        fp = "Edit image 1 only slightly. Keep the room, camera angle, lighting and every standing person exactly the same. " \
             "The person lying in the hospital bed must be the person of image 2: %s, same face, same grey hair, same age%s. " \
             "If anyone else in pajamas or a hospital gown is standing or sitting in the room, remove that extra person completely and fill in the background. " \
             "Exactly one patient, lying in the bed under the blanket." % (LOOK.get(w, ""), ", same glasses" if w == "patient_m" else "")
        q = retry(lambda: K.generate("u_tmp_" + os.path.basename(work) + "_" + name + "_fix", fp, out, [w + "@face"],
                                     seed=__import__("zlib").crc32((name + "fix" + RETAKE.get(name, "")).encode()) % 100000), name)
        shutil.move(q, out)
        print("  畫面", name, "已修正床上病人")
    return out


REF_ROOT = os.environ.get("ZMS_REF_ROOT") or os.path.dirname(HERE)   # E:\\照顧服務員稽核項目（各單元參考影片資料夾的上一層）


def ref_video(uid, f):
    """單元參考影片完整路徑：資料夾名稱寫在 assets/refclips/NN.json"""
    cat = json.load(open(os.path.join(HERE, "assets", "refclips", uid + ".json"), encoding="utf-8"))
    return os.path.join(REF_ROOT, cat["folder"], f)


def ref_cut(src, r, seconds, out, png):
    """剪參考影片：從 start 起取 seconds 秒（不超過 end；不夠長時 make_segment 會放慢＋停格），裁切成 16:9、拿掉原影片聲音"""
    x, y, w, h = r.get("crop") or (0, 0, 1, 1)
    length = max(1.0, min(float(r["end"]) - float(r["start"]), seconds))
    # 原影片的台標／浮水印：先用 delogo 抹掉（座標是原畫面的比例 [x, y, w, h]），再裁切
    dl = ""
    if r.get("delogo"):                 # delogo 只吃整數像素：先量原影片大小
        import subprocess as _sp
        vw, vh = [int(v) for v in _sp.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                            "-of", "csv=p=0:s=x", src], capture_output=True, text=True).stdout.strip().split("x")[:2]]
        for b in r["delogo"]:
            bx, by = max(1, int(vw * b[0])), max(1, int(vh * b[1]))
            bw, bh = min(int(vw * b[2]), vw - bx - 1), min(int(vh * b[3]), vh - by - 1)
            dl += "delogo=x=%d:y=%d:w=%d:h=%d," % (bx, by, bw, bh)
    vf = (dl + "crop=iw*%.4f:ih*%.4f:iw*%.4f:ih*%.4f,scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1,fps=30"
          % (w, h, x, y))
    run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % float(r["start"]), "-i", src, "-t", "%.2f" % length, "-an",
         "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", out])
    run(["ffmpeg", "-v", "error", "-y", "-i", out, "-frames:v", "1", png])


def review_sheet(work, frames):
    """關鍵畫面總表（含人物設定照當對照），給人檢查用"""
    from PIL import Image, ImageDraw, ImageFont
    names = list(frames)
    W, H, C = 480, 270, 4
    cast = sorted({c.split("@")[0] for _, _, cs in frames.values() for c in cs})
    rows = (len(names) + C - 1) // C
    sheet = Image.new("RGB", (W * C, H * rows + 300), "white")
    try:
        font = ImageFont.truetype(FONT_SRC, 22)
    except OSError:
        font = ImageFont.load_default()
    d = ImageDraw.Draw(sheet)
    for i, c in enumerate(cast):                          # 第一列：人物設定照
        p = os.path.join(HERE, "assets", "cast", c + "_front.png")
        if os.path.isfile(p):
            im = Image.open(p).convert("RGB"); im.thumbnail((200, 270))
            sheet.paste(im, (i * 210, 0)); d.text((i * 210 + 4, 272), c, fill="black", font=font)
    for k, n in enumerate(names):
        p = os.path.join(work, n + ".png")
        if os.path.isfile(p):
            sheet.paste(Image.open(p).convert("RGB").resize((W, H)), ((k % C) * W, 300 + (k // C) * H))
        d.text(((k % C) * W + 6, 300 + (k // C) * H + 4), n, fill="yellow", font=font, stroke_width=2, stroke_fill="black")
    sheet.save(os.path.join(work, "_review.jpg"), quality=82)


CUR_UID = [""]


def plan(uid):
    """每句台詞 → 一個鏡頭（用哪張關鍵畫面、動作提示）"""
    CUR_UID[0] = uid
    spec = json.load(open(os.path.join(HERE, "tools", "ai_shots_common.json"), encoding="utf-8"))   # 畫風、人物、地點共用
    own = json.load(open(os.path.join(HERE, "tools", "ai_shots_%s.json" % uid), encoding="utf-8"))
    for k in ("people", "places"):
        spec[k] = dict(spec[k], **own.get(k, {}))
    spec["scenes"] = own["scenes"]
    unit = json.load(open(os.path.join(HERE, "assets", "units", uid + ".json"), encoding="utf-8"))
    style, ppl, places = spec["style"], spec["people"], spec["places"]
    UNIT_PATIENT[:] = sorted({c["who"] for sc in unit["scenes"] for c in sc["cast"] if c["who"].startswith("patient")})
    shots, frames = [], {}
    for sc in unit["scenes"]:
        ss = spec["scenes"][sc["id"]]
        cast = [c["who"] for c in sc["cast"]]
        if ss.get("manikin"):        # 分鏡表 "manikin": 這一幕用 CPR 安妮（訓練假人）代替病人，畫面不出現病人
            cast = [w for w in cast if not w.startswith("patient")]
        # 端莊規則只用在有病人的分鏡：沒病人時寫「病人蓋毛巾」，AI 會憑空多畫一個躺著的人
        seated = {c["who"] for c in sc["cast"] if c["who"].startswith("patient") and c.get("at") != "bed"}
        st = style + (" " + spec["modesty"] if spec.get("modesty") and any(w.startswith("patient") for w in cast) and not seated else "")
        if seated:      # 坐著的病人（交誼廳、輪椅）：不要畫成躺床，也不要多畫一個躺著的人
            st += (" The elderly patient (%s) is fully dressed and SITTING upright in a chair or wheelchair; nobody in this picture is lying down "
                   "and there is no patient in any bed." % ", ".join(ppl[w] for w in sorted(seated)))
        place = places.get(sc["bg"], "a Taiwanese hospital")
        inbed = {c["who"] for c in sc["cast"] if c.get("at") == "bed" and sc["bg"] not in ("bathroom", "sink") and not ss.get("manikin")}   # 浴室、洗手台沒有病床
        # 全景：站著的人給人物設定參考照；臥床病人用文字照設定圖描述（給躺床照片，AI 會整張照抄、把其他人弄不見）
        refl = [w for w in cast if w not in inbed]
        if ss.get("wide_refs") is not None:   # 指定全景要給哪些人的參考照（其他人不出現在全景）
            refl = [w for w in ss["wide_refs"]]
            cast = [c for c in cast if c in refl or c in inbed]
        # 畫圖模型最多吃 3 張圖（場景＋2 個人）：多的人（護理師優先）只用文字描述，否則會畫成只剩一條圍裙
        refl = sorted(refl, key=lambda w: (w.startswith("nurse"), refl.index(w)))
        extra, refl = refl[2:], refl[:2]
        refs = " ".join(("Image %d shows only the FACE of %s (%s). This elderly patient appears exactly once in the picture, SITTING in the chair as "
                         "described; no other elderly person, nobody else wears pajamas, nobody stands in pajamas." % (i + 2, ppl[w], LOOK.get(w, "")))
                        if w in seated else "Image %d is %s." % (i + 2, ppl[w]) for i, w in enumerate(refl))
        refl = [w + "@face" if w in seated else w for w in refl]
        refs += "".join(" Also standing with them is %s (no reference image; draw this person from the description)." % ppl[w] for w in extra)
        if inbed and WIDE_BED_REF:            # 臥床病人也給參考照（只取長相與衣服，不照抄房間），避免全景裡病人換人
            refs += " " + " ".join("Image %d shows only what %s looks like (%s): put exactly this same elderly person, same face, hair, glasses "
                                   "and clothes, lying in the hospital bed of this scene under the blanket; do not copy the room of image %d; "
                                   "this person appears only once and nobody else looks like them." % (len(refl) + i + 2, ppl[w], LOOK.get(w, ""), len(refl) + i + 2)
                                   for i, w in enumerate(sorted(inbed)))
            refl = refl + [w + "@bed" for w in sorted(inbed)]
        elif inbed:
            refs += " " + " ".join("Lying in the hospital bed under the blanket is %s (%s); this person is only in the bed, "
                                   "nobody else looks like them, nobody else wears pajamas or a hospital gown, and nobody in pajamas is standing." % (ppl[w], LOOK.get(w, "")) for w in inbed)
        wide = "%s_wide" % sc["id"]
        if ss.get("retake"):
            RETAKE[wide] = "#%s" % ss["retake"]
        for _n, _v in ss.get("retakes", {}).items():     # 個別特寫重畫："retakes": {"cg_m": 2}
            RETAKE["%s_%s" % (sc["id"], _n)] = "#%s" % _v
        frames[wide] = (st + " Setting: " + place + ", based on image 1. " + refs + " " + ss["wide"] +
                        (" Everyone stands upright at the sink; nobody is lying down or having their hair washed." if sc["bg"] == "sink" else "") +
                        " Exactly %d people in total, each appearing only once. Wide establishing shot." % (len(cast) + ss.get("extra", 0)), sc["bg"],
                        refl)
        _bed = os.path.join(HERE, "data", "ai", "%s_bed.png" % next(iter(inbed))) if len(inbed) == 1 else ""
        if _bed and os.path.isfile(_bed):   # 臥床病人：拿「病人躺在床上」的固定照片當底圖，鏡頭拉遠再加人（實測病人不會換人、不會多一個）
            _w = next(iter(inbed))
            _refs = " ".join("Image %d is %s." % (i + 2, ppl[w]) for i, w in enumerate(refl))
            _refs += "".join(" Also standing in the room is %s (no reference image; draw this person from the description)." % ppl[w] for w in extra)
            frames[wide] = (st + " Image 1 shows the patient lying in the hospital bed: keep exactly this same elderly person, the face, grey hair, %s, "
                            "clothes and the bed; this person stays lying in the bed under the blanket. Pull the camera back to a wider shot of %s. %s Now: %s "
                            "Exactly %d people in total, each appearing only once; the patient in the bed is the only person in pajamas or a hospital gown "
                            "and the only one lying down. Wide establishing shot.%s" % ("glasses" if _w == "patient_m" else "hair bun", place, _refs, ss["wide"], len(cast),
                            " Relight the whole scene as NIGHT: dark blue night sky and city lights in the window, warm yellow bedside lamp, dim room." if "night" in sc["bg"] else ""),
                            _bed, refl)
        if ss.get("fix"):
            FIXES[wide] = (ss["fix"]["prompt"], ss["fix"].get("refs", []))
        inserts = ss.get("inserts", {})
        for k, ln in enumerate(sc["lines"]):
            who = ln["who"]
            sh = {"v": ln["v"], "who": who, "text": ln["text"], "scene": sc["id"], "first": k == 0,
                  "point": sc.get("point", ""), "items": sc.get("items", []), "title": sc.get("title", "")}
            ins = inserts.get(str(k))
            if ins and ins.get("ref") and ins["ref"].get("mannequin"):   # 參考影片的病人是教學假人：不能直接用，改成 AI 重畫（病人換成故事主角）
                r = ins["ref"]
                pat = [w for w in cast if w.startswith("patient")] or UNIT_PATIENT[:1]
                ins = {"swap": {"file": r["file"], "t": (float(r["start"]) + min(float(r["end"]), float(r["start"]) + 3)) / 2, "crop": r.get("crop"),
                                "who": r.get("who") or pat, "mannequin": True, "motion": r.get("motion", "the same gentle hand movement as in the training video, steady camera, cinematic"),
                                "note": r.get("note", ""), "inpaint": r.get("inpaint", False)}}
            if ins and ins.get("swap") and USE_VIGGLE and not ins["swap"].get("mannequin") and not ins["swap"].get("noviggle"):   # 有 Viggle 金鑰：直接把參考影片片段裡的人換成既定人物（不用排 GPU）
                r = ins["swap"]
                who = [w for w in r.get("who", []) if w in ppl and not w.startswith("patient")] or [w for w in cast if w.startswith("cg")]
                t = float(r["t"])
                ins = {"ref": {"file": r["file"], "start": max(0.0, t - 1.0), "end": t + 3.5, "crop": r.get("crop"), "viggle": who[0], "patient": r.get("patient")}}
            if ins and ins.get("swap"):              # 參考影片換人：取參考影片一格，把裡面的人換成本單元既定人物（避免肖像權），再做動態
                name = "%s_ins%d" % (sc["id"], k)
                r = ins["swap"]
                who = [w for w in r.get("who", []) if w in ppl]
                refs3 = " ".join("Image %d is %s%s." % (i + 2, ppl[w], " (%s)" % LOOK[w] if w in LOOK else "") for i, w in enumerate(who))
                SWAP[name] = r
                frames[name] = (st + " Image 1 is a frame from a caregiver training video. Recreate exactly this shot as a photorealistic film still: "
                                "keep the same camera angle, framing, poses, hand positions, actions, equipment and where every object is placed. "
                                "Replace every person in image 1 with the story's own characters: %s Same number of people as in image 1; "
                                "any other person in image 1 becomes a plain blurred background or is removed. Remove all text, subtitles, logos, "
                                "arrows and watermarks. %s%s" % (refs3, r.get("note", ""), MANNEQUIN if r.get("mannequin") else ""), "@swap:" + name, [w + "@bed" if w.startswith("patient") else w for w in who])
                sh["frame"], sh["motion"], sh["still"] = name, r.get("motion", "the same natural hand movement as in the training video, steady camera, cinematic"), False
            elif ins and ins.get("ref"):               # 真實特寫：從單元參考影片剪一段（無聲，配我們自己的旁白與字幕）
                name = "%s_ins%d" % (sc["id"], k)
                REFCUT[name] = ins["ref"]
                sh["frame"], sh["motion"], sh["still"], sh["ref"] = name, "ref:%s@%s-%s" % (ins["ref"]["file"], ins["ref"]["start"], ins["ref"]["end"]), False, ins["ref"]
            elif ins and ins.get("frame"):             # 沿用同單元另一張已畫好的畫面（全景畫不好時，旁白改用近景）
                sh["frame"], sh["motion"], sh["still"] = ins["frame"], ins.get("motion", "subtle natural movement, gentle hand gestures, slow camera push-in, cinematic"), False
            elif ins and ins.get("svg"):               # 器材位置教學圖（tools/diagrams/uNN.py 自己畫的向量圖），做成靜態圖動畫
                name = "%s_ins%d" % (sc["id"], k)
                DIAG[name] = ins["svg"]
                sh["frame"], sh["motion"], sh["still"] = name, "diagram", True
            elif ins and ins.get("flux") and USE_FLUX:    # 器材細節（不露臉）：FLUX 文字生圖（目前停用：專業器材畫不準）
                name = "%s_ins%d" % (sc["id"], k)
                FLUX[name] = ins["prompt"] + (" Faces are not visible." if not ins.get("diagram") else "")
                sh["frame"], sh["motion"], sh["still"] = name, ins.get("motion", "subtle natural movement, slow camera push-in"), ins.get("still", False)
            elif ins and not ins.get("flux"):           # 特寫插入鏡頭：這句台詞改用細節特寫（器材位置、手部動作）
                name = "%s_ins%d" % (sc["id"], k)
                withs = ins.get("with", [])
                refs2 = " ".join("Image %d is %s%s%s." % (i + 2, ppl[w], " (%s)" % LOOK[w] if w in LOOK else "",
                                                        (", same face, hair and clothes, sitting upright in a chair" if w in seated else ", same face, hair and clothes, lying in the hospital bed") if w.startswith("patient") else "")
                                 for i, w in enumerate(withs))
                refs2 += " Only the people in the reference images may appear (hands of the caregiver are fine); no other faces."
                withs = [w + "@bed" if w.startswith("patient") and w not in seated else w for w in withs]
                frames.setdefault(name, (st + " Detail close-up shot in %s (image 1). %s %s Background softly blurred, sharp focus on "
                                         "the equipment and hands, clear and easy to understand for caregiver training." %
                                         (place, refs2, ins["prompt"]), sc["bg"], withs))
                sh["frame"], sh["motion"], sh["still"] = name, ins.get("motion", "subtle natural movement, slow camera push-in"), ins.get("still", False)
            elif who == "narrator" or who not in ppl:
                sh["frame"], sh["motion"] = wide, ss["wide_motion"] + ", cinematic, smooth natural motion"
            else:
                cu = "%s_%s" % (sc["id"], who)
                pose = ss.get("pose", {}).get(who, "")
                if who.startswith("nurse") and "LIGHT BLUE" not in pose:   # 護理師常被畫成墨綠／湖水綠刷手服
                    pose += ", wearing LIGHT BLUE scrubs exactly like the reference (not teal, not green)"
                lying = who.startswith("patient") and who not in seated
                pts = [w for w in cast if w.startswith("patient") and w != who]
                if ss.get("manikin"):
                    pose += ", a full-body adult CPR training manikin (beige plastic, doll face) is the only other figure, lying flat on its back nearby"
                other = (" If the patient is visible in the frame, it is %s (%s), %s; never a young or foreign-looking person."
                         % (ppl[pts[0]], LOOK.get(pts[0], ""), "sitting upright in a chair, NOT lying down, no bed" if pts[0] in seated else "lying in the hospital bed") if pts else "")
                frames.setdefault(cu, (st + " Medium close-up of %s from image 2, %s, in %s (image 1), background softly blurred, "
                                       "%s, looking toward someone just off camera, mouth slightly open as if speaking.%s Nobody else in the frame except %s; no bystanders, no second patient, no other bed with a person." %
                                       (ppl[who], pose, place, "lying in the hospital bed propped on a pillow" if lying else ("sitting upright in a chair, fully dressed" if who in seated else "upper body"), other,
                                        "this one person" + ((" and the seated patient" if pts[0] in seated else " and the patient lying in the bed") if pts else "")),
                                       sc["bg"], [who + "@bed" if lying and os.path.isfile(os.path.join(HERE, "data", "ai", who + "_bed.png")) else who]))
                sh["frame"] = cu
                sh["motion"] = ("%s talks naturally to someone off camera, lips moving as speaking, blinking, small head movements "
                                "and subtle hand gestures %s, slow gentle camera push-in, cinematic" % (ppl[who], ACT.get(ln.get("act"), "")))
            shots.append(sh)
    return unit, frames, shots


def make_segment(work, sh, clip, out, voice):
    """一個鏡頭：影片放大到 1280×720、長度配合語音、燒入字幕與評審重點"""
    vd = dur(voice) if os.path.isfile(voice) else max(2.2, len(sh["text"]) * 0.24 + 0.8)
    D = vd + 0.6
    cl = dur(clip) or 3.5
    f = min(1.7, max(1.0, D / cl))
    open(os.path.join(work, "sub.txt"), "w", encoding="utf-8").write(sh["text"])
    open(os.path.join(work, "name.txt"), "w", encoding="utf-8").write(NAMES.get(sh["who"], ""))
    open(os.path.join(work, "point.txt"), "w", encoding="utf-8").write(
        ("評審重點 " + ("題號 " + "、".join(sh["items"]) + "｜" if sh["items"] else "｜") + sh["point"]) if sh["point"] else " ")
    vf = ("[0:v]setpts=PTS*%.3f,scale=1280:720:flags=lanczos,fps=30,tpad=stop_mode=clone:stop_duration=%.2f,"
          "eq=saturation=1.04:contrast=1.03,"
          "drawtext=fontfile=font.ttf:textfile=sub.txt:fontsize=40:fontcolor=white:borderw=3:bordercolor=black@0.85:"
          "x=(w-tw)/2:y=h-86,"
          "drawtext=fontfile=font.ttf:textfile=name.txt:fontsize=26:fontcolor=0xF3D9A6:borderw=2:bordercolor=black@0.8:"
          "x=(w-tw)/2:y=h-128" % (f, D))
    if sh["first"] and sh["point"]:
        vf += (",drawtext=fontfile=font.ttf:textfile=point.txt:fontsize=26:fontcolor=0x1F2D3D:box=1:boxcolor=0xFBF1DC@0.92:"
               "boxborderw=14:x=34:y=34:alpha='min(1,t/0.5)'")
        vf += ",fade=t=in:st=0:d=0.4"
    vf += "[v]"
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", os.path.basename(clip)]
    if os.path.isfile(voice):
        cmd += ["-i", voice, "-filter_complex", vf + ";[1:a]adelay=150|150,apad[a]", "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-filter_complex", vf, "-map", "[v]", "-map", "1:a"]
    cmd += ["-t", "%.2f" % D, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", os.path.basename(out)]
    run(cmd, cwd=work)


def title_card(work, img, lines, out, D=3.5):
    for i, t in enumerate(lines):
        open(os.path.join(work, "t%d.txt" % i), "w", encoding="utf-8").write(t)
    vf = ("[0:v]scale=1280:720,boxblur=12:2,eq=brightness=-0.18,"
          "zoompan=z='1+0.0008*on':d=%d:s=1280x720:fps=30,"
          "drawtext=fontfile=font.ttf:textfile=t0.txt:fontsize=30:fontcolor=0xF3D9A6:x=(w-tw)/2:y=250:borderw=2:bordercolor=black@0.6,"
          "drawtext=fontfile=font.ttf:textfile=t1.txt:fontsize=72:fontcolor=white:x=(w-tw)/2:y=310:borderw=3:bordercolor=black@0.6,"
          "drawtext=fontfile=font.ttf:textfile=t2.txt:fontsize=24:fontcolor=white@0.9:x=(w-tw)/2:y=420,"
          "fade=t=in:st=0:d=0.6,fade=t=out:st=%.2f:d=0.5[v]" % (int(D * 30), D - 0.5))
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", os.path.basename(img), "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-filter_complex", vf, "-map", "[v]", "-map", "1:a", "-t", "%.2f" % D, "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", os.path.basename(out)], cwd=work)


def main():
    uid = sys.argv[1] if len(sys.argv) > 1 else "01"
    use_s2v = "--s2v" in sys.argv
    work = os.path.join(HERE, "data", "ai", "u" + uid)
    os.makedirs(work, exist_ok=True)
    shutil.copy(FONT_SRC, os.path.join(work, "font.ttf"))
    unit, frames, shots = plan(uid)
    print("單元 %s：%d 張關鍵畫面、%d 個鏡頭" % (uid, len(frames), len(shots)))
    try:
        for name, (prompt, bg, cast) in frames.items():
            keyframe(work, name, prompt, bg, cast)
        for name, dname in DIAG.items():
            src = os.path.join(HERE, "data", "ai", "diagrams", dname + ".png")
            if not os.path.isfile(src):
                import make_diagrams
                make_diagrams.render(dname)
            shutil.copy(src, os.path.join(work, name + ".png"))
        # 先停下來檢查關鍵畫面：人物要跟設定照同一人、病人不能換人、不能出現外國人；不合格的刪掉重畫，
        # 通過後建立 approved.txt 才開始做動態（避免錯的畫面浪費 GPU 做成影片）
        if "--no-review" not in sys.argv and not os.path.isfile(os.path.join(work, "approved.txt")):
            review_sheet(work, frames)
            print("關鍵畫面已畫好，等檢查：", os.path.join(work, "_review.jpg"))
            sys.exit(3)
        for name, prompt in FLUX.items():
            if not os.path.isfile(os.path.join(work, name + ".png")):
                import ai_flux
                try:
                    ai_flux.generate("u%s/%s" % (uid, name), prompt, seed=zlib.crc32(name.encode()) % 100000,
                                     style="illustration" not in prompt)
                except Exception as e:
                    if "quota" in str(e).lower():
                        raise QuotaOut(str(e))
                    raise
        for sh in shots:
            img = os.path.join(work, sh["frame"] + ".png")
            voice = os.path.join(HERE, "assets", "voice", "u", sh["v"] + ".mp3")
            clip = os.path.join(work, "c_" + sh["v"] + ".mp4")
            vd = dur(voice) if os.path.isfile(voice) else 3.5
            tag = os.path.join(work, "c_" + sh["v"] + ".txt")       # 記下這段動態是用哪張畫面做的；台詞改用別的畫面就重做
            want = "%s|%s%s" % (sh["frame"], "still" if sh.get("still") else sh["motion"], json.dumps([sh["ref"].get("crop"), sh["ref"].get("delogo"), sh["ref"].get("faces"), sh["ref"].get("viggle"), sh["ref"].get("patient")]) if sh.get("ref") else "")
            if os.path.isfile(clip) and (not os.path.isfile(tag) or open(tag, encoding="utf-8").read() != want):
                if os.path.isfile(tag) or sh.get("still") or sh["frame"].find("_ins") >= 0:
                    os.remove(clip)
            if sh.get("ref"):                        # 參考影片真實特寫
                if not os.path.isfile(clip):
                    ref_cut(ref_video(uid, sh["ref"]["file"]), sh["ref"], vd + 0.8, clip, img)
                    vg = sh["ref"].get("viggle")
                    if vg:                            # Viggle：整個人（含制服）換成既定人物，保留原背景與動作
                        import viggle
                        try:
                            viggle.remix(clip, vg, clip + ".vg.mp4")
                            os.replace(clip + ".vg.mp4", clip)
                            run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-frames:v", "1", img])
                        except Exception as e:          # 積分不足或失敗：改用本機換臉，不讓真人的臉出現
                            print("  Viggle 沒成功，改本機換臉：", e)
                            sh["ref"]["faces"] = [vg]
                    if sh["ref"].get("patient"):      # 片段裡的病人是真人（別人）：臉換成故事的病人，照服員（Viggle 換好的）不動
                        import faceswap
                        keep = [sh["ref"]["viggle"]] if sh["ref"].get("viggle") else []
                        faceswap.swap_others(clip, clip + ".pt.mp4", sh["ref"]["patient"], keep)
                        os.replace(clip + ".pt.mp4", clip)
                        run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-frames:v", "1", img])
                    if sh["ref"].get("faces"):        # 片段裡有露臉：在本機把臉換成既定人物（由左到右對應）
                        import faceswap
                        faceswap.swap_video(clip, clip + ".fs.mp4", sh["ref"]["faces"])
                        os.replace(clip + ".fs.mp4", clip)
                        run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-frames:v", "1", img])
            elif sh.get("still"):                      # 靜態圖動畫：不用 AI 影片，慢慢推近
                if not os.path.isfile(clip):
                    D = vd + 0.4
                    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", os.path.basename(img), "-vf",
                         "scale=2560:1440,zoompan=z='1+0.12*on/%d':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=%d:s=1280x720:fps=30"
                         % (int(D * 30), int(D * 30)), "-t", "%.2f" % D, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                         "-pix_fmt", "yuv420p", os.path.basename(clip)], cwd=work)
            elif use_s2v and sh["who"] != "narrator" and os.path.isfile(voice):
                s2v(img, voice, clip)
            else:
                i2v(img, sh["motion"], vd + 0.3, clip)
            open(tag, "w", encoding="utf-8").write(want)
    except QuotaOut as e:
        print("今天的免費 GPU 額度用完了，已完成的鏡頭都保留，明天再執行同一個指令會接著做。", str(e)[:200])
        sys.exit(2)
    # 合成
    segs = []
    title_card(work, os.path.join(work, "s1_wide.png"), ["單元 %s　%s" % (uid, unit["title"]), unit["story_title"], "資料助秘長期照顧服務員技術士考試動漫CAI"],
               os.path.join(work, "seg_000.mp4"))
    segs.append("seg_000.mp4")
    for i, sh in enumerate(shots, 1):
        out = os.path.join(work, "seg_%03d.mp4" % i)
        make_segment(work, sh, os.path.join(work, "c_" + sh["v"] + ".mp4"), out,
                     os.path.join(HERE, "assets", "voice", "u", sh["v"] + ".mp3"))
        segs.append(os.path.basename(out))
    last = shots[-1]["frame"]
    title_card(work, os.path.join(work, last + ".png"), ["— 完 —", unit["story_title"], "接下來到「④ 實務示範」看官方示範，再做測驗"],
               os.path.join(work, "seg_999.mp4"), D=4.0)
    segs.append("seg_999.mp4")
    open(os.path.join(work, "list.txt"), "w", encoding="utf-8").write("".join("file '%s'\n" % s for s in segs))
    os.makedirs(os.path.join(HERE, "assets", "film"), exist_ok=True)
    final = os.path.join(HERE, "assets", "film", uid + ".mp4")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "-movflags", "+faststart", "film.mp4"], cwd=work)
    shutil.copy(os.path.join(work, "film.mp4"), final)
    # 每個分鏡的開始秒數（App 的分鏡清單用來跳轉）
    t, starts, seen = dur(os.path.join(work, "seg_000.mp4")), [], set()
    for i, sh in enumerate(shots, 1):
        if sh["scene"] not in seen:
            seen.add(sh["scene"])
            starts.append(round(t, 2))
        t += dur(os.path.join(work, "seg_%03d.mp4" % i))
    json.dump({"unit": uid, "scenes": starts, "duration": round(dur(final), 2), "engine": "Qwen-Image-Edit + Wan2.2（寫實）"},
              open(os.path.join(HERE, "assets", "film", uid + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("完成：%s（%.1f 分鐘、%.1f MB）" % (final, dur(final) / 60, os.path.getsize(final) / 1e6))


if __name__ == "__main__":
    main()
