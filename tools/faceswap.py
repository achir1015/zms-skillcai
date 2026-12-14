"""本機換臉（CPU）：把參考影片片段裡的真人臉，換成本單元既定人物的臉（避免原影片人物的肖像權）。

模型放在 tools/models/（不進 repo）：
  face_detection_yunet_2023mar.onnx  找臉（OpenCV YuNet）
  w600k_r50.onnx                     讀人物設定照的臉部特徵（ArcFace）
  inswapper_128.onnx + inswapper_emap.npy  換臉（僅限非商業用途）

  python tools/faceswap.py 輸入.mp4 輸出.mp4 cg_f,patient_m
人物依「畫面中由左到右」對應：最左邊的臉換成第一個人物，依此類推；臉太小（寬 < 28 像素）不換。
"""
import os
import sys

import cv2
import numpy as np
import onnxruntime as ort

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MD = os.path.join(HERE, "tools", "models")
ARC = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]], np.float32)

_s = {}


def sess(name):
    if name not in _s:
        o = ort.SessionOptions()
        o.intra_op_num_threads = max(1, (os.cpu_count() or 4) - 2)   # 留兩核給系統，筆電才不會卡
        _s[name] = ort.InferenceSession(os.path.join(MD, name), o, providers=["CPUExecutionProvider"])
    return _s[name]


def detect(img, thresh=0.7, top=0):
    """找臉，由左到右；thresh 調低（0.3）才找得到教學假人的臉；top>0 只取分數最高的幾張"""
    h, w = img.shape[:2]
    if "yunet" not in _s:                                    # OpenCV 讀不了中文路徑的模型：複製到暫存資料夾
        import shutil
        import tempfile
        t = os.path.join(tempfile.gettempdir(), "zms_yunet_2023mar.onnx")
        if not os.path.isfile(t):
            shutil.copy(os.path.join(MD, "face_detection_yunet_2023mar.onnx"), t)
        _s["yunet"] = cv2.FaceDetectorYN.create(t, "", (w, h), 0.7, 0.3, 50)
    d = _s["yunet"]
    d.setInputSize((w, h))
    d.setScoreThreshold(thresh)
    _, faces = d.detect(img)
    out = []
    for f in (faces if faces is not None else []):
        if f[2] >= 28:
            out.append((float(f[14]), float(f[0]), f[4:14].reshape(5, 2).astype(np.float32)))
    if top:
        out = sorted(out, key=lambda t: -t[0])[:top]
    return [(x, k) for _, x, k in sorted(out, key=lambda t: t[1])]   # 由左到右


def align(img, kps, size):
    m, _ = cv2.estimateAffinePartial2D(kps, ARC * (size / 112.0), method=cv2.LMEDS)
    return cv2.warpAffine(img, m, (size, size), borderValue=0), m


def embedding(face_png):
    """人物設定照（臉部特寫）→ 換臉用的 512 維特徵"""
    img = cv2.imdecode(np.fromfile(face_png, np.uint8), cv2.IMREAD_COLOR)   # 中文路徑要用 imdecode
    if img is None:
        raise SystemExit("讀不到人物照：" + face_png)
    fs = detect(img)
    if not fs:
        raise SystemExit("人物照找不到臉：" + face_png)
    a, _ = align(img, max(fs, key=lambda t: np.ptp(t[1][:, 0]))[1], 112)
    blob = cv2.dnn.blobFromImage(a, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
    e = sess("w600k_r50.onnx").run(None, {"input.1": blob})[0].reshape(-1)
    e = e / np.linalg.norm(e)
    emap = np.load(os.path.join(MD, "inswapper_emap.npy"))
    lat = e.reshape(1, -1) @ emap
    return (lat / np.linalg.norm(lat)).astype(np.float32)


def swap_face(frame, kps, latent):
    a, m = align(frame, kps, 128)
    blob = cv2.dnn.blobFromImage(a, 1.0 / 255.0, (128, 128), (0, 0, 0), swapRB=True)
    out = sess("inswapper_128.onnx").run(None, {"target": blob, "source": latent})[0][0]
    face = (np.clip(out.transpose(1, 2, 0), 0, 1) * 255).astype(np.uint8)[:, :, ::-1]
    im = cv2.invertAffineTransform(m)
    h, w = frame.shape[:2]
    back = cv2.warpAffine(face, im, (w, h), borderValue=0)
    mask = np.zeros((128, 128), np.float32)
    cv2.ellipse(mask, (64, 70), (46, 56), 0, 0, 360, 1.0, -1)       # 橢圓臉部遮罩，邊緣柔化
    mask = cv2.GaussianBlur(mask, (0, 0), 7)
    mb = cv2.warpAffine(mask, im, (w, h))[:, :, None]
    return (back * mb + frame * (1 - mb)).astype(np.uint8)


def latent_of(who):
    for n in (who + "_face.png", who + "_front.png"):
        p = os.path.join(HERE, "assets", "cast", n)
        if os.path.isfile(p):
            return embedding(p)
    raise SystemExit("沒有人物照：" + who)


def swap_video(src, dst, who, thresh=None):
    """who 由左到右對應畫面中的臉；"-" 代表這張臉不換（例如已用 Viggle 換好的照服員）；有病人（含假人）時自動降低門檻"""
    import shutil
    import tempfile
    lats = [None if w in ("-", "") else latent_of(w) for w in who]
    if thresh is None:
        thresh = 0.3 if any(w.startswith("patient") for w in who) else 0.7
    last, miss = None, 0
    tdir = tempfile.mkdtemp(prefix="zmsfs_")                 # OpenCV 讀寫影片不支援中文路徑：在暫存資料夾處理
    shutil.copy(src, os.path.join(tdir, "in.mp4"))
    real_dst, src, dst = dst, os.path.join(tdir, "in.mp4"), os.path.join(tdir, "out.mp4")
    cap = cv2.VideoCapture(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    tmp = dst + ".tmp.mp4"
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    n = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        fs = detect(fr, thresh, len(lats))
        if len(fs) == len(lats):
            last = fs
            miss = 0
        elif last and miss < 6:                      # 假人的臉偶爾抓不到：沿用前幾格的位置，避免閃回原來的臉
            fs, miss = last, miss + 1
        for i, (_, k) in enumerate(fs[:len(lats)]):
            if lats[i] is not None:
                fr = swap_face(fr, k, lats[i])
        vw.write(fr)
        n += 1
    cap.release(); vw.release()
    os.system('ffmpeg -v error -y -i "%s" -c:v libx264 -preset veryfast -crf 19 -pix_fmt yuv420p "%s"' % (tmp, dst))
    os.remove(tmp)
    shutil.move(dst, real_dst)
    shutil.rmtree(tdir, ignore_errors=True)
    return n


def face_id(frame, kps):
    """畫面中某張臉的身分特徵（ArcFace，已正規化），用來判斷是不是我們的人物"""
    a, _ = align(frame, kps, 112)
    blob = cv2.dnn.blobFromImage(a, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
    e = sess("w600k_r50.onnx").run(None, {"input.1": blob})[0].reshape(-1)
    return e / np.linalg.norm(e)


def id_of(who):
    for n in (who + "_face.png", who + "_front.png"):
        p = os.path.join(HERE, "assets", "cast", n)
        if os.path.isfile(p):
            img = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
            fs = detect(img)
            return face_id(img, max(fs, key=lambda t: np.ptp(t[1][:, 0]))[1])
    raise SystemExit("沒有人物照：" + who)


def swap_others(src, dst, to, keep, sim=0.5):
    """畫面中不像 keep 人物（例如 Viggle 已換好的照服員）的真人臉，全部換成 to（故事的病人）"""
    import shutil
    import tempfile
    lat = latent_of(to)
    ids = [id_of(w) for w in keep]
    tdir = tempfile.mkdtemp(prefix="zmsfs_")
    shutil.copy(src, os.path.join(tdir, "in.mp4"))
    cap = cv2.VideoCapture(os.path.join(tdir, "in.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    tmp = os.path.join(tdir, "t.mp4")
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    n = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        fs = detect(fr, 0.45)
        sims = [max([float(face_id(fr, k) @ i) for i in ids] or [-1.0]) for _, k in fs]
        best = max(range(len(fs)), key=lambda j: sims[j]) if fs and ids and max(sims) > 0.15 else -1   # 最像照服員的那張臉保留
        for j, (_, k) in enumerate(fs):
            if j != best and sims[j] < sim:
                fr = swap_face(fr, k, lat)
        vw.write(fr)
        n += 1
    cap.release(); vw.release()
    os.system('ffmpeg -v error -y -i "%s" -c:v libx264 -preset veryfast -crf 19 -pix_fmt yuv420p "%s"' % (tmp, os.path.join(tdir, "o.mp4")))
    shutil.move(os.path.join(tdir, "o.mp4"), dst)
    shutil.rmtree(tdir, ignore_errors=True)
    return n


if __name__ == "__main__":
    print("換臉", swap_video(sys.argv[1], sys.argv[2], sys.argv[3].split(",")), "格")
