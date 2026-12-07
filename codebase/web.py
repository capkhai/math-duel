"""Web MathDuel — giáo viên nạp đề + duyệt câu, học sinh làm test xếp hạng + đấu PvP.

Giáo viên: kéo thả đề PDF / DOCX / ảnh chụp (có hình, có đáp án; PDF scan và công thức MathType đọc được) → AI tách từng câu → kiểm duyệt như agent.py → câu đạt vào
ngân hàng xếp hạng, câu bị gắn cờ vào hàng chờ duyệt (store.py). Học sinh: test xếp hạng + PvP (game.py, không gọi model).

Chạy:  python codebase/web.py      → mở http://localhost:8000
Chỉ dùng thư viện chuẩn. Model lấy từ .env như bản dòng lệnh (MODEL_PROVIDER=openrouter).

Luồng: file → exam_import.extract_questions (1 lần gọi model, chép + tách đề) → mỗi câu → agent.answer(line)
(5 bước cũ: kiểm cấu trúc → trùng → tra khung chủ đề → model gắn nhãn + tự giải → cổng chặn) → thẻ kết quả.
Không lưu file đề gốc; chỉ lưu từng câu (chữ + hình đã cắt) vào data/mathduel.db.
Đăng nhập: tên đăng nhập + mật khẩu (băm PBKDF2-SHA256, phiên bằng token 7 ngày). Học sinh tự đăng ký được;
tài khoản giáo viên chỉ tạo bằng codebase/seed_demo.py. Tài khoản demo: docs/demo-accounts.md.
"""
import base64
import json
import os
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from agent import answer  # noqa: E402
from exam_import import ACCEPTED_EXTS, apply_source_gate, extract_questions  # noqa: E402
import game  # noqa: E402
import store  # noqa: E402
import solution  # noqa: E402

PORT = int(os.environ.get("PORT", "8000"))
MAX_BYTES = 15 * 1024 * 1024
JOBS = {}
FIGS = {}   # job_id → {chỉ số câu: [png bytes]} — hình gốc đã cắt của từng câu
RAW = {}    # job_id → các câu đã tách đủ trường (để xuất ngân hàng câu)
LOCK = threading.Lock()
POOL = ThreadPoolExecutor(max_workers=4)


def _check_one(line, attachments=None):
    try:
        return json.loads(answer(line, attachments)["output"])
    except Exception as e:  # lỗi mạng / model: báo trên thẻ, không làm hỏng cả đề
        return {"status": "error", "flag_reason": "%s: %s" % (type(e).__name__, e)}


def _run_job(job_id, filename, data):
    job = JOBS[job_id]
    try:
        qs = extract_questions(filename, data)
    except Exception as e:
        job.update(state="error", error=str(e))
        return
    with LOCK:
        FIGS[job_id] = {i: q.get("_figures") or [] for i, q in enumerate(qs)}
        RAW[job_id] = [{k: v for k, v in q.items() if not k.startswith("_")} for q in qs]
        job["questions"] = [{"so_cau": q.get("so_cau"), "phan": q.get("phan"), "co_hinh": bool(q.get("co_hinh")),
                             "so_hinh": len(FIGS[job_id][i]), "line": q["line"], "result": None}
                            for i, q in enumerate(qs)]
        job["state"] = "checking"

    def work(i):
        res = _check_one(job["questions"][i]["line"], qs[i].get("_attachments"))
        res = apply_source_gate(qs[i], res)  # bản scan / Word đọc không chắc → không tự vào rank
        with LOCK:
            job["questions"][i]["result"] = res

    list(POOL.map(work, range(len(job["questions"]))))
    saved = 0
    for i, view in enumerate(job["questions"]):  # lưu vào ngân hàng: đạt → approved, gắn cờ → chờ duyệt
        if store.save_checked(job["filename"], RAW[job_id][i], view.get("result"), FIGS[job_id].get(i), job.get("by", "")):
            saved += 1
    job["saved"] = saved
    job["state"] = "done"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _user(self, role=None):
        auth = self.headers.get("Authorization") or ""
        u = store.user_by_token(auth[7:].strip() if auth.startswith("Bearer ") else "")
        if not u or (role and u["role"] != role):
            raise PermissionError("cần đăng nhập%s" % (" với vai trò giáo viên" if role == "teacher" else
                                                         " với vai trò học sinh" if role == "student" else ""))
        return u

    def _api(self, fn):
        try:
            return self._send(200, fn())
        except PermissionError as e:
            return self._send(401, {"error": str(e)})
        except ValueError as e:
            return self._send(400, {"error": str(e)})

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/fig/"):  # /fig/<qid>/<k>.png — hình của câu trong ngân hàng
            parts = path.strip("/").split("/")
            fp = store.fig_path(parts[1], parts[2].split(".")[0]) if len(parts) == 3 else None
            if not fp:
                return self._send(404, {"error": "không có hình"})
            with open(fp, "rb") as f:
                return self._send(200, f.read(), "image/png")
        if path == "/api/me":
            return self._api(lambda: store.public_user(self._user()))
        if path == "/api/review":
            return self._api(lambda: (self._user("teacher"), store.list_questions("pending"))[1])
        if path == "/api/bank":
            return self._api(lambda: (self._user("teacher"), {"stats": store.bank_stats(),
                                                                "questions": store.list_questions()})[1])
        if path.startswith("/api/solution/"):
            qid = int(path.rsplit("/", 1)[-1])
            return self._api(lambda: solution.get_solution(qid, self._user()))
        if path == "/api/matches":
            return self._api(lambda: store.recent_matches(self._user("student")["id"]))
        if path == "/api/review/count":
            return self._api(lambda: (self._user("teacher"), {"pending": store.bank_stats()["pending"]})[1])
        if path == "/api/leaderboard":
            return self._api(lambda: store.leaderboard())
        if path == "/api/pvp/poll":
            return self._api(lambda: game.poll_queue(self._user("student")["id"]))
        if path.startswith("/api/practice/"):
            return self._api(lambda: game.practice_state(path.rsplit("/", 1)[-1], self._user("student")["id"]))
        if path.startswith("/api/pvp/match/"):
            return self._api(lambda: game.match_state(path.rsplit("/", 1)[-1], self._user("student")["id"]))
        if self.path in ("/", "/index.html"):
            with open(os.path.join(HERE, "web_index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path in ("/demo/de-mau.pdf", "/demo/de-mau.docx"):
            p = os.path.join(ROOT, "data", "demo", os.path.basename(self.path))
            with open(p, "rb") as f:
                return self._send(200, f.read(), "application/octet-stream")
        parts = self.path.strip("/").split("/")
        if len(parts) == 6 and parts[:2] == ["api", "jobs"] and parts[3] == "fig":  # /api/jobs/<id>/fig/<i>/<k>.png
            try:
                png = FIGS[parts[2]][int(parts[4])][int(parts[5].split(".")[0])]
            except (KeyError, IndexError, ValueError):
                return self._send(404, {"error": "không có hình"})
            return self._send(200, png, "image/png")
        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "export":
            return self._export(parts[2])
        if self.path.startswith("/api/jobs/"):
            job = JOBS.get(self.path.rsplit("/", 1)[-1])
            if not job:
                return self._send(404, {"error": "không có job"})
            with LOCK:
                return self._send(200, job)
        self._send(404, {"error": "không có trang này"})

    def _export(self, job_id):
        """Ngân hàng câu (JSON) để phần đề PvP dùng lại: chữ + phương án + đáp án + hình (PNG base64) + nhãn AI.
        Chỉ là bản đề xuất: câu chờ duyệt vẫn ghi rõ trạng thái, không tự đưa vào rank."""
        job, raw = JOBS.get(job_id), RAW.get(job_id)
        if not job or raw is None or job.get("state") != "done":
            return self._send(400, {"error": "đề chưa kiểm duyệt xong"})
        items = []
        for i, (q, view) in enumerate(zip(raw, job["questions"])):
            r = view.get("result") or {}
            items.append({
                "so_cau": q.get("so_cau"), "phan": q.get("phan"), "de": q.get("de"),
                "phuong_an": q.get("phuong_an") or {}, "dap_an": q.get("dap_an"),
                "hinh_png_base64": [base64.b64encode(b).decode("ascii") for b in FIGS[job_id].get(i, [])],
                "mo_ta_hinh": q.get("mo_ta_hinh") or "",
                "status": r.get("status"), "topic_code": r.get("topic_code"), "level": r.get("level"),
                "elo": r.get("elo"), "ai_answer": r.get("ai_answer"), "answer_match": r.get("answer_match"),
                "confidence": r.get("confidence"), "flag_reason": r.get("flag_reason", ""),
            })
        body = json.dumps({"nguon": job["filename"], "so_cau": len(items), "cau_hoi": items},
                          ensure_ascii=False, indent=1).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Disposition", 'attachment; filename="ngan-hang-cau.json"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BYTES * 2:
            return self._send(413, {"error": "file quá lớn (tối đa 15 MB)"})
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            return self._send(400, {"error": "dữ liệu gửi lên không đúng"})
        if self.path == "/api/login":
            return self._api(lambda: store.authenticate(body.get("username"), body.get("password")))
        if self.path == "/api/register":
            return self._api(lambda: store.register_student(body.get("username"), body.get("password"),
                                                            body.get("name"), body.get("school", "")))
        if self.path == "/api/logout":
            auth = self.headers.get("Authorization") or ""
            store.logout(auth[7:].strip())
            return self._send(200, {"ok": True})
        if self.path.startswith("/api/review/"):
            qid = int(self.path.rsplit("/", 1)[-1])
            return self._api(lambda: store.review(qid, body.get("action"), self._user("teacher")["name"],
                                                  body.get("topic_code"), body.get("level"), body.get("dap_an")))
        if self.path == "/api/placement/start":
            return self._api(lambda: game.placement_start(self._user("student")["id"]))
        if self.path == "/api/placement/answer":
            return self._api(lambda: game.placement_answer(body.get("sid"), self._user("student")["id"],
                                                           int(body.get("qid") or 0), body.get("answer")))
        if self.path == "/api/practice/start":
            return self._api(lambda: game.practice_start(self._user("student")["id"], body.get("topic") or None))
        if self.path == "/api/practice/answer":
            return self._api(lambda: game.practice_answer(body.get("sid"), self._user("student")["id"],
                                                          int(body.get("index")), body.get("answer")))
        if self.path == "/api/practice/submit":
            return self._api(lambda: game.practice_submit(body.get("sid"), self._user("student")["id"]))
        if self.path == "/api/pvp/queue":
            return self._api(lambda: game.queue(self._user("student")["id"], body.get("mode")))
        if self.path == "/api/pvp/leave":
            return self._api(lambda: (game.leave_queue(self._user("student")["id"]), {"ok": True})[1])
        if self.path == "/api/pvp/answer":
            return self._api(lambda: game.match_answer(body.get("match_id"), self._user("student")["id"],
                                                       int(body.get("index")), body.get("answer")))
        if self.path == "/api/pvp/submit":
            return self._api(lambda: (game.match_submit(body.get("match_id"), self._user("student")["id"]), {"ok": True})[1])
        if self.path == "/api/jobs":
            try:
                teacher = self._user("teacher")
            except PermissionError as e:
                return self._send(401, {"error": str(e)})
            filename = body.get("filename") or ""
            try:
                data = base64.b64decode(body.get("data_b64") or "")
            except ValueError:
                return self._send(400, {"error": "file hỏng"})
            if not data or len(data) > MAX_BYTES:
                return self._send(400, {"error": "file rỗng hoặc quá 15 MB"})
            if not filename.lower().endswith(ACCEPTED_EXTS):
                return self._send(400, {"error": "chỉ nhận .pdf, .docx hoặc ảnh chụp đề .jpg/.png"})
            job_id = uuid.uuid4().hex[:10]
            JOBS[job_id] = {"id": job_id, "filename": filename, "state": "extracting", "questions": [], "error": "",
                            "by": teacher["name"]}
            threading.Thread(target=_run_job, args=(job_id, filename, data), daemon=True).start()
            return self._send(200, {"id": job_id})
        if self.path == "/api/check":
            try:
                self._user("teacher")
            except PermissionError as e:
                return self._send(401, {"error": str(e)})
            line = (body.get("line") or "").strip()
            if not line:
                return self._send(400, {"error": "chưa có câu hỏi"})
            return self._send(200, {"line": line, "result": _check_one(line)})
        self._send(404, {"error": "không có API này"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("MathDuel web đang chạy: http://localhost:%d   (dừng: Ctrl+C)" % PORT)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
