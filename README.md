# MathDuel

Web app giúp học sinh lớp 12 luyện đề Toán THPT qua **đấu 1v1 xếp hạng Elo**. Giáo viên nạp đề PDF/DOCX; AI tách đề, gắn chủ đề, mức độ (NB/TH/VD/VDC) và Elo khởi điểm cho từng câu, tự giải để đối chiếu đáp án nguồn. Câu nào AI không chắc, lệch đáp án hay thiếu hình thì chuyển sang hàng chờ giáo viên duyệt, nên chỉ câu đạt chuẩn mới vào trận xếp hạng.

## Tính năng

- **Nạp đề** `.pdf` (cả bản scan), `.docx` (cả công thức MathType) hoặc ảnh chụp: tách từng câu theo cấu trúc đề tốt nghiệp THPT 2025 (trắc nghiệm, đúng/sai, trả lời ngắn), giữ hình của từng câu (ảnh gốc trong Word, cắt hình PDF bằng PyMuPDF).
- **Kiểm duyệt 5 bước cố định** cho mỗi câu: kiểm cấu trúc & chống prompt injection → lọc trùng → tra khung chủ đề Toán THPT lớp 10–12 → AI gắn nhãn + tự giải đối chiếu đáp án → cổng chặn rủi ro bằng code.
- **Duyệt câu** cho giáo viên: sửa chủ đề / mức / đáp án rồi duyệt hoặc loại.
- **Test xếp hạng** 10 câu thích ứng để có Elo ban đầu và Elo theo chủ đề.
- **PvP 1v1** ghép theo Elo (±100), chấm điểm như đề 2025, cập nhật Elo người chơi và Elo câu hỏi.
- **Tự luyện tập** theo Elo hoặc chủ đề yếu, **xem lời giải** từng câu, lịch sử trận, bảng xếp hạng.

Chi phí AI chỉ phát sinh khi nạp câu vào ngân hàng (~$0,035 / đề 22 câu với Claude Haiku 5.5). Học sinh làm test, luyện tập và đấu PvP không gọi model.

## Chạy nhanh

Yêu cầu **Python 3.10+**. Lõi chỉ dùng thư viện chuẩn của Python.

### 1. Cấu hình model

```powershell
copy .env.example .env      # macOS/Linux: cp .env.example .env
```

```env
MODEL_PROVIDER=openrouter
MODEL_NAME=anthropic/claude-haiku-5.5
API_KEY=<OpenRouter API key của bạn>
```

Chưa điền `.env` thì ứng dụng chạy ở chế độ giả (`fake`, không gọi model). Chi tiết: [docs/connect-model.md](docs/connect-model.md).

### 2. Chạy web

```powershell
python -m pip install -r requirements.txt   # tuỳ chọn: pymupdf để cắt hình từ đề PDF
python codebase/seed_demo.py                # tạo tài khoản demo (2 giáo viên, 7 học sinh nhiều mức Elo)
python run.py web                           # mở http://localhost:8000
```

- Hướng dẫn dùng web: [docs/demo.md](docs/demo.md)
- Tài khoản demo: [docs/demo-accounts.md](docs/demo-accounts.md)
- Đề mẫu để thử: `data/demo/de-mau.pdf`, `data/demo/de-mau.docx`

### 3. Dòng lệnh, đánh giá và mô phỏng chi phí

```powershell
python run.py                                      # nhập từng câu hỏi, xem kết quả kiểm duyệt
python run.py check                                # kiểm eval/benchmark.csv và eval/metric_spec.json
python run.py eval --try                           # thử nối model trên 3 câu đầu
python run.py eval                                 # chạy trọn bộ câu thử → eval/run-N.csv + traces/run-N.jsonl
python run.py score eval/run-1.csv                 # tính % đạt sau khi chấm cột pass
python run.py simulate --rate-from eval/run-1.csv  # mô phỏng chi phí → cost/simulate-N.csv
```

Hướng dẫn chi tiết kèm câu mẫu: [docs/huong-dan-chay-test.md](docs/huong-dan-chay-test.md).

## Cấu trúc

| Đường dẫn | Vai trò |
|---|---|
| `codebase/agent.py` | `answer(text, attachments=None)`: luồng kiểm duyệt 5 bước + cổng chặn rủi ro |
| `codebase/tools.py` | Công cụ: `validate_question_structure`, `check_duplicate`, `lookup_curriculum`, `flag_for_review` |
| `codebase/ai.py` | `call_model` / `call_model_parts`: gọi model qua OpenRouter, đọc token thật từ `usage` |
| `codebase/exam_import.py` | Tách đề PDF (cả scan) / DOCX / ảnh chụp thành từng câu, giữ / cắt hình, đẩy từng câu qua `agent.answer()`; câu đọc không chắc thì chặn khỏi rank |
| `codebase/word_math.py` | Đọc công thức trong Word ra LaTeX: MathType (MTEF v5 trong OLE) và Equation của Word (OMML) |
| `codebase/web.py`, `web_index.html` | Server web (thư viện chuẩn) và giao diện một trang |
| `codebase/store.py`, `game.py`, `solution.py` | SQLite, tài khoản (PBKDF2-SHA256), Elo, ghép trận PvP, lời giải |
| `run.py`, `scripts/`, `codebase/tracing.py` | CLI (`run.py web/check/eval/score/simulate`), bộ chạy đánh giá, mô phỏng chi phí, ghi trace |
| `data/` | Khung chủ đề Toán THPT (`curriculum_thpt.json`), ngân hàng seed lọc trùng, đề mẫu; nguồn ghi trong [data/DATA_CARD.md](data/DATA_CARD.md) |
| `eval/` | Bộ 27 câu thử và metric |
| `cost/` | Persona và bảng giá cho mô phỏng chi phí |
| `spec.md` | Đặc tả thiết kế AI, rủi ro, chuẩn đánh giá |

## Kết quả đánh giá

Chuẩn "đạt" (`spec.md` §7): ≥ 85% câu thử qua và 100% câu cần từ chối bị chặn. Lượt 1 đạt **22/25 (88%)**, lượt 2 đạt **24/27 (89%)**, câu cần từ chối bị chặn **5/5**.

## Phần nào thật, phần nào giả lập

| Thành phần | Trạng thái |
|---|---|
| Lời gọi AI (tách đề, gắn nhãn, tự giải, lời giải) | Thật, qua OpenRouter; chế độ `fake` khi chưa có `.env` |
| Kiểm cấu trúc, lọc trùng, tra khung chủ đề, tách & cắt hình | Thật, đã thử trên đề thi THPT công khai |
| Web (đăng nhập, SQLite, duyệt câu, test xếp hạng, PvP, tự luyện) | Chạy cục bộ; chưa triển khai public / HTTPS; trận PvP lưu trong RAM |
| Ngân hàng seed lọc trùng, đề mẫu, tài khoản demo | Dữ liệu giả lập có seed (`synthetic`) |

## Lưu ý

- Không commit `.env`. File `data/mathduel.db` và `data/bank_figs/` sinh ra khi chạy web và đã nằm trong `.gitignore`.
- Mặc định máy ghép trận PvP (khi chờ quá 30 giây) hiện như một người chơi bình thường. Đổi `BOT_DISCLOSE = True` trong `codebase/game.py` để hiện rõ là máy.
