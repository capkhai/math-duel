"""Lưu trữ MathDuel (SQLite, thư viện chuẩn): ngân hàng câu, người dùng, phiên test xếp hạng, trận PvP.

File DB: data/mathduel.db (không commit). Hình của câu: data/bank_figs/<qid>_<k>.png (không commit).
Mọi hàm dùng chung một kết nối + khoá, đủ cho web demo nhiều tab.
"""
import json
import os
import sqlite3
import threading
import time
import unicodedata
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("MATHDUEL_DB", os.path.join(ROOT, "data", "mathduel.db"))
FIG_DIR = os.environ.get("MATHDUEL_FIGS", os.path.join(ROOT, "data", "bank_figs"))
LOCK = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT, so_cau TEXT, phan TEXT, de TEXT, phuong_an TEXT, dap_an TEXT, line TEXT,
  topic_code TEXT, level TEXT, elo REAL, elo_ai REAL, n_attempts INTEGER DEFAULT 0, n_correct REAL DEFAULT 0,
  status TEXT,            -- approved | pending | rejected
  flag_reason TEXT, ai_answer TEXT, confidence REAL, n_figs INTEGER DEFAULT 0,
  reviewed_by TEXT, created REAL, updated REAL
);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, pw_hash TEXT, salt TEXT,
  name TEXT, role TEXT, school TEXT, elo REAL, topic_elo TEXT,
  placed INTEGER DEFAULT 0, games INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, created REAL
);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS matches (
  id TEXT PRIMARY KEY, created REAL, p1 INTEGER, p2 TEXT, p1_name TEXT, p2_name TEXT,
  points TEXT, winner TEXT, elo TEXT, n_questions INTEGER
);
CREATE TABLE IF NOT EXISTS answers (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, question_id INTEGER, context TEXT,
  answer TEXT, score REAL, seconds REAL, created REAL
);
"""

_conn = None


def conn():
    global _conn
    with LOCK:
        if _conn is None:
            os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            cols = [r[1] for r in _conn.execute("PRAGMA table_info(users)")]
            if cols and "username" not in cols:  # bảng users bản cũ (chỉ có tên, không mật khẩu): bỏ, tạo lại
                _conn.execute("DROP TABLE users")
            _conn.executescript(SCHEMA)
            qcols = [r[1] for r in _conn.execute("PRAGMA table_info(questions)")]
            for col in ("loi_giai", "loi_giai_ai"):  # lời giải trong đề / lời giải AI (sinh khi học sinh bấm xem, lưu lại)
                if col not in qcols:
                    _conn.execute("ALTER TABLE questions ADD COLUMN %s TEXT" % col)
            _conn.commit()
        return _conn


def q(sql, args=(), one=False, commit=False):
    with LOCK:
        c = conn().execute(sql, args)
        if commit:
            conn().commit()
            return c.lastrowid
        rows = [dict(r) for r in c.fetchall()]
        return (rows[0] if rows else None) if one else rows


# ---------------------------------------------------------------- người dùng + đăng nhập
import hashlib  # noqa: E402
import secrets  # noqa: E402

SESSION_DAYS = 7


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()


def create_user(username, password, name, role, school="", elo=1000.0, topic_elo=None, placed=0, games=0, wins=0):
    username = (username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", username):
        raise ValueError("tên đăng nhập 3–30 ký tự: chữ thường không dấu, số, dấu _ hoặc .")
    if len(password or "") < 6:
        raise ValueError("mật khẩu cần ít nhất 6 ký tự")
    if role not in ("student", "teacher"):
        raise ValueError("vai trò không hợp lệ")
    if q("SELECT id FROM users WHERE username=?", (username,), one=True):
        raise ValueError("tên đăng nhập đã có người dùng")
    salt = secrets.token_hex(16)
    return q("""INSERT INTO users(username, pw_hash, salt, name, role, school, elo, topic_elo, placed, games, wins, created)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
             (username, _hash(password, salt), salt, (name or username).strip()[:40], role, school, float(elo),
              json.dumps(topic_elo or {}, ensure_ascii=False), placed, games, wins, time.time()), commit=True)


def register_student(username, password, name, school=""):
    uid = create_user(username, password, name, "student", school)
    return _new_session(uid)


def _new_session(uid):
    token = secrets.token_urlsafe(32)
    q("INSERT INTO sessions(token, user_id, created) VALUES (?,?,?)", (token, uid, time.time()), commit=True)
    return {"token": token, "user": public_user(get_user(uid))}


def authenticate(username, password):
    u = q("SELECT * FROM users WHERE username=?", ((username or "").strip().lower(),), one=True)
    if not u or not secrets.compare_digest(u["pw_hash"], _hash(password or "", u["salt"])):
        raise ValueError("sai tên đăng nhập hoặc mật khẩu")
    return _new_session(u["id"])


def user_by_token(token):
    if not token:
        return None
    s = q("SELECT * FROM sessions WHERE token=?", (token,), one=True)
    if not s or time.time() - s["created"] > SESSION_DAYS * 86400:
        return None
    return get_user(s["user_id"])


def logout(token):
    q("DELETE FROM sessions WHERE token=?", (token,), commit=True)


def get_user(uid):
    return q("SELECT * FROM users WHERE id=?", (uid,), one=True)


def public_user(u):
    if not u:
        return None
    d = {k: v for k, v in dict(u).items() if k not in ("pw_hash", "salt")}
    d["topic_elo"] = json.loads(d.get("topic_elo") or "{}")
    return d


def save_user_elo(uid, elo, topic_elo, placed=None, game_result=None):
    u = get_user(uid)
    games, wins = u["games"], u["wins"]
    if game_result is not None:
        games += 1
        wins += 1 if game_result == "win" else 0
    q("UPDATE users SET elo=?, topic_elo=?, placed=COALESCE(?, placed), games=?, wins=? WHERE id=?",
      (round(elo, 1), json.dumps(topic_elo, ensure_ascii=False), placed, games, wins, uid), commit=True)


def save_match(m):
    r = m["result"]
    names = {}
    for p in m["players"]:
        names[str(p)] = (m.get("bot_name") or "Máy (bot)") if p == "bot" else get_user(int(p))["name"]
    p1, p2 = [str(p) for p in m["players"]]
    q("INSERT OR REPLACE INTO matches(id, created, p1, p2, p1_name, p2_name, points, winner, elo, n_questions) VALUES (?,?,?,?,?,?,?,?,?,?)",
      (m["id"], time.time(), int(p1), p2, names[p1], names[p2], json.dumps(r["points"]), r["winner"],
       json.dumps(r["elo"]), len(m["qids"])), commit=True)


def recent_matches(uid, limit=8):
    rows = q("SELECT * FROM matches WHERE p1=? OR p2=? ORDER BY created DESC LIMIT ?", (uid, str(uid), limit))
    out = []
    for r in rows:
        me, opp = (str(r["p1"]), r["p2"]) if str(r["p1"]) == str(uid) else (r["p2"], str(r["p1"]))
        pts, elo = json.loads(r["points"]), json.loads(r["elo"])
        out.append({"id": r["id"], "created": r["created"], "opponent": r["p2_name"] if me == str(r["p1"]) else r["p1_name"],
                    "bot": opp == "bot", "my_points": pts.get(me), "opp_points": pts.get(opp),
                    "result": "draw" if r["winner"] is None else ("win" if r["winner"] == me else "loss"),
                    "delta": (elo.get(me) or {}).get("delta")})
    return out


def leaderboard(limit=20):
    return [public_user(u) for u in q("SELECT * FROM users WHERE role='student' AND placed=1 ORDER BY elo DESC LIMIT ?", (limit,))]


# ---------------------------------------------------------------- ngân hàng câu
def _norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    return re.sub(r"\W+", "", s)


STATUS_MAP = {"approved_for_rank": "approved", "flagged_for_review": "pending", "error": "pending"}


def save_checked(source, raw_q, result, figures, uploader=""):
    """Lưu 1 câu sau kiểm duyệt. Câu trùng (duplicate_linked) hoặc đã có trong ngân hàng (cùng nội dung) thì bỏ qua."""
    status = STATUS_MAP.get((result or {}).get("status"))
    if status is None:
        return None
    line = raw_q.get("line") or ""
    key = _norm(line)
    for row in q("SELECT id, line FROM questions"):
        if _norm(row["line"]) == key:
            return None  # gộp trùng: một câu chỉ lưu một lần
    now = time.time()
    elo = result.get("elo") or {"NB": 950, "TH": 1250, "VD": 1550, "VDC": 1850}.get(result.get("level"), 1250)
    qid = q("""INSERT INTO questions(source, so_cau, phan, de, phuong_an, dap_an, line, topic_code, level, elo, elo_ai,
               status, flag_reason, ai_answer, confidence, n_figs, reviewed_by, created, updated, loi_giai)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (source, raw_q.get("so_cau"), raw_q.get("phan"), raw_q.get("de"),
             json.dumps(raw_q.get("phuong_an") or {}, ensure_ascii=False), raw_q.get("dap_an"), line,
             result.get("topic_code"), result.get("level"), float(elo), float(elo), status,
             result.get("flag_reason", ""), str(result.get("ai_answer") or "")[:500], result.get("confidence"),
             len(figures or []), "AI" if status == "approved" else "", now, now,
             (raw_q.get("loi_giai") or "").strip() or None), commit=True)
    os.makedirs(FIG_DIR, exist_ok=True)
    for k, png in enumerate(figures or []):
        with open(os.path.join(FIG_DIR, "%d_%d.png" % (qid, k)), "wb") as f:
            f.write(png)
    return qid


def fig_path(qid, k):
    p = os.path.join(FIG_DIR, "%d_%d.png" % (int(qid), int(k)))
    return p if os.path.exists(p) else None


def question_row(qid):
    return q("SELECT * FROM questions WHERE id=?", (qid,), one=True)


def public_question(row, with_answer=False):
    d = {k: row[k] for k in ("id", "so_cau", "phan", "de", "topic_code", "level", "n_figs", "source")}
    d["elo"] = round(row["elo"] or 0)
    d["phuong_an"] = json.loads(row["phuong_an"] or "{}")
    if with_answer:
        for k in ("dap_an", "status", "flag_reason", "ai_answer", "confidence", "line", "elo_ai", "reviewed_by",
                  "n_attempts", "n_correct"):
            d[k] = row[k]
    return d


def list_questions(status=None):
    if status:
        rows = q("SELECT * FROM questions WHERE status=? ORDER BY COALESCE(confidence, 0) ASC, id", (status,))
    else:
        rows = q("SELECT * FROM questions ORDER BY id DESC")
    return [public_question(r, with_answer=True) for r in rows]


def review(qid, action, teacher, topic_code=None, level=None, dap_an=None, elo=None):
    row = question_row(qid)
    if not row:
        raise ValueError("không có câu này")
    if action not in ("approve", "reject"):
        raise ValueError("action phải là approve hoặc reject")
    fields = {"status": "approved" if action == "approve" else "rejected", "reviewed_by": teacher, "updated": time.time()}
    if topic_code:
        fields["topic_code"] = topic_code
    if level:
        fields["level"] = level
        if elo is None:
            fields["elo"] = {"NB": 950, "TH": 1250, "VD": 1550, "VDC": 1850}.get(level, row["elo"])
    if elo is not None:
        fields["elo"] = float(elo)
    if dap_an:
        fields["dap_an"] = dap_an
    sets = ", ".join("%s=?" % k for k in fields)
    q("UPDATE questions SET %s WHERE id=?" % sets, tuple(fields.values()) + (qid,), commit=True)
    return public_question(question_row(qid), with_answer=True)


def has_answered(uid, qid):
    return bool(q("SELECT 1 FROM answers WHERE user_id=? AND question_id=? LIMIT 1", (uid, qid), one=True))


def save_ai_solution(qid, text):
    q("UPDATE questions SET loi_giai_ai=? WHERE id=?", (text, qid), commit=True)


def bank_stats():
    rows = q("SELECT status, topic_code, level, COUNT(*) AS n FROM questions GROUP BY status, topic_code, level")
    out = {"approved": 0, "pending": 0, "rejected": 0, "by_topic": {}}
    for r in rows:
        out[r["status"]] = out.get(r["status"], 0) + r["n"]
        if r["status"] == "approved":
            out["by_topic"][r["topic_code"] or "?"] = out["by_topic"].get(r["topic_code"] or "?", 0) + r["n"]
    return out


def approved_questions():
    return q("SELECT * FROM questions WHERE status='approved'")


def record_answer(uid, qid, context, answer, score, seconds, q_k=16):
    """Ghi câu trả lời và cập nhật elo của CÂU (câu là "đối thủ": học sinh làm đúng → câu dễ hơn, elo câu giảm)."""
    row = question_row(qid)
    u = get_user(uid)
    if row and u:
        exp_student = 1 / (1 + 10 ** ((row["elo"] - u["elo"]) / 400))
        new_q = row["elo"] - q_k * (score - exp_student)
        q("UPDATE questions SET elo=?, n_attempts=n_attempts+1, n_correct=n_correct+? WHERE id=?",
          (round(new_q, 1), score, qid), commit=True)
    q("INSERT INTO answers(user_id, question_id, context, answer, score, seconds, created) VALUES (?,?,?,?,?,?,?)",
      (uid, qid, context, json.dumps(answer, ensure_ascii=False), score, seconds, time.time()), commit=True)
