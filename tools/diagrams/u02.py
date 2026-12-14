"""單元 02 成人異物哽塞急救法 教學圖。函式名稱＝圖名（uNN_xxx），回傳完整 SVG 字串。"""
from make_diagrams import *  # noqa: F401,F403


def _torso_front(cx):
    """正面軀幹：病人服、肋骨弓、劍突、肚臍"""
    return f"""
<path d="M{cx-170},190 Q{cx},150 {cx+170},190 L{cx+150},700 L{cx-150},700z" fill="url(#stripe)" stroke="{STEEL_D}" stroke-width="3"/>
<ellipse cx="{cx}" cy="140" rx="70" ry="60" fill="{SKIN}"/>
<path d="M{cx-120},300 Q{cx},420 {cx},420 Q{cx},420 {cx+120},300" fill="none" stroke="{INK}" stroke-width="5" stroke-dasharray="10 8"/>
<circle cx="{cx}" cy="420" r="9" fill="{RED}"/>
<circle cx="{cx}" cy="590" r="11" fill="none" stroke="{INK}" stroke-width="5"/>
"""


def u02_heimlich():
    L = 360
    b = _torso_front(L)
    # 拳頭（虎口朝內）在劍突與肚臍中間、肚臍上方一橫指
    b += f"""
<rect x="{L-62}" y="478" width="124" height="86" rx="34" fill="{SKIN_D}" stroke="{INK}" stroke-width="4"/>
<path d="M{L-62},500 Q{L-110},520 {L-150},500 M{L+62},500 Q{L+110},520 {L+150},500" stroke="{SKIN_D}" stroke-width="30" fill="none" stroke-linecap="round"/>
<circle cx="{L-40}" cy="520" r="14" fill="{AMBER}" stroke="{INK}" stroke-width="3"/>
"""
    b += label(L + 10, 420, "劍突", L + 190, 380)
    b += label(L + 14, 590, "肚臍", L + 190, 640)
    b += label(L + 62, 520, "拳頭：在中間，虎口朝內", L + 190, 515, cls="sm")
    # 右側：側面看用力方向
    R = 940
    b += f"""
<path d="M{R-40},190 Q{R+30},180 {R+60},230 L{R+80},700 L{R-60},700 Q{R-90},450 {R-40},190z" fill="url(#stripe)" stroke="{STEEL_D}" stroke-width="3"/>
<ellipse cx="{R+10}" cy="140" rx="62" ry="58" fill="{SKIN}"/>
<rect x="{R+70}" y="470" width="90" height="70" rx="28" fill="{SKIN_D}" stroke="{INK}" stroke-width="4"/>
<line x1="{R+230}" y1="560" x2="{R+40}" y2="430" stroke="{RED}" stroke-width="12" marker-end="url(#ar)"/>
<text x="{R+120}" y="630" class="lab">向內、往上</text>
<text x="{R+80}" y="672" class="sm">每回連續 5～6 下</text>
<text x="{R-90}" y="250" class="sm" text-anchor="end">下巴扣肩</text>
<text x="{R-90}" y="290" class="sm" text-anchor="end">胸口貼背</text>
"""
    return page("哈姆立克法：拳頭的位置與用力方向", b, "正面　｜　側面")
