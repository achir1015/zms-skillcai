"""測試「參考影片換人」：抽參考影片一格 → 換成本單元既定人物的關鍵畫面。

  python tools/swap_test.py 04 "<檔名>.mp4" 20 cg_f,patient_f [x y w h]
  → data/ai/swaptest/04_20.png（左：原畫格，右：換人後）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_film as F  # noqa: E402
from PIL import Image  # noqa: E402

uid, f, t, who = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4].split(",")
crop = [float(x) for x in sys.argv[5:9]] if len(sys.argv) >= 9 else None
out = os.path.join(F.HERE, "data", "ai", "swaptest")
os.makedirs(out, exist_ok=True)
F.plan(uid)
name = "swap_%s_%s" % (uid, t)
r = {"file": f, "t": t, "who": who}
if crop:
    r["crop"] = crop
F.SWAP[name] = r
spec = F.json.load(open(os.path.join(F.HERE, "tools", "ai_shots_common.json"), encoding="utf-8"))
ppl = spec["people"]
refs = " ".join("Image %d is %s%s." % (i + 2, ppl[w], " (%s)" % F.LOOK[w] if w in F.LOOK else "") for i, w in enumerate(who))
prompt = (spec["style"] + " " + spec["modesty"] + " Image 1 is a frame from a caregiver training video. Recreate exactly this shot as a photorealistic film still: "
          "keep the same camera angle, framing, poses, hand positions, actions, equipment and where every object is placed. "
          "Replace every person in image 1 with the story's own characters: %s Same number of people as in image 1; "
          "any other person in image 1 becomes a plain blurred background or is removed. Remove all text, subtitles, logos, arrows and watermarks." % refs)
p = F.keyframe(out, name, prompt, "@swap:" + name, [w + "@bed" if w.startswith("patient") else w for w in who])
a = Image.open(os.path.join(out, "src_" + name + ".png")).convert("RGB").resize((640, 360))
b = Image.open(p).convert("RGB").resize((640, 360))
s = Image.new("RGB", (1280, 360)); s.paste(a, (0, 0)); s.paste(b, (640, 0))
s.save(os.path.join(out, "%s_%s_cmp.jpg" % (uid, t)), quality=88)
print("ok", os.path.join(out, "%s_%s_cmp.jpg" % (uid, t)))
