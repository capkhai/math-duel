# Nối model AI

Mọi lời gọi model đều đi qua `codebase/ai.py`. Hiện hỗ trợ **OpenRouter** (API định dạng OpenAI), nên dùng được mọi model mà OpenRouter cung cấp.

## 1. Điền `.env`

```powershell
copy .env.example .env      # macOS/Linux: cp .env.example .env
```

```env
MODEL_PROVIDER=openrouter
MODEL_NAME=anthropic/claude-haiku-5.5
API_KEY=<OpenRouter API key của bạn>
```

- Chưa điền `MODEL_PROVIDER` (hoặc để `fake`) thì `ai.py` chạy **chế độ giả**: không gọi model, token = 0, câu nào cũng vào hàng chờ duyệt. `run.py eval` và `run.py simulate` không tính lượt chạy bằng chế độ giả.
- `.env` đã có trong `.gitignore`. **Không commit key.** Lỡ lộ key thì thu hồi ngay trên trang nhà cung cấp; xoá file thôi là không đủ.

## 2. Hợp đồng của `call_model`

```
call_model(system: str, user: str) -> {"text", "model", "tokens_in", "tokens_out"}
```

- `tokens_in` / `tokens_out` lấy từ trường `usage` của phản hồi API, không ước lượng.
- `@model_call` (trong `codebase/tracing.py`) ghi mỗi lần gọi vào trace để `eval` và `simulate` cộng token.
- `call_model_parts(system, parts)` dùng khi gửi kèm file PDF / ảnh (bước tách đề và câu có hình).

## 3. Thêm nhà cung cấp khác

Viết một hàm `call_<provider>(system, user)` trả `text`, `tokens_in`, `tokens_out`, rồi thêm một nhánh `if MODEL_PROVIDER == "<provider>"` trong `call_model` (và `call_model_parts` nếu cần gửi file).

## 4. Lỗi hay gặp

| Lỗi | Cách xử lý |
|---|---|
| `HTTP 401` / `403` | Sai key hoặc `.env` chưa lưu. Kiểm key: không thừa dấu cách, không dấu ngoặc kép |
| `HTTP 400` | Sai tên model, hoặc tài khoản hết credit (đọc lời báo lỗi in ra) |
| `HTTP 429` | Bị giới hạn số lượt gọi: thêm `--wait 4` sau `eval` / `simulate` |
| `eval` báo "chưa gọi model thật" | `.env` chưa có `MODEL_PROVIDER`, hoặc token đều bằng 0 |

## 5. Đo trên model X, tính giá model Y

`python run.py simulate` tính chi phí từ token đo thật. Có thể đo token bằng model đang dùng rồi tính theo giá model khác (khai nhiều mức giá trong `cost/personas.json` mục `prices`). Mỗi hãng tách token khác nhau nên số token giữa hai hãng có thể lệch. Với tiếng Việt, luôn đo token thật, không quy đổi từ số chữ.
