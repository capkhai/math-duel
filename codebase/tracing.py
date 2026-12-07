"""Ghi nhận lời gọi model và công cụ để đo token, độ trễ và xem lại từng bước.

- @model_call: đặt lên hàm gọi model; hàm trả dict có "model", "tokens_in", "tokens_out".
- @tool: đặt lên mỗi công cụ; công cụ được đăng ký vào TOOLS theo tên hàm.
- note(text): ghi một quyết định của luồng (vd lý do dừng sớm).
- start(label) / finish() -> (tóm tắt, danh sách sự kiện): bao quanh một lần xử lý.
  Ngoài start/finish, các decorator chỉ chạy hàm gốc, không ghi gì.
"""
import functools
import threading
import time

TOOLS = {}
_MAX_PREVIEW = 300
_local = threading.local()


def _events():
    return getattr(_local, "events", None)


def _preview(value):
    text = value if isinstance(value, str) else repr(value)
    return text if len(text) <= _MAX_PREVIEW else text[:_MAX_PREVIEW] + "…"


def start(label=""):
    _local.events = []
    _local.label = label
    _local.t0 = time.perf_counter()


def finish():
    events = _events() or []
    summary = {
        "label": getattr(_local, "label", ""),
        "models": sorted({e["model"] for e in events if e["kind"] == "model" and e.get("model")}),
        "model_calls": sum(e["kind"] == "model" for e in events),
        "tool_calls": sum(e["kind"] == "tool" for e in events),
        "tokens_in": sum(e.get("tokens_in", 0) for e in events),
        "tokens_out": sum(e.get("tokens_out", 0) for e in events),
        "by_model": {},
        "seconds": round(time.perf_counter() - getattr(_local, "t0", time.perf_counter()), 3),
        "error": next((e["error"] for e in events if e.get("error")), ""),
    }
    for e in events:
        if e["kind"] == "model" and e.get("model"):
            m = summary["by_model"].setdefault(e["model"], {"in": 0, "out": 0})
            m["in"] += e.get("tokens_in", 0)
            m["out"] += e.get("tokens_out", 0)
    _local.events = None
    return summary, events


def _record(event):
    events = _events()
    if events is not None:
        events.append(event)


def note(text):
    _record({"kind": "note", "text": str(text)})


def _wrap(kind, fn):
    @functools.wraps(fn)
    def inner(*args, **kwargs):
        t = time.perf_counter()
        event = {"kind": kind, "name": fn.__name__}
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            event.update(error="%s: %s" % (type(exc).__name__, exc), seconds=round(time.perf_counter() - t, 3))
            _record(event)
            raise
        event["seconds"] = round(time.perf_counter() - t, 3)
        if kind == "model" and isinstance(result, dict):
            event.update(model=result.get("model", ""), tokens_in=int(result.get("tokens_in") or 0),
                         tokens_out=int(result.get("tokens_out") or 0), output=_preview(result.get("text", "")))
        else:
            event.update(input=_preview(args[0] if len(args) == 1 and not kwargs else (args, kwargs)),
                         output=_preview(result))
        _record(event)
        return result
    return inner


def model_call(fn):
    return _wrap("model", fn)


def tool(fn):
    TOOLS[fn.__name__] = fn
    return _wrap("tool", fn)
