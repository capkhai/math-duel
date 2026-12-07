"""Tiện ích dùng chung cho các script đánh giá và mô phỏng chi phí (chỉ thư viện chuẩn)."""
import csv
import glob
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODEBASE = os.path.join(ROOT, "codebase")
BENCHMARK = os.path.join(ROOT, "eval", "benchmark.csv")
TRACES = os.path.join(ROOT, "traces")

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if CODEBASE not in sys.path:
    sys.path.insert(0, CODEBASE)


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.DictReader(f, delimiter=delimiter)
        return list(reader.fieldnames or []), [dict(r) for r in reader]


def write_csv(path, fields, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_jsonl(path, records):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def next_number(folder, prefix, ext):
    """Số thứ tự kế tiếp cho file dạng <prefix>-N<ext>, vd run-3.csv."""
    pattern = re.compile(re.escape(prefix) + r"-(\d+)" + re.escape(ext) + "$")
    nums = [int(m.group(1)) for p in glob.glob(os.path.join(folder, prefix + "-*" + ext))
            if (m := pattern.search(os.path.basename(p)))]
    return max(nums, default=0) + 1


def stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def run_case(label, text):
    """Chạy agent.answer() trên một đầu vào, trả (output, tóm tắt trace, sự kiện)."""
    import tracing
    from agent import answer
    tracing.start(label)
    output, error = "", ""
    try:
        result = answer(text)
        output = result.get("output", "") if isinstance(result, dict) else str(result)
    except Exception as exc:  # lỗi gọi model: ghi lại, chạy tiếp câu sau
        error = "%s: %s" % (type(exc).__name__, exc)
    summary, events = tracing.finish()
    summary["error"] = error or summary["error"]
    return output, summary, events
