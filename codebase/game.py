"""Luật chơi MathDuel: chấm câu theo cách tính điểm đề tốt nghiệp THPT 2025, test xếp hạng, ghép trận PvP, Elo.

KHÔNG gọi model: chỉ dùng ngân hàng câu đã duyệt (store.py). Đây là phần sản phẩm quanh lõi AI, chạy được để demo.

Elo (theo docs/brief.md):
- Test xếp hạng: 10 câu thích ứng, bắt đầu 1000, hệ số K giảm dần 160 → 40.
- PvP: K = 64 trong 15 trận đầu (elo tạm thời), sau đó K = 20. Câu hỏi cũng có elo, cập nhật sau mỗi lượt làm (K = 16).
Điểm trong trận (như đề 2025): trắc nghiệm 0,25 · đúng/sai 0,1 / 0,25 / 0,5 / 1 khi đúng 1 / 2 / 3 / 4 ý · trả lời ngắn 0,5.
"""
import json
import random
import re
import threading
import time
import uuid

import store

LOCK = threading.RLock()
DS_POINTS = {0: 0.0, 1: 0.1, 2: 0.25, 3: 0.5, 4: 1.0}
MAX_POINTS = {"trac_nghiem": 0.25, "dung_sai": 1.0, "tra_loi_ngan": 0.5}
PLACEMENT_K = [160, 140, 120, 100, 80, 70, 60, 50, 40, 40]
PVP_QUESTIONS = 6
PVP_SECONDS = 480
FAST_SECONDS = 3
ELO_WINDOW = 100          # chỉ ghép người lệch tối đa ±100 Elo
BOT_AFTER_SECONDS = 30   # chờ quá lâu thì tự ghép với máy cùng Elo
PRACTICE_N = 10
# Mặc định: máy ghép sau 30 giây hiện như một người chơi bình thường (tên + Elo),
# không báo là máy. Đổi BOT_DISCLOSE = True để hiện rõ "Máy (bot)".
BOT_DISCLOSE = False
BOT_NAMES = ["Minh Khang", "Bảo Ngọc", "Gia Huy", "Thu Trang", "Đức Anh", "Khánh Linh", "Quốc Bảo", "Hà My",
             "Tuấn Kiệt", "Phương Anh", "Hoàng Nam", "Ngọc Hân", "Thành Đạt", "Minh Thư", "Trung Hiếu", "Lan Chi"]
PRACTICE_SECONDS = 15 * 60


def expected(a, b):
    """Xác suất A thắng B theo Elo."""
    return 1 / (1 + 10 ** ((b - a) / 400))


# ---------------------------------------------------------------- chấm 1 câu
def _num(s):
    s = (s or "").strip().replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def ds_key(dap_an):
    out = {}
    for m in re.finditer(r"([a-d])\s*[-)\.:]?\s*(Đúng|Sai|Đ|S)\b", dap_an or "", flags=re.I):
        out[m.group(1).lower()] = m.group(2).upper().startswith("Đ")
    return out


def grade(row, answer):
    """→ (score 0..1 dùng cho Elo, points theo thang đề 2025, correct_key để hiển thị)."""
    phan, key = row["phan"], row["dap_an"] or ""
    if phan == "dung_sai":
        k = ds_key(key)
        ans = answer if isinstance(answer, dict) else {}
        n = sum(1 for i in "abcd" if i in k and i in ans and bool(ans[i]) == k[i])
        pts = DS_POINTS[n]
        return pts, pts, {i: ("Đúng" if v else "Sai") for i, v in k.items()}
    if phan == "tra_loi_ngan":
        a, b = _num(str(answer)), _num(key)
        ok = a is not None and b is not None and abs(a - b) < 1e-6
        return (1.0 if ok else 0.0), (0.5 if ok else 0.0), key
    m = re.search(r"[A-D]", key.upper())
    ok = bool(m) and str(answer or "").strip().upper()[:1] == m.group(0)
    return (1.0 if ok else 0.0), (0.25 if ok else 0.0), (m.group(0) if m else key)


# ---------------------------------------------------------------- test xếp hạng
PLACEMENTS = {}
UNLOCKED = {}  # uid → câu đã xem được lời giải (trận / bài luyện đã kết thúc, kể cả câu bỏ trống)


def unlock(uid, qids):
    UNLOCKED.setdefault(uid, set()).update(qids)


def _pick(target, exclude, last_topic=None):
    pool = [r for r in store.approved_questions() if r["id"] not in exclude]
    if not pool:
        return None
    pool.sort(key=lambda r: (abs(r["elo"] - target) + (120 if r["topic_code"] == last_topic else 0)))
    return random.choice(pool[:3])  # trong 3 câu gần nhất, chọn ngẫu nhiên để 2 học sinh không cùng chuỗi câu


def placement_start(uid):
    first = _pick(1000, set())
    if not first:
        raise ValueError("Ngân hàng chưa có câu đã duyệt. Giáo viên cần nạp đề trước.")
    sid = uuid.uuid4().hex[:10]
    PLACEMENTS[sid] = {"uid": uid, "est": 1000.0, "topic": {}, "asked": [first["id"]], "log": [], "t": time.time()}
    return {"sid": sid, "index": 1, "total": len(PLACEMENT_K), "question": store.public_question(first)}


def placement_answer(sid, uid, qid, answer):
    with LOCK:
        s = PLACEMENTS.get(sid)
        if not s or s["uid"] != uid or s["asked"][-1] != qid:
            raise ValueError("phiên test không hợp lệ")
        row = store.question_row(qid)
        seconds = time.time() - s["t"]
        score, pts, key = grade(row, answer)
        k = PLACEMENT_K[len(s["log"])]
        s["est"] += k * (score - expected(s["est"], row["elo"]))
        t = row["topic_code"] or "?"
        cur = s["topic"].get(t, s["est"])
        s["topic"][t] = round(cur + 0.75 * k * (score - expected(cur, row["elo"])), 1)
        s["log"].append({"qid": qid, "score": score, "q_elo": round(row["elo"]), "est": round(s["est"])})
        store.record_answer(uid, qid, "placement", answer, score, seconds)
        res = {"score": score, "points": pts, "correct": key, "elo_now": round(s["est"])}
        if len(s["log"]) >= len(PLACEMENT_K):
            store.save_user_elo(uid, s["est"], s["topic"], placed=1)
            PLACEMENTS.pop(sid, None)
            res.update(done=True, elo=round(s["est"]), topic_elo=s["topic"], log=s["log"])
            return res
        nxt = _pick(s["est"], set(s["asked"]), t)
        if not nxt:
            store.save_user_elo(uid, s["est"], s["topic"], placed=1)
            PLACEMENTS.pop(sid, None)
            res.update(done=True, elo=round(s["est"]), topic_elo=s["topic"], log=s["log"],
                       note="Ngân hàng hết câu nên dừng sớm.")
            return res
        s["asked"].append(nxt["id"])
        s["t"] = time.time()
        res.update(done=False, index=len(s["asked"]), total=len(PLACEMENT_K), question=store.public_question(nxt))
        return res


# ---------------------------------------------------------------- PvP
QUEUE = {}    # uid → thời điểm vào hàng chờ
MATCHES = {}  # match_id → trận
USER_MATCH = {}


def _choose_questions(target):
    pool = store.approved_questions()
    pool.sort(key=lambda r: abs(r["elo"] - target))
    want = {"trac_nghiem": 3, "dung_sai": 2, "tra_loi_ngan": 1}
    picked = []
    for r in pool:
        if want.get(r["phan"], 0) > 0:
            picked.append(r)
            want[r["phan"]] -= 1
    for r in pool:  # thiếu dạng nào thì bù bằng câu gần elo nhất
        if len(picked) >= PVP_QUESTIONS:
            break
        if r not in picked:
            picked.append(r)
    order = {"trac_nghiem": 0, "dung_sai": 1, "tra_loi_ngan": 2}
    return sorted(picked[:PVP_QUESTIONS], key=lambda r: order.get(r["phan"], 3))


def _new_match(p1, p2, bot=False):
    u1 = store.get_user(p1)
    opp_elo = (u1["elo"] + random.randint(-ELO_WINDOW // 2, ELO_WINDOW // 2)) if bot else store.get_user(p2)["elo"]
    qs = _choose_questions((u1["elo"] + opp_elo) / 2)
    if len(qs) < 3:
        raise ValueError("Ngân hàng cần ít nhất 3 câu đã duyệt để mở trận.")
    mid = uuid.uuid4().hex[:10]
    m = {"id": mid, "players": [p1, "bot" if bot else p2], "bot_elo": opp_elo if bot else None,
         "bot_name": ("Máy (bot)" if BOT_DISCLOSE else random.choice(BOT_NAMES)) if bot else None,
         "qids": [r["id"] for r in qs], "start": time.time() + 3, "limit": PVP_SECONDS,
         "answers": {str(p1): {}, ("bot" if bot else str(p2)): {}}, "done": {}, "result": None}
    if bot:  # máy trả lời theo xác suất Elo, mỗi câu 8–30 giây
        t = 0
        for i, r in enumerate(qs):
            t += random.uniform(8, 30)
            p = expected(opp_elo, r["elo"])
            if r["phan"] == "dung_sai":
                n = sum(1 for _ in range(4) if random.random() < 0.5 + p / 2)
                pts, score = DS_POINTS[n], DS_POINTS[n]
            else:
                ok = random.random() < p
                pts, score = (MAX_POINTS.get(r["phan"], 0.25) if ok else 0.0), (1.0 if ok else 0.0)
            m["answers"]["bot"][str(i)] = {"points": pts, "score": score, "t": round(t, 1)}
        m["done"]["bot"] = round(t, 1)
    MATCHES[mid] = m
    USER_MATCH[p1] = mid
    if not bot:
        USER_MATCH[p2] = mid
    return m


def queue(uid, mode):
    with LOCK:
        u = store.get_user(uid)
        if not u["placed"]:
            raise ValueError("Làm test xếp hạng trước để có elo ban đầu.")
        mid = USER_MATCH.get(uid)
        if mid and MATCHES.get(mid) and not MATCHES[mid]["result"]:
            return {"match_id": mid}
        USER_MATCH.pop(uid, None)
        QUEUE.setdefault(uid, time.time())
        return _try_pair(uid)


def _try_pair(uid):
    now = time.time()
    me = store.get_user(uid)
    best = None
    for other in QUEUE:
        if other == uid:
            continue
        gap = abs(store.get_user(other)["elo"] - me["elo"])
        if gap <= ELO_WINDOW and (best is None or gap < best[1]):  # khoảng Elo cố định, không nới
            best = (other, gap)
    if not best:
        waited = now - QUEUE[uid]
        if waited >= BOT_AFTER_SECONDS:  # không có ai ±100 sau 30 giây → tự ghép với máy cùng Elo
            QUEUE.pop(uid, None)
            return {"match_id": _new_match(uid, None, bot=True)["id"]}
        return {"waiting": True, "seconds": round(waited), "window": ELO_WINDOW}
    QUEUE.pop(uid, None)
    QUEUE.pop(best[0], None)
    return {"match_id": _new_match(uid, best[0])["id"]}


def poll_queue(uid):
    with LOCK:
        mid = USER_MATCH.get(uid)
        if mid and MATCHES.get(mid) and not MATCHES[mid]["result"]:
            QUEUE.pop(uid, None)
            return {"match_id": mid}
        if uid not in QUEUE:
            return {"idle": True}
        return _try_pair(uid)


def leave_queue(uid):
    with LOCK:
        QUEUE.pop(uid, None)


def _progress(m, pid, now):
    ans = m["answers"][pid]
    if pid == "bot":
        el = now - m["start"]
        return [k for k, v in ans.items() if v["t"] <= el]
    return list(ans.keys())


def match_state(mid, uid):
    with LOCK:
        m = MATCHES.get(mid)
        if not m or uid not in m["players"]:
            raise ValueError("không có trận này")
        _maybe_finish(m)
        now = time.time()
        me, opp = str(uid), [str(p) for p in m["players"] if p != uid][0]
        opp_user = store.get_user(int(opp)) if opp != "bot" else None
        state = {
            "id": mid, "start_in": round(max(0, m["start"] - now), 1),
            "remaining": round(max(0, m["start"] + m["limit"] - now)), "total": len(m["qids"]),
            "questions": [store.public_question(store.question_row(q)) for q in m["qids"]] if now >= m["start"] else [],
            "my_answered": sorted(int(k) for k in m["answers"][me]),
            "opp_answered": len(_progress(m, opp, now)),
            "opponent": {"name": m["bot_name"], "elo": round(m["bot_elo"])} if opp == "bot"
                        else {"name": opp_user["name"], "elo": round(opp_user["elo"])},
            "i_done": me in m["done"], "result": m["result"],
        }
        return state


def match_answer(mid, uid, idx, answer):
    with LOCK:
        m = MATCHES.get(mid)
        now = time.time()
        if not m or uid not in m["players"] or m["result"]:
            raise ValueError("trận đã kết thúc hoặc không hợp lệ")
        if now < m["start"] or now > m["start"] + m["limit"]:
            raise ValueError("ngoài thời gian làm bài")
        me = str(uid)
        if str(idx) in m["answers"][me] or not (0 <= idx < len(m["qids"])):
            raise ValueError("câu này đã trả lời")
        row = store.question_row(m["qids"][idx])
        score, pts, _ = grade(row, answer)
        prev = max([v["t"] for v in m["answers"][me].values()] or [0])
        t = round(now - m["start"], 1)
        m["answers"][me][str(idx)] = {"points": pts, "score": score, "t": t, "dt": round(t - prev, 1), "answer": answer}
        store.record_answer(uid, row["id"], "pvp:" + mid, answer, score, t - prev)
        if len(m["answers"][me]) == len(m["qids"]):
            m["done"][me] = t
        _maybe_finish(m)
        return {"ok": True, "answered": len(m["answers"][me])}


def match_submit(mid, uid):
    with LOCK:
        m = MATCHES.get(mid)
        if m and uid in m["players"] and str(uid) not in m["done"]:
            m["done"][str(uid)] = round(time.time() - m["start"], 1)
            _maybe_finish(m)


def _maybe_finish(m):
    if m["result"]:
        return
    now = time.time()
    timeout = now > m["start"] + m["limit"]
    pids = [str(p) for p in m["players"]]
    if not timeout and not all(p in m["done"] for p in pids):
        return
    tot = {p: round(sum(v["points"] for v in m["answers"][p].values()), 2) for p in pids}
    tim = {p: m["done"].get(p, m["limit"]) for p in pids}
    a, b = pids
    if tot[a] != tot[b]:
        winner = a if tot[a] > tot[b] else b
    elif tim[a] != tim[b]:
        winner = a if tim[a] < tim[b] else b  # bằng điểm: ai nhanh hơn thắng
    else:
        winner = None
    changes = {}
    elos = {p: (m["bot_elo"] if p == "bot" else store.get_user(int(p))["elo"]) for p in pids}
    for p in pids:
        if p == "bot":
            continue
        u = store.get_user(int(p))
        o = [x for x in pids if x != p][0]
        s = 0.5 if winner is None else (1.0 if winner == p else 0.0)
        k = 64 if u["games"] < 15 else 20
        new = u["elo"] + k * (s - expected(u["elo"], elos[o]))
        topic = json.loads(u["topic_elo"] or "{}")
        for i, qid in enumerate(m["qids"]):
            v = m["answers"][p].get(str(i))
            if v:
                row = store.question_row(qid)
                t = row["topic_code"] or "?"
                cur = topic.get(t, u["elo"])
                topic[t] = round(cur + (k / 2) * (v["score"] - expected(cur, row["elo"])), 1)
        store.save_user_elo(int(p), new, topic, game_result="win" if winner == p else ("draw" if winner is None else "loss"))
        fast = sorted(int(i) + 1 for i, v in m["answers"][p].items() if v.get("dt", 99) < FAST_SECONDS)
        changes[p] = {"before": round(u["elo"]), "after": round(new), "delta": round(new - u["elo"]), "k": k,
                      "fast_answers": fast}
    review = []
    for i, qid in enumerate(m["qids"]):
        row = store.question_row(qid)
        review.append({"index": i + 1, "qid": qid, "phan": row["phan"], "dap_an": row["dap_an"], "topic_code": row["topic_code"],
                       "points": {p: m["answers"][p].get(str(i), {}).get("points", 0) for p in pids},
                       "max": MAX_POINTS.get(row["phan"], 0.25), "ai_answer": row["ai_answer"]})
    for p in pids:
        if p != "bot":
            unlock(int(p), m["qids"])
    m["result"] = {"winner": winner, "points": tot, "time": tim, "elo": changes, "review": review,
                   "reason": "hết giờ" if timeout else "cả hai đã nộp bài"}
    store.save_match(m)


# ---------------------------------------------------------------- tự luyện tập (không tính Elo người chơi)
PRACTICES = {}


def practice_start(uid, topic=None):
    """10 câu quanh Elo của học sinh (hoặc 1 chủ đề), 15 phút. Kết quả không đổi Elo người chơi."""
    u = store.get_user(uid)
    te = json.loads(u["topic_elo"] or "{}")
    if topic == "weak" and te:
        topic = min(te, key=te.get)
    elif topic == "weak":
        topic = None
    allq = store.approved_questions()
    if not allq:
        raise ValueError("Ngân hàng chưa có câu đã duyệt.")
    near = lambda rows: sorted(rows, key=lambda r: abs(r["elo"] - u["elo"]))
    picked = near([r for r in allq if r["topic_code"] == topic])[:PRACTICE_N] if topic else []
    filled = PRACTICE_N - len(picked)  # chủ đề có ít câu: bù bằng câu gần Elo nhất ở chủ đề khác
    rest = near([r for r in allq if r not in picked])
    picked += random.sample(rest[:max(filled * 2, 1)], min(filled, len(rest))) if filled > 0 else []
    order = {"trac_nghiem": 0, "dung_sai": 1, "tra_loi_ngan": 2}
    picked.sort(key=lambda r: order.get(r["phan"], 3))
    sid = uuid.uuid4().hex[:10]
    PRACTICES[sid] = {"uid": uid, "qids": [r["id"] for r in picked], "start": time.time(), "limit": PRACTICE_SECONDS,
                      "answers": {}, "topic": topic, "result": None,
                      "n_topic": sum(1 for r in picked if topic and r["topic_code"] == topic)}
    return practice_state(sid, uid)


def practice_state(sid, uid):
    with LOCK:
        s = PRACTICES.get(sid)
        if not s or s["uid"] != uid:
            raise ValueError("không có phiên luyện tập này")
        if not s["result"] and time.time() > s["start"] + s["limit"]:
            _practice_finish(s, "hết giờ")
        return {"sid": sid, "topic": s["topic"], "n_topic": s["n_topic"], "total": len(s["qids"]),
                "remaining": round(max(0, s["start"] + s["limit"] - time.time())),
                "questions": [store.public_question(store.question_row(q)) for q in s["qids"]],
                "answered": sorted(int(k) for k in s["answers"]), "result": s["result"]}


def practice_answer(sid, uid, idx, answer):
    with LOCK:
        s = PRACTICES.get(sid)
        if not s or s["uid"] != uid or s["result"]:
            raise ValueError("phiên luyện tập đã kết thúc")
        if time.time() > s["start"] + s["limit"]:
            _practice_finish(s, "hết giờ")
            raise ValueError("hết giờ")
        if not (0 <= idx < len(s["qids"])):
            raise ValueError("câu không hợp lệ")
        s["answers"][str(idx)] = {"answer": answer, "t": round(time.time() - s["start"], 1)}
        return {"answered": len(s["answers"])}


def practice_submit(sid, uid):
    with LOCK:
        s = PRACTICES.get(sid)
        if not s or s["uid"] != uid:
            raise ValueError("không có phiên luyện tập này")
        if not s["result"]:
            _practice_finish(s, "đã nộp bài")
        return practice_state(sid, uid)


def _practice_finish(s, reason):
    review, total, maxp, topics = [], 0.0, 0.0, {}
    for i, qid in enumerate(s["qids"]):
        row = store.question_row(qid)
        a = s["answers"].get(str(i))
        score, pts, key = grade(row, a["answer"]) if a else (0.0, 0.0, grade(row, None)[2])
        if a:  # dữ liệu làm bài thật: cập nhật Elo câu nhẹ tay (K = 8), không đổi Elo người chơi
            store.record_answer(s["uid"], qid, "practice", a["answer"], score, 0, q_k=8)
        mx = MAX_POINTS.get(row["phan"], 0.25)
        total, maxp = total + pts, maxp + mx
        t = row["topic_code"] or "?"
        got, cnt = topics.get(t, (0.0, 0.0))
        topics[t] = (got + pts, cnt + mx)
        review.append({"index": i + 1, "qid": qid, "phan": row["phan"], "topic_code": t, "points": pts, "max": mx,
                       "answered": a is not None, "your": a["answer"] if a else None, "correct": key})
    unlock(s["uid"], s["qids"])
    weak = sorted(topics.items(), key=lambda kv: kv[1][0] / kv[1][1] if kv[1][1] else 1)
    s["result"] = {"points": round(total, 2), "max": round(maxp, 2), "scale10": round(total / maxp * 10, 1) if maxp else 0,
                   "time": round(min(time.time() - s["start"], s["limit"])), "reason": reason, "review": review,
                   "topics": {k: {"points": round(v[0], 2), "max": round(v[1], 2)} for k, v in topics.items()},
                   "weakest": weak[0][0] if weak else None}
