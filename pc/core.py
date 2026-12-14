"""服務層：登入與權限、使用者、操作紀錄、單位設定、AI 設定、學習進度、上課紀錄、出題、草稿、範例實驗室。

所有規則都在服務層檢查（畫面只負責顯示），MCP 出題伺服器也共用同一套。
"""
import datetime
import json

from . import passwords
from .seed import FUNC_NAMES, FUNCS, LEVEL_NAMES, ROLES


class BizError(Exception):
    """可以直接顯示給使用者看的錯誤。"""


class Base:
    def __init__(self, db):
        self.db = db
        self.user = None
        self.perms = {}

    # ================================================================ 登入、權限、紀錄
    @property
    def uid(self):
        return self.user["uid"] if self.user else ""

    def has_users(self) -> bool:
        return bool(self.db.value("SELECT COUNT(*) FROM sys_user"))

    def login(self, uid, pw):
        u = self.db.row("SELECT * FROM sys_user WHERE uid=%s", ((uid or "").strip(),))
        if not u or not passwords.verify(pw, u["pw_hash"]):
            self.db.exec("INSERT INTO sys_audit_log (uid, action, detail) VALUES (%s, 'login_fail', '')", (uid or "",))
            raise BizError("帳號或密碼錯誤")
        if not u["active"]:
            raise BizError("此帳號已停用，請洽系統管理員")
        self.user = u
        self.perms = {r["func"]: r["lvl"] for r in self.db.rows("SELECT func, lvl FROM sys_user_perm WHERE uid=%s",
                                                                 (u["uid"],))}
        self.db.exec("UPDATE sys_user SET last_login=NOW() WHERE uid=%s", (u["uid"],))
        self.log("login", u["uid"])
        return u

    def logout(self):
        if self.user:
            self.log("logout", self.uid)
        self.user, self.perms = None, {}

    def level(self, func) -> int:
        if not self.user:
            return 0
        if self.user["is_admin"]:
            return 2
        return int(self.perms.get(func, 0))

    def can(self, func, lvl=1) -> bool:
        return self.level(func) >= lvl

    def need(self, func, lvl=2):
        if not self.can(func, lvl):
            raise BizError("您沒有「%s」的%s權限" % (FUNC_NAMES.get(func, func), LEVEL_NAMES.get(lvl, "")))

    def log(self, action, target="", detail=""):
        try:
            self.db.exec("INSERT INTO sys_audit_log (uid, action, target, detail) VALUES (%s, %s, %s, %s)",
                         (self.uid, action, str(target)[:80], str(detail)[:1000]))
        except Exception:
            pass

    # ================================================================ 使用者
    def users(self):
        rows = self.db.rows("SELECT uid, name, role, dept, is_admin, active, demo, last_login FROM sys_user ORDER BY demo, uid")
        perms = self.db.rows("SELECT uid, func, lvl FROM sys_user_perm")
        for u in rows:
            u["perms"] = {p["func"]: p["lvl"] for p in perms if p["uid"] == u["uid"]}
        return rows

    def user_options(self):
        return [(r["uid"], r["name"]) for r in
                self.db.rows("SELECT uid, name FROM sys_user WHERE active=1 ORDER BY uid")]

    def create_first_admin(self, uid, name, pw):
        if self.has_users():
            raise BizError("系統已有使用者")
        self._check_new_password(pw)
        self._insert_user(uid, name, pw, "系統管理員", True)

    def save_user(self, uid, name, role, is_admin, active, perms, pw=None, is_new=False, dept=""):
        self.need("SYS")
        uid = (uid or "").strip()
        if not uid or not (name or "").strip():
            raise BizError("帳號與姓名必填")
        if is_new:
            if self.db.value("SELECT 1 FROM sys_user WHERE uid=%s", (uid,)):
                raise BizError("帳號 %s 已存在" % uid)
            self._check_new_password(pw)
            self._insert_user(uid, name, pw, role, is_admin, perms, dept)
        else:
            if uid == self.uid and (not is_admin or not active) and self.user["is_admin"]:
                raise BizError("不能取消自己的管理員身分或停用自己")
            if (not is_admin or not active) and not self.db.value(
                    "SELECT COUNT(*) FROM sys_user WHERE is_admin=1 AND active=1 AND uid<>%s", (uid,)):
                raise BizError("至少要保留一位啟用中的系統管理員")
            self.db.exec("UPDATE sys_user SET name=%s, role=%s, dept=%s, is_admin=%s, active=%s WHERE uid=%s",
                         (name.strip(), role, dept or "", int(bool(is_admin)), int(bool(active)), uid))
            self._write_perms(uid, perms)
            if pw:
                self._check_new_password(pw)
                self.db.exec("UPDATE sys_user SET pw_hash=%s WHERE uid=%s", (passwords.make(pw), uid))
        self.log("user_save", uid, json.dumps({"role": role, "admin": bool(is_admin), "perms": perms},
                                               ensure_ascii=False))

    def _insert_user(self, uid, name, pw, role, is_admin, perms=None, dept=""):
        uid = (uid or "").strip()
        if not uid:
            raise BizError("請輸入帳號")
        self.db.exec("INSERT INTO sys_user (uid, name, pw_hash, role, dept, is_admin) VALUES (%s, %s, %s, %s, %s, %s)",
                     (uid, (name or uid).strip(), passwords.make(pw), role, dept or "", int(bool(is_admin))))
        self._write_perms(uid, perms if perms is not None else ROLES.get(role, {}))

    def _write_perms(self, uid, perms):
        self.db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (uid,))
        self.db.exec_many("INSERT INTO sys_user_perm (uid, func, lvl) VALUES (%s, %s, %s)",
                          [(uid, f, int((perms or {}).get(f, 0))) for f, _, _ in FUNCS])

    @staticmethod
    def _check_new_password(pw):
        if len(pw or "") < 6:
            raise BizError("密碼至少 6 個字")

    def change_password(self, old, new):
        if not passwords.verify(old, self.db.value("SELECT pw_hash FROM sys_user WHERE uid=%s", (self.uid,))):
            raise BizError("舊密碼不正確")
        self._check_new_password(new)
        self.db.exec("UPDATE sys_user SET pw_hash=%s WHERE uid=%s", (passwords.make(new), self.uid))
        self.log("password", self.uid)

    def delete_user(self, uid):
        self.need("SYS")
        if uid == self.uid:
            raise BizError("不能刪除自己")
        if self.db.value("SELECT 1 FROM sys_audit_log WHERE uid=%s AND action NOT IN ('login','logout','login_fail') "
                         "LIMIT 1", (uid,)):
            raise BizError("此帳號已有操作紀錄，請改為「停用」以保留稽核軌跡")
        self.db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (uid,))
        self.db.exec("DELETE FROM sys_user WHERE uid=%s", (uid,))
        self.log("user_delete", uid)

    def audit(self, limit=500, uid="", target=""):
        where, args = [], []
        if uid:
            where.append("uid=%s")
            args.append(uid)
        if target:
            where.append("target LIKE %s")
            args.append("%" + target + "%")
        sql = "SELECT * FROM sys_audit_log%s ORDER BY id DESC LIMIT %%s" % (
            (" WHERE " + " AND ".join(where)) if where else "")
        return self.db.rows(sql, tuple(args) + (limit,))


    # ================================================================ 單位設定、AI 設定
    def company(self):
        return self.db.row("SELECT * FROM sys_company WHERE id=1") or {}

    def save_company(self, name=None, out_dir=None):
        self.need("SYS")
        vals = {}
        if name is not None:
            vals["name"] = (name or "").strip()[:120]
        if out_dir is not None:
            vals["out_dir"] = (out_dir or "").strip()[:400]
        if vals:
            self.db.exec("UPDATE sys_company SET %s WHERE id=1" % ", ".join("%s=%%s" % k for k in vals),
                         tuple(vals.values()))
        self.log("company", "", json.dumps(vals, ensure_ascii=False))

    @staticmethod
    def _mask(k):
        return (k[:7] + "…" + k[-4:]) if len(k or "") > 14 else ("已設定" if k else "")

    def ai_settings(self):
        c = self.company()
        mine = (self.pref().get("ai_key") or "").strip()
        return dict(company_key=self._mask(c.get("ai_key") or ""), my_key=self._mask(mine),
                    model=c.get("ai_model") or "", can_edit=self.can("AI", 2),
                    ready=bool(mine or c.get("ai_key")))

    def save_ai(self, my_key=None, company_key=None, model=None):
        if my_key is not None:
            self.pref({"ai_key": my_key.strip()[:300]})
            self.log("ai_key_mine", self.uid, "清除" if not my_key.strip() else "設定")
        if company_key is not None or model is not None:
            self.need("AI", 2)
            if company_key is not None:
                self.db.exec("UPDATE sys_company SET ai_key=%s WHERE id=1", (company_key.strip()[:300],))
            if model is not None:
                self.db.exec("UPDATE sys_company SET ai_model=%s WHERE id=1", (model.strip()[:60],))
            self.log("ai_company", "", "金鑰%s 模型 %s" % ("已變更" if company_key is not None else "不變", model))
        return self.ai_settings()

    def ai_config(self):
        """實際呼叫 AI 用的金鑰與模型（個人金鑰優先，其次單位共用金鑰）。"""
        c = self.company()
        key = (self.pref().get("ai_key") or "").strip() or (c.get("ai_key") or "").strip()
        return key, (c.get("ai_model") or "").strip()

    def out_dir(self):
        import os
        d = (self.company().get("out_dir") or "").strip()
        if not d:
            docs = os.path.join(os.path.expanduser("~"), "Documents")
            od = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents")
            if os.path.isdir(od) and not os.path.isdir(docs):
                docs = od
            d = os.path.join(docs, "資料助秘技術士動漫")
        os.makedirs(d, exist_ok=True)
        return d

    # ================================================================ 學習進度
    def _who(self, uid):
        """要看別人的紀錄需要「學習紀錄」維護等級（老師）。"""
        uid = uid or self.uid
        if uid != self.uid:
            self.need("RPT", 2)
        return uid

    @staticmethod
    def _fmt(d):
        return d.strftime("%Y-%m-%d %H:%M") if d else ""

    def progress(self, uid=""):
        uid = self._who(uid)
        out = {}
        for r in self.db.rows("SELECT * FROM pc_progress WHERE uid=%s", (uid,)):
            out[r["lesson"]] = dict(status=r["status"], stage=r["stage"], attempts=r["attempts"], asks=r["asks"],
                                    seconds=r["seconds"], started_at=self._fmt(r["started_at"]),
                                    passed_at=self._fmt(r["passed_at"]))
        return out

    def _unlocked(self, lid):
        """術科單元彼此獨立，不用依序解鎖（只檢查單元存在）。"""
        from . import course
        if not course.lesson(lid):
            raise BizError("找不到這個單元")
        return True

    def lesson_open(self, lid):
        """開始上課：建立（或沿用）進度、開一筆上課紀錄，回傳上次停下來的地方。"""
        self.need("LEARN", 1)
        if not self._unlocked(lid):
            raise BizError("找不到這個單元")
        self.db.exec("INSERT IGNORE INTO pc_progress (uid, lesson) VALUES (%s, %s)", (self.uid, lid))
        # 上次沒正常結束的上課紀錄（例如直接關程式）先收尾
        self.db.exec("UPDATE pc_session SET ended_at=NOW(), result='break' WHERE uid=%s AND ended_at IS NULL",
                     (self.uid,))
        sid = self.db.exec("INSERT INTO pc_session (uid, lesson) VALUES (%s, %s)", (self.uid, lid))
        d = self.db.row("SELECT * FROM pc_draft WHERE uid=%s AND lesson=%s", (self.uid, lid))
        draft = None
        if d:
            draft = dict(stage=d["stage"], step=d["step"], exercise_id=d["exercise_id"], code=d["code"] or "",
                         chat=json.loads(d["chat"] or "[]"), updated_at=self._fmt(d["updated_at"]))
        self.event(sid, lid, "start", "繼續上課" if draft else "開始上課")
        return dict(session_id=sid, draft=draft, exercise=None, progress=self.progress().get(lid))

    EVENT_KINDS = ("start", "explain", "demo", "quiz", "mcp", "step", "task", "retry", "run", "error", "ask", "hint",
                   "submit", "pass", "fail", "pause", "resume", "leave", "aiexplain", "video")

    def event(self, sid, lid, kind, content="", detail=None):
        if kind not in self.EVENT_KINDS:
            raise BizError("紀錄種類不正確")
        self.db.exec("INSERT INTO pc_event (uid, session_id, lesson, kind, content, detail) VALUES (%s,%s,%s,%s,%s,%s)",
                     (self.uid, int(sid or 0), lid, kind, str(content or "")[:4000],
                      json.dumps(detail, ensure_ascii=False)[:200000] if detail else None))
        if kind == "ask":
            self.db.exec("UPDATE pc_progress SET asks=asks+1 WHERE uid=%s AND lesson=%s", (self.uid, lid))
        elif kind == "submit":
            self.db.exec("UPDATE pc_progress SET attempts=attempts+1 WHERE uid=%s AND lesson=%s", (self.uid, lid))
        elif kind == "pause":
            self.db.exec("UPDATE pc_session SET pauses=pauses+1 WHERE id=%s AND uid=%s", (int(sid or 0), self.uid))

    def tick(self, sid, lid, seconds, stage=None):
        """畫面每隔一段時間回報實際上課秒數（暫停時不算）。"""
        s = max(0, min(600, int(seconds or 0)))
        if s:
            self.db.exec("UPDATE pc_session SET seconds=seconds+%s WHERE id=%s AND uid=%s", (s, int(sid), self.uid))
            self.db.exec("UPDATE pc_progress SET seconds=seconds+%s WHERE uid=%s AND lesson=%s", (s, self.uid, lid))
        if stage in self.STAGES:
            self.db.exec("UPDATE pc_progress SET stage=%s WHERE uid=%s AND lesson=%s", (stage, self.uid, lid))

    def session_end(self, sid, lid, result="break"):
        self.db.exec("UPDATE pc_session SET ended_at=NOW(), result=%s WHERE id=%s AND uid=%s AND ended_at IS NULL",
                     (result if result in ("passed", "break") else "break", int(sid), self.uid))

    STAGES = ("explain", "demo", "quiz", "book", "anime", "slides")

    def draft_save(self, lid, stage="book", step=0, exercise_id=0, code="", chat=None):
        self.db.exec("REPLACE INTO pc_draft (uid, lesson, stage, step, exercise_id, code, chat) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                     (self.uid, lid, stage if stage in self.STAGES else "book", int(step or 0),
                      int(exercise_id or 0), (code or "")[:4000000], json.dumps((chat or [])[-60:], ensure_ascii=False)))

    def resume_point(self):
        """首頁「繼續上課」：最近一次有草稿或學習中的課。"""
        d = self.db.row("SELECT lesson, stage, updated_at FROM pc_draft WHERE uid=%s ORDER BY updated_at DESC LIMIT 1",
                        (self.uid,))
        if d and self.db.value("SELECT status FROM pc_progress WHERE uid=%s AND lesson=%s", (self.uid, d["lesson"])) != "passed":
            return dict(lesson=d["lesson"], stage=d["stage"], at=self._fmt(d["updated_at"]))
        return None

    # ================================================================ 測驗
    def quiz_done(self, sid, lid, ok, total, detail=None, wrong=()):
        """交卷：題目在畫面上打亂順序與批改，這裡記錄成績與答錯的評審題號；答對率達標就通過。"""
        from . import course
        self.need("LEARN", 1)
        ok, total = int(ok or 0), int(total or 0)
        if total <= 0 or ok < 0 or ok > total:
            raise BizError("測驗成績不正確")
        rate = course.load()["pass_rate"]
        passed = ok >= -(-total * rate // 1)
        score = round(ok * 100 / total)
        for w in list(wrong or [])[:40]:
            self.event(sid, lid, "error", str(w)[:400])
        self.event(sid, lid, "submit", "交卷：答對 %d／%d 題（%s）" % (ok, total, "通過" if passed else "未通過"),
                   {"score": score, "detail": detail})
        self.db.exec("INSERT INTO pc_quiz (uid, lesson, session_id, ok, total, score, passed, detail) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                     (self.uid, lid, int(sid or 0), ok, total, score, int(passed), json.dumps(detail or [], ensure_ascii=False)[:60000]))
        out = {"passed": bool(passed), "score": score}
        if passed:
            out["next"] = self.lesson_pass(sid, lid)
        else:
            self.event(sid, lid, "fail", "未達 %d 分" % round(rate * 100))
        return out

    def quiz_history(self, uid="", lid=""):
        uid = self._who(uid)
        rows = self.db.rows("SELECT lesson, ok, total, score, passed, at FROM pc_quiz WHERE uid=%s" + (" AND lesson=%s" if lid else "") +
                            " ORDER BY at DESC LIMIT 200", (uid, lid) if lid else (uid,))
        for r in rows:
            r["at"] = self._fmt(r["at"])
        return rows

    def written_done(self, mode, ok, total, score, seconds=0, wrong=None):
        """學科線上測驗交卷（題目與批改在畫面上做）。"""
        self.need("LEARN", 1)
        ok, total = int(ok or 0), int(total or 0)
        if total <= 0 or ok < 0 or ok > total:
            raise BizError("測驗成績不正確")
        self.db.exec("INSERT INTO pc_written (uid, mode, ok, total, score, seconds, wrong) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                     (self.uid, str(mode or "")[:30], ok, total, round(ok * 100 / total), int(seconds or 0),
                      json.dumps(wrong or {}, ensure_ascii=False)[:4000]))
        self.log("written_done", "%s %d/%d" % (mode, ok, total))
        return {"score": round(ok * 100 / total)}

    def written_history(self, uid=""):
        uid = self._who(uid)
        rows = self.db.rows("SELECT mode, ok, total, score, seconds, at FROM pc_written WHERE uid=%s ORDER BY at DESC LIMIT 100", (uid,))
        for r in rows:
            r["at"] = self._fmt(r["at"])
        return rows[::-1]

    def lesson_pass(self, sid, lid):
        self.db.exec("UPDATE pc_progress SET status='passed', passed_at=COALESCE(passed_at, NOW()) WHERE uid=%s AND lesson=%s",
                     (self.uid, lid))
        self.event(sid, lid, "pass", "通過本單元")
        self.session_end(sid, lid, "passed")
        self.db.exec("DELETE FROM pc_draft WHERE uid=%s AND lesson=%s", (self.uid, lid))
        self.log("lesson_pass", lid)
        from . import course
        n = course.next_lesson(lid)
        return n["id"] if n else ""

    # ================================================================ 學習紀錄
    def sessions(self, uid="", lesson="", days=0, limit=300):
        uid = self._who(uid)
        where, args = ["uid=%s"], [uid]
        if lesson:
            where.append("lesson=%s")
            args.append(lesson)
        if days:
            where.append("started_at >= %s")
            args.append(datetime.datetime.now() - datetime.timedelta(days=int(days)))
        rows = self.db.rows("SELECT s.*, (SELECT COUNT(*) FROM pc_event e WHERE e.session_id=s.id AND e.kind='ask') AS asks, "
                            "(SELECT COUNT(*) FROM pc_event e WHERE e.session_id=s.id AND e.kind='error') AS errors, "
                            "(SELECT COUNT(*) FROM pc_event e WHERE e.session_id=s.id AND e.kind='hint') AS hints "
                            "FROM pc_session s WHERE %s ORDER BY started_at DESC LIMIT %%s" % " AND ".join(where),
                            tuple(args) + (int(limit),))
        for r in rows:
            r["started_at"], r["ended_at"] = self._fmt(r["started_at"]), self._fmt(r["ended_at"])
        return rows

    def events(self, uid="", lesson="", session_id=0, kinds=None, limit=500):
        uid = self._who(uid)
        where, args = ["uid=%s"], [uid]
        if lesson:
            where.append("lesson=%s")
            args.append(lesson)
        if session_id:
            where.append("session_id=%s")
            args.append(int(session_id))
        if kinds:
            where.append("kind IN (%s)" % ",".join(["%s"] * len(kinds)))
            args += list(kinds)
        rows = self.db.rows("SELECT id, session_id, lesson, kind, content, at FROM pc_event WHERE %s "
                            "ORDER BY at DESC, id DESC LIMIT %%s" % " AND ".join(where), tuple(args) + (int(limit),))
        for r in rows:
            r["at"] = r["at"].strftime("%Y-%m-%d %H:%M:%S")
        return rows

    def summary(self, uid=""):
        uid = self._who(uid)
        tot = self.db.row("SELECT COUNT(*) AS n, COALESCE(SUM(seconds),0) AS secs FROM pc_session WHERE uid=%s", (uid,))
        cnt = {r["kind"]: int(r["n"]) for r in self.db.rows(
            "SELECT kind, COUNT(*) AS n FROM pc_event WHERE uid=%s GROUP BY kind", (uid,))}
        daily = self.db.rows("SELECT DATE(started_at) AS d, SUM(seconds) AS secs FROM pc_session WHERE uid=%s AND started_at >= %s "
                             "GROUP BY DATE(started_at) ORDER BY d", (uid, datetime.datetime.now() - datetime.timedelta(days=30)))
        for d in daily:
            d["d"], d["secs"] = d["d"].strftime("%m/%d"), int(d["secs"] or 0)
        last = self.db.row("SELECT started_at FROM pc_session WHERE uid=%s ORDER BY started_at DESC LIMIT 1", (uid,))
        u = self.db.row("SELECT uid, name, dept FROM sys_user WHERE uid=%s", (uid,))
        return dict(user=u, sessions=int(tot["n"]), seconds=int(tot["secs"]), counts=cnt, daily=daily,
                    progress=self.progress(uid), last=self._fmt(last["started_at"]) if last else "")

    def class_overview(self, dept=""):
        """老師看全班：每位學員通過幾課、目前在哪一課、發問與錯誤次數、最近上課。"""
        self.need("RPT", 2)
        args, sql = [], ("SELECT u.uid, u.name, u.dept, u.demo, "
                         "(SELECT COUNT(*) FROM pc_progress p WHERE p.uid=u.uid AND p.status='passed') AS passed, "
                         "(SELECT p.lesson FROM pc_progress p WHERE p.uid=u.uid AND p.status='learning' ORDER BY p.started_at DESC LIMIT 1) AS cur, "
                         "(SELECT COALESCE(SUM(seconds),0) FROM pc_session s WHERE s.uid=u.uid) AS secs, "
                         "(SELECT COUNT(*) FROM pc_event e WHERE e.uid=u.uid AND e.kind='ask') AS asks, "
                         "(SELECT COUNT(*) FROM pc_event e WHERE e.uid=u.uid AND e.kind='error') AS errors, "
                         "(SELECT MAX(started_at) FROM pc_session s WHERE s.uid=u.uid) AS last "
                         "FROM sys_user u WHERE u.active=1")
        if dept:
            sql += " AND u.dept=%s"
            args.append(dept)
        rows = self.db.rows(sql + " ORDER BY passed DESC, u.uid", tuple(args))
        for r in rows:
            r["last"], r["secs"] = self._fmt(r["last"]), int(r["secs"] or 0)
        return rows

    def depts(self):
        return [r["dept"] for r in self.db.rows("SELECT DISTINCT dept FROM sys_user WHERE dept<>'' ORDER BY dept")]

    def reset_lesson(self, uid, lid):
        """老師幫學員重設某一課（重新學習）。"""
        self.need("RPT", 2)
        self.db.exec("DELETE FROM pc_progress WHERE uid=%s AND lesson=%s", (uid, lid))
        self.db.exec("DELETE FROM pc_draft WHERE uid=%s AND lesson=%s", (uid, lid))
        self.log("lesson_reset", uid, lid)

    # ================================================================ 虛擬範例
    def demo_make(self):
        self.need("SYS")
        from . import course
        from .seed import make_demo
        r = make_demo(self.db, [L["id"] for L in course.load()["lessons"]])
        self.log("demo_make", "", json.dumps(r))
        return r

    def demo_clear(self):
        self.need("SYS")
        from .seed import clear_demo
        n = clear_demo(self.db)
        self.log("demo_clear", "", str(n))
        return n

    # ================================================================ 個人偏好
    def pref(self, patch=None):
        r = self.db.row("SELECT data FROM pc_pref WHERE uid=%s", (self.uid,))
        cur = json.loads(r["data"]) if r and r["data"] else {}
        if patch:
            cur.update(patch)
            self.db.exec("REPLACE INTO pc_pref (uid, data) VALUES (%s, %s)", (self.uid, json.dumps(cur, ensure_ascii=False)))
        return cur
