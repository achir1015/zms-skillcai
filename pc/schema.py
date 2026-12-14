"""資料表定義（唯一來源）：建表 SQL 與欄位中文說明。

資料庫 zms_skillcai：使用者、權限、操作紀錄、每單元進度、學習紀錄（讀故事、看分鏡、測驗、答錯的評審題號）、
測驗成績、讀到哪裡、製作工作室重畫的分鏡背景。單元內容在網頁的 assets/units/*.json（線上版、手機版共用），資料庫只放紀錄。
"""

# (表名, 中文名稱, [(欄位, SQL 型別與屬性, 中文說明)], 其他限制)
TABLES = [
    ("sys_meta", "系統參數", [
        ("k", "VARCHAR(40) NOT NULL PRIMARY KEY", "參數代號"),
        ("v", "TEXT", "參數值")], []),
    ("sys_company", "單位設定（單一公司／學校）", [
        ("id", "INT NOT NULL PRIMARY KEY", "固定 1"),
        ("name", "VARCHAR(120) NOT NULL DEFAULT ''", "單位名稱（印在學習報告上）"),
        ("out_dir", "VARCHAR(400) NOT NULL DEFAULT ''", "匯出檔案存放資料夾（空白＝文件\\資料助秘技術士動漫）"),
        ("ai_key", "VARCHAR(300) NOT NULL DEFAULT ''", "單位共用的 Claude API 金鑰（學員沒填自己的金鑰時使用）"),
        ("ai_model", "VARCHAR(60) NOT NULL DEFAULT ''", "AI 模型（空白＝預設）")], []),
    ("sys_user", "使用者", [
        ("uid", "VARCHAR(30) NOT NULL PRIMARY KEY", "帳號"),
        ("name", "VARCHAR(60) NOT NULL", "姓名"),
        ("pw_hash", "VARCHAR(200) NOT NULL", "密碼雜湊（PBKDF2）"),
        ("role", "VARCHAR(30) NOT NULL DEFAULT ''", "角色範本"),
        ("dept", "VARCHAR(30) NOT NULL DEFAULT ''", "班級／部門"),
        ("is_admin", "TINYINT NOT NULL DEFAULT 0", "系統管理員"),
        ("active", "TINYINT NOT NULL DEFAULT 1", "啟用"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例帳號（可一鍵清除）"),
        ("last_login", "DATETIME NULL", "最近登入"),
        ("created_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "建立時間")], []),
    ("sys_user_perm", "使用者權限", [
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("func", "VARCHAR(10) NOT NULL", "功能代號"),
        ("lvl", "TINYINT NOT NULL DEFAULT 0", "等級 0 無、1 使用、2 維護")], ["PRIMARY KEY (uid, func)"]),
    ("sys_audit_log", "操作紀錄", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "使用者"),
        ("action", "VARCHAR(30) NOT NULL", "動作"),
        ("target", "VARCHAR(80) NOT NULL DEFAULT ''", "對象"),
        ("detail", "TEXT", "內容")], ["KEY ix_at (at)"]),
    ("pc_progress", "每單元學習進度", [
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("lesson", "VARCHAR(10) NOT NULL", "課程代號"),
        ("status", "VARCHAR(10) NOT NULL DEFAULT 'learning'", "learning 學習中、passed 已通過"),
        ("stage", "VARCHAR(10) NOT NULL DEFAULT 'explain'", "目前階段：explain 講解、demo 示範、quiz 測驗"),
        ("attempts", "INT NOT NULL DEFAULT 0", "送出評分次數"),
        ("asks", "INT NOT NULL DEFAULT 0", "發問次數"),
        ("seconds", "INT NOT NULL DEFAULT 0", "累計上課秒數（不含暫停）"),
        ("started_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "第一次上這課"),
        ("passed_at", "DATETIME NULL", "通過時間"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["PRIMARY KEY (uid, lesson)"]),
    ("pc_session", "上課紀錄（每次上課一筆）", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("lesson", "VARCHAR(10) NOT NULL", "課程代號"),
        ("started_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "開始"),
        ("ended_at", "DATETIME NULL", "結束（下課、通過或關閉程式）"),
        ("seconds", "INT NOT NULL DEFAULT 0", "實際上課秒數（不含暫停休息）"),
        ("pauses", "INT NOT NULL DEFAULT 0", "暫停休息次數"),
        ("result", "VARCHAR(10) NOT NULL DEFAULT ''", "passed 通過、break 暫時下課、空白＝進行中"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_uid (uid, started_at)"]),
    ("pc_event", "上課過程（講解、示範動畫、實作步驟、操作錯誤、發問、提示、測驗結果）", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("session_id", "BIGINT NOT NULL DEFAULT 0", "上課紀錄"),
        ("lesson", "VARCHAR(10) NOT NULL", "課程代號"),
        ("kind", "VARCHAR(12) NOT NULL", "start 開始、explain 講解、demo 示範動畫、quiz 出題、mcp 佈置練習環境、step 完成步驟、task 實作完成、retry 重新開始、error 操作錯誤、ask 發問、hint 助秘提示、submit 測驗結果、pass 通過、fail 未通過、pause 暫停、resume 繼續、leave 下課"),
        ("content", "TEXT", "內容（發問的問題、提示內容、錯誤訊息…）"),
        ("detail", "MEDIUMTEXT", "細節（JSON：程式碼、評分結果）"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_uid (uid, at)", "KEY ix_lesson (uid, lesson, at)"]),
    ("pc_exercise", "出過的題目（避免重複考同一題）", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("lesson", "VARCHAR(10) NOT NULL", "課程代號"),
        ("source", "VARCHAR(10) NOT NULL DEFAULT 'builtin'", "builtin 內建題目範本變化、ai AI 助秘出題"),
        ("variant", "VARCHAR(40) NOT NULL DEFAULT ''", "題目變化代號"),
        ("title", "VARCHAR(200) NOT NULL DEFAULT ''", "題目名稱"),
        ("data", "MEDIUMTEXT", "題目內容（JSON：情境、操作步驟、提示）"),
        ("passed", "TINYINT NOT NULL DEFAULT 0", "是否已通過"),
        ("created_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "出題時間"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_uid (uid, lesson)"]),
    ("pc_draft", "暫停或下課時的進度（下次從這裡繼續）", [
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("lesson", "VARCHAR(10) NOT NULL", "課程代號"),
        ("stage", "VARCHAR(10) NOT NULL DEFAULT 'explain'", "階段"),
        ("step", "INT NOT NULL DEFAULT 0", "講解第幾段"),
        ("exercise_id", "BIGINT NOT NULL DEFAULT 0", "目前題目"),
        ("code", "MEDIUMTEXT", "做到一半的虛擬電腦狀態（JSON）"),
        ("chat", "MEDIUMTEXT", "和助秘的對話（JSON）"),
        ("updated_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP", "最後儲存")],
     ["PRIMARY KEY (uid, lesson)"]),
    ("pc_snippet", "範例實驗室：自己存的程式", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("title", "VARCHAR(120) NOT NULL", "名稱"),
        ("code", "MEDIUMTEXT", "程式"),
        ("stdin", "TEXT", "輸入資料"),
        ("updated_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP", "最後修改")],
     ["KEY ix_uid (uid)"]),
    ("pc_quiz", "測驗成績（每次交卷一筆）", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("lesson", "VARCHAR(10) NOT NULL", "單元代號"),
        ("session_id", "BIGINT NOT NULL DEFAULT 0", "學習紀錄"),
        ("ok", "INT NOT NULL DEFAULT 0", "答對題數"),
        ("total", "INT NOT NULL DEFAULT 0", "總題數"),
        ("score", "INT NOT NULL DEFAULT 0", "分數（0～100）"),
        ("passed", "TINYINT NOT NULL DEFAULT 0", "是否通過"),
        ("detail", "MEDIUMTEXT", "每題作答（JSON：原題號、選的選項、對錯）"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "交卷時間"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_uid (uid, lesson, at)"]),
    ("pc_written", "學科線上測驗成績（模擬考、單元練習，每次交卷一筆）", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("mode", "VARCHAR(30) NOT NULL", "模擬考／單元練習 NN"),
        ("ok", "INT NOT NULL DEFAULT 0", "答對題數"),
        ("total", "INT NOT NULL DEFAULT 0", "總題數"),
        ("score", "INT NOT NULL DEFAULT 0", "分數（0～100）"),
        ("seconds", "INT NOT NULL DEFAULT 0", "作答秒數"),
        ("wrong", "TEXT", "各學科單元答錯題數（JSON）"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "交卷時間"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_uid (uid, at)"]),
    ("ac_scene_image", "製作工作室：重畫的分鏡背景圖", [
        ("lesson", "VARCHAR(10) NOT NULL", "單元代號"),
        ("scene", "VARCHAR(10) NOT NULL", "分鏡代號"),
        ("file", "VARCHAR(200) NOT NULL", "圖檔（資料夾 scenes/ 底下）"),
        ("engine", "VARCHAR(20) NOT NULL DEFAULT ''", "comfyui 自己電腦、horde 免費雲端"),
        ("prompt", "TEXT", "畫圖的提示詞"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "製作者"),
        ("updated_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP", "最後修改")],
     ["PRIMARY KEY (lesson, scene)"]),
    ("pc_pref", "個人偏好（AI 金鑰、教學是否看過等）", [
        ("uid", "VARCHAR(30) NOT NULL PRIMARY KEY", "帳號"),
        ("data", "TEXT", "設定（JSON）")], []),
]


def ddl():
    out = []
    for name, title, cols, extra in TABLES:
        body = ["  `%s` %s COMMENT '%s'" % (c, t, d.replace("'", "''")) for c, t, d in cols]
        body += ["  " + x for x in extra]
        out.append("CREATE TABLE IF NOT EXISTS `%s` (\n%s\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 "
                   "COLLATE=utf8mb4_bin COMMENT='%s'" % (name, ",\n".join(body), title.replace("'", "''")))
    return out
