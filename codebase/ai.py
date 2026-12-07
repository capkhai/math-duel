"""Lớp gọi model của MathDuel. Mọi lời gọi AI đều đi qua file này.

call_model(system, user) và call_model_parts(system, parts) trả dict:
    text · model · tokens_in · tokens_out   (token lấy từ trường usage của API, không ước lượng)

Cấu hình bằng biến môi trường hoặc file .env ở gốc repo (xem .env.example, docs/connect-model.md):
    MODEL_PROVIDER = fake (mặc định, không gọi model) | openrouter
    MODEL_NAME     = mã model, vd anthropic/claude-haiku-5.5
    API_KEY        = key của nhà cung cấp
"""
import json
import os
import time
import urllib.error
import urllib.request

from tracing import model_call

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_dotenv(path):
    """Nạp KEY=VALUE từ .env vào os.environ; biến đã đặt sẵn được ưu tiên."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return
    for raw in lines:
        raw = raw.strip()
        if raw and not raw.startswith("#") and "=" in raw:
            key, _, val = raw.partition("=")
            os.environ.setdefault(key.strip(), val.strip().strip("\"'"))


_read_dotenv(os.path.join(ROOT, ".env"))
MODEL_PROVIDER = (os.environ.get("MODEL_PROVIDER") or "fake").strip().lower()
MODEL_NAME = (os.environ.get("MODEL_NAME") or "").strip()
API_KEY = (os.environ.get("API_KEY") or "").strip()


@model_call
def call_model(system: str, user: str) -> dict:
    if MODEL_PROVIDER == "fake":
        return {"text": "[MathDuel: model giả]", "model": "fake", "tokens_in": 0, "tokens_out": 0}

    if MODEL_PROVIDER == "openrouter":
        r = call_openrouter(system, user)
        return {"text": r["text"], "model": MODEL_NAME, "tokens_in": int(r["tokens_in"]), "tokens_out": int(r["tokens_out"])}
    raise NotImplementedError(
        "chưa viết phần gọi model thật cho MODEL_PROVIDER=%s trong codebase/ai.py — xem docs/connect-model.md"
        % MODEL_PROVIDER)


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


@model_call
def call_model_parts(system: str, parts: list) -> dict:
    """Gọi model với nội dung nhiều phần (chữ + ảnh + file PDF) — dùng cho bước tách đề ở web.
    parts: danh sách content part theo định dạng OpenAI/OpenRouter
      {"type": "text", "text": ...} · {"type": "image_url", "image_url": {"url": "data:image/png;base64,..."}}
      {"type": "file", "file": {"filename": "de.pdf", "file_data": "data:application/pdf;base64,..."}}
    Trả đúng 4 khoá như call_model."""
    if MODEL_PROVIDER == "fake":
        return {"text": "[MathDuel: model giả — không tách được đề]", "model": "fake", "tokens_in": 0, "tokens_out": 0}
    if MODEL_PROVIDER != "openrouter":
        raise NotImplementedError("tách đề PDF/DOCX hiện chỉ nối OpenRouter (MODEL_PROVIDER=openrouter)")
    r = call_openrouter(system, parts, timeout=300)
    return {"text": r["text"], "model": MODEL_NAME, "tokens_in": int(r["tokens_in"]), "tokens_out": int(r["tokens_out"])}


def call_openrouter(system, user, timeout=150, retries=3):
    """Gọi OpenRouter (định dạng chat completions). user: chuỗi, hoặc danh sách content part (chữ, ảnh, PDF).
    Lỗi mạng tạm thời thì thử lại; lỗi HTTP báo kèm đoạn đầu phản hồi (không bao giờ in key)."""
    if not API_KEY:
        raise RuntimeError("thiếu API_KEY trong .env")
    messages = [{"role": "user", "content": user}]
    if system:
        messages.insert(0, {"role": "system", "content": system})
    payload = {"model": MODEL_NAME, "messages": messages, "temperature": 0}
    if isinstance(user, list) and any(part.get("type") == "file" for part in user):
        payload["plugins"] = [{"id": "file-parser", "pdf": {"engine": "native"}}]  # model đọc PDF gốc, cả hình
    req = urllib.request.Request(
        OPENROUTER_URL, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + API_KEY})
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            raise RuntimeError("HTTP %d: %s" % (exc.code, exc.read().decode("utf-8", "replace")[:300]))
        except OSError:
            if attempt == retries:
                raise
            time.sleep(3 * attempt)
    usage = data.get("usage") or {}
    return {"text": data["choices"][0]["message"].get("content") or "",
            "tokens_in": int(usage.get("prompt_tokens", 0)), "tokens_out": int(usage.get("completion_tokens", 0))}
