"""把官方示範影片剪掉前 9.5 秒片頭，存到 ..\\全華剪輯\\（不進 repo）。已剪過且比原檔新的略過。"""
import glob, os, subprocess, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
SRC, OUT = os.path.join(ROOT, "全華"), os.path.join(ROOT, "全華剪輯")
os.makedirs(OUT, exist_ok=True)
for f in sorted(glob.glob(os.path.join(SRC, "*", "*.mp4"))):
    o = os.path.join(OUT, os.path.basename(f))
    if os.path.isfile(o) and os.path.getmtime(o) > os.path.getmtime(f) and os.path.getsize(o) > 1e6 and "--force" not in sys.argv:
        continue
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "9.5", "-i", f, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", o], check=True)
    print("ok", os.path.basename(f), round(os.path.getsize(o) / 1e6), "MB", flush=True)
