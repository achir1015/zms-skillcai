"""權限功能、角色範本、虛擬範例資料（學習與測試用）。"""
import datetime
import json
import random

# 權限功能：(代號, 名稱, 說明)；等級 0 無、1 使用、2 維護
FUNCS = [
    ("LEARN", "上課學習", "等級 1 以上可以看單元目錄、讀故事學習本、看動漫分鏡、做測驗"),
    ("STUDIO", "製作工作室", "等級 1 可以看完整分鏡腳本、匯出動漫影片；等級 2 可以用 ComfyUI／AI Horde 重畫分鏡背景"),
    ("RPT", "學習紀錄", "等級 1 只看自己的紀錄；等級 2 可以看全部學員的進度、測驗成績與答錯的評審題號，匯出 CSV"),
    ("SYS", "系統管理", "使用者與權限、單位設定、虛擬範例、備份還原、版本更新、操作紀錄"),
]
FUNC_NAMES = {f[0]: f[1] for f in FUNCS}
LEVEL_NAMES = {0: "無", 1: "使用", 2: "維護"}


def _r(**kw):
    return {f[0]: kw.get(f[0], 0) for f in FUNCS}


ROLES = {
    "系統管理員": {f[0]: 2 for f in FUNCS},
    "督導／老師": _r(LEARN=2, STUDIO=2, RPT=2),
    "照服員學員": _r(LEARN=1, STUDIO=1, RPT=1),
    "訪客": _r(LEARN=1),
}


def seed_all(db, first=False):
    """每次開啟都會補上缺的參考資料（INSERT IGNORE，不覆蓋使用者修改過的內容）。"""
    db.exec("INSERT IGNORE INTO sys_company (id, name) VALUES (1, '')")


# ================================================================ 虛擬範例（學習與測試用）
DEMO_PW = "demo123"
DEMO_USERS = [
    ("demo_t", "林督導", "督導／老師", "示範班", 0),
    ("demo_s1", "王小明", "照服員學員", "示範班", 7),
    ("demo_s2", "陳美玲", "照服員學員", "示範班", 5),
    ("demo_s3", "張志豪", "照服員學員", "夜間班", 3),
    ("demo_s4", "李佳穎", "照服員學員", "夜間班", 1),
]
DEMO_ERRORS = [
    "答錯：題號 05｜洗手時要搓揉多久？", "答錯：題號 13｜測量脈搏要數多久？", "答錯：題號 06｜哈姆立克法的施力位置？",
    "答錯：題號 09｜胸外按壓的深度與速率？", "答錯：題號 17｜灌食後床頭要抬高多久？", "答錯：題號 13｜女性會陰沖洗的順序？",
    "答錯：題號 27｜尿管要拉出多少、清潔多長？", "答錯：題號 05｜輪椅要放在案主哪一側？",
]


def make_demo(db, lesson_ids, now=None):
    """建立虛擬範例：一位老師、四位學員（密碼 demo123），每位學員進度不同，含上課紀錄、發問、錯誤、提示。
    全部標記 demo=1，可以一鍵清除，不會動到真正的使用者資料。"""
    from . import passwords
    clear_demo(db)
    now = now or datetime.datetime.now()
    rnd = random.Random(20261208)
    pw = passwords.make(DEMO_PW)
    n_ev = 0
    for uid, name, role, dept, n_pass in DEMO_USERS:
        db.exec("INSERT INTO sys_user (uid, name, pw_hash, role, dept, demo) VALUES (%s,%s,%s,%s,%s,1)",
                (uid, name, pw, role, dept))
        db.exec_many("INSERT INTO sys_user_perm (uid, func, lvl) VALUES (%s,%s,%s)",
                     [(uid, f, lvl) for f, lvl in ROLES[role].items()])
        if role != "照服員學員":
            continue
        t = now - datetime.timedelta(days=n_pass * 2 + 3)
        for k, lid in enumerate(lesson_ids[:n_pass + 1]):
            passed = k < n_pass
            secs_total, attempts, asks = 0, 0, 0
            n_sess = rnd.randint(1, 2) if passed else 1
            for s in range(n_sess):
                t = t + datetime.timedelta(hours=rnd.randint(14, 40))
                t = t.replace(hour=rnd.choice([9, 10, 14, 15, 19, 20]), minute=rnd.randint(0, 59), second=0, microsecond=0)
                if t > now:
                    t = now - datetime.timedelta(minutes=rnd.randint(30, 90))
                secs = rnd.randint(900, 2400)
                result = "passed" if (passed and s == n_sess - 1) else "break"
                sid = db.exec("INSERT INTO pc_session (uid, lesson, started_at, ended_at, seconds, pauses, result, demo) "
                              "VALUES (%s,%s,%s,%s,%s,%s,%s,1)",
                              (uid, lid, t, t + datetime.timedelta(seconds=secs + 300), secs, rnd.randint(0, 2), result))
                evs = [("start", "開始學習", t), ("explain", "讀故事：第一章", t + datetime.timedelta(minutes=3)),
                       ("explain", "讀故事：第二章", t + datetime.timedelta(minutes=6)),
                       ("demo", "看完故事影片", t + datetime.timedelta(minutes=10)),
                       ("quiz", "開始測驗（12 題）", t + datetime.timedelta(minutes=12))]
                m = 13
                for _ in range(rnd.randint(1, 3)):
                    em = rnd.choice(DEMO_ERRORS)
                    evs.append(("error", em, t + datetime.timedelta(minutes=m)))
                    m += 2
                    attempts += 1
                if result == "passed":
                    okn = rnd.randint(10, 12)
                    evs.append(("submit", "交卷：答對 %d／12 題（通過）" % okn, t + datetime.timedelta(minutes=m)))
                    evs.append(("pass", "通過本單元", t + datetime.timedelta(minutes=m, seconds=5)))
                    db.exec("INSERT INTO pc_quiz (uid, lesson, session_id, ok, total, score, passed, at, demo) VALUES (%s,%s,%s,%s,12,%s,1,%s,1)",
                            (uid, lid, sid, okn, round(okn * 100 / 12), t + datetime.timedelta(minutes=m)))
                    attempts += 1
                else:
                    okn = rnd.randint(6, 9)
                    evs.append(("submit", "交卷：答對 %d／12 題（未通過）" % okn, t + datetime.timedelta(minutes=m)))
                    evs.append(("fail", "未達 80 分", t + datetime.timedelta(minutes=m, seconds=5)))
                    db.exec("INSERT INTO pc_quiz (uid, lesson, session_id, ok, total, score, passed, at, demo) VALUES (%s,%s,%s,%s,12,%s,0,%s,1)",
                            (uid, lid, sid, okn, round(okn * 100 / 12), t + datetime.timedelta(minutes=m)))
                    attempts += 1
                db.exec_many("INSERT INTO pc_event (uid, session_id, lesson, kind, content, at, demo) VALUES (%s,%s,%s,%s,%s,%s,1)",
                             [(uid, sid, lid, k2, c, at) for k2, c, at in evs])
                n_ev += len(evs)
                secs_total += secs
            db.exec("INSERT INTO pc_progress (uid, lesson, status, stage, attempts, asks, seconds, started_at, passed_at, demo) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,1)",
                    (uid, lid, "passed" if passed else "learning", "quiz", attempts, asks, secs_total,
                     t - datetime.timedelta(days=1), t if passed else None))
        # 學科模擬考：每位學員幾次，分數慢慢進步
        for j in range(max(1, n_pass // 2)):
            ok = min(80, 40 + n_pass * 3 + j * 6 + rnd.randint(0, 6))
            db.exec("INSERT INTO pc_written (uid, mode, ok, total, score, seconds, wrong, at, demo) VALUES (%s,%s,%s,80,%s,%s,'{}',%s,1)",
                    (uid, "模擬考", ok, round(ok * 100 / 80), rnd.randint(2400, 5400), now - datetime.timedelta(days=n_pass - j, hours=rnd.randint(1, 8))))
    return dict(users=len(DEMO_USERS), events=n_ev)


def clear_demo(db):
    uids = [r["uid"] for r in db.rows("SELECT uid FROM sys_user WHERE demo=1")]
    for tbl in ("pc_event", "pc_session", "pc_progress", "pc_exercise", "pc_quiz", "pc_written"):
        db.exec("DELETE FROM %s WHERE demo=1" % tbl)
    for u in uids:
        for tbl in ("pc_draft", "pc_pref", "pc_snippet", "pc_event", "pc_session", "pc_progress", "pc_exercise", "pc_quiz",
                    "pc_written", "sys_user_perm"):
            db.exec("DELETE FROM %s WHERE uid=%%s" % tbl, (u,))
    db.exec("DELETE FROM sys_user WHERE demo=1")
    return len(uids)
