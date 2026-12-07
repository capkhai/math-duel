"""Đánh giá luồng kiểm duyệt trên bộ câu thử eval/benchmark.csv.

  python run.py check                  kiểm định dạng benchmark.csv và metric_spec.json
  python run.py eval [--try N] [--wait S] [--fake]
                                       chạy bộ câu thử → eval/run-N.csv + traces/run-N.jsonl
  python run.py score eval/run-N.csv   tính tỉ lệ đạt sau khi điền cột pass (1 / 0)

Cột `pass` được chấm tay theo pass_criterion và eval/metric_spec.json. Lượt chạy bằng model giả,
lượt --try và lượt không có token nào được lưu với tên riêng (run-fake / run-try / run-mock) và không tính.
"""
import os
import time

from common import BENCHMARK, ROOT, TRACES, load_json, next_number, read_csv, rel, run_case, stamp, write_csv, write_jsonl

EVAL_DIR = os.path.join(ROOT, "eval")
METRIC_SPEC = os.path.join(EVAL_DIR, "metric_spec.json")
COLUMNS = ["id", "input", "expected", "pass_criterion", "type", "source"]
TYPES = ("thuong", "kho", "tu_choi")
RESULT_COLUMNS = ["run_id", "id", "type", "input", "expected", "pass_criterion", "output", "pass", "ghi_chu",
                  "model", "model_calls", "tool_calls", "tokens_in", "tokens_out", "latency_s", "error"]
PASS_RATE = 0.85  # chuẩn "đạt" ở spec.md §7, cùng với 100% câu tu_choi


def check():
    problems = []
    fields, rows = read_csv(BENCHMARK)
    missing = [c for c in COLUMNS if c not in fields]
    if missing:
        problems.append("benchmark.csv thiếu cột: " + ", ".join(missing))
    counts = {t: sum(r.get("type") == t for r in rows) for t in TYPES}
    odd = sorted({r.get("type", "") for r in rows} - set(TYPES))
    if odd:
        problems.append("cột type có giá trị lạ: " + ", ".join(odd))
    ids = [r.get("id", "").strip() for r in rows]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        problems.append("id bị trùng: " + ", ".join(dup))
    for col in ("id", "input", "expected", "pass_criterion"):
        empty = [r.get("id") or "?" for r in rows if not (r.get(col) or "").strip()]
        if empty:
            problems.append("cột %s trống ở: %s" % (col, ", ".join(empty)))
    print("eval/benchmark.csv: %d câu · %s" % (len(rows), " · ".join("%s %d" % kv for kv in counts.items())))

    metrics = load_json(METRIC_SPEC).get("metrics", [])
    incomplete = [m.get("name", "?") for m in metrics
                  if not all(str(m.get(k) or "").strip() for k in ("name", "definition", "grader", "threshold"))]
    print("eval/metric_spec.json: %d metric" % len(metrics))
    if incomplete:
        problems.append("metric thiếu name/definition/grader/threshold: " + ", ".join(incomplete))

    for p in problems:
        print("  ⚠️ " + p)
    print("Không thấy vấn đề." if not problems else "Có %d vấn đề cần xem lại." % len(problems))
    return 1 if problems else 0


def run(limit=None, wait=0.0, fake=False):
    _, rows = read_csv(BENCHMARK)
    if limit:
        rows = rows[:limit]
    started = stamp()
    results, trace = [], []
    for k, row in enumerate(rows, 1):
        if fake:
            output, summary, events = "(lượt giả: không gọi agent)", {}, []
        else:
            output, summary, events = run_case(row["id"], row["input"])
        results.append(dict(
            row, output=output, pass_="", ghi_chu="", model=", ".join(summary.get("models", [])),
            model_calls=summary.get("model_calls", 0), tool_calls=summary.get("tool_calls", 0),
            tokens_in=summary.get("tokens_in", 0), tokens_out=summary.get("tokens_out", 0),
            latency_s=summary.get("seconds", 0), error=summary.get("error", "")))
        trace += [dict(e, case=row["id"]) for e in events]
        print("  [%d/%d] %s%s" % (k, len(rows), row["id"], "  ⚠️ " + results[-1]["error"] if results[-1]["error"] else ""))
        if wait and k < len(rows):
            time.sleep(wait)

    real_tokens = any(int(r["tokens_in"]) + int(r["tokens_out"]) > 0 for r in results)
    if fake:
        name = "run-fake"
    elif limit:
        name = "run-try"
    elif not real_tokens:
        name = "run-mock"
    else:
        name = "run-%d" % next_number(EVAL_DIR, "run", ".csv")
    run_id = "%s@%s" % (name, started)
    for r in results:
        r["run_id"] = run_id
        r["pass"] = r.pop("pass_")
    csv_path = os.path.join(EVAL_DIR, name + ".csv")
    write_csv(csv_path, RESULT_COLUMNS, results)
    if not fake:
        write_jsonl(os.path.join(TRACES, name + ".jsonl"), [{"run_id": run_id, **e} for e in trace])
    print("Đã ghi %s (%d câu)." % (rel(csv_path), len(results)))
    if not real_tokens and not fake:
        print("Không có lời gọi model nào tốn token: kiểm tra .env (MODEL_PROVIDER, API_KEY). Lượt này không tính.")
    elif limit:
        print("Nối model được: có token > 0. Lượt thử, không tính.")
    else:
        print("Điền cột pass (1 / 0) rồi chạy: python run.py score " + rel(csv_path))
    return 0


def pass_rate(path):
    """Trả (số đạt, tổng, chi tiết theo type) hoặc None nếu cột pass chưa chấm xong."""
    _, rows = read_csv(path)
    marks = [(r.get("pass") or "").strip() for r in rows]
    if not rows or any(m not in ("0", "1") for m in marks):
        return None
    by_type = {}
    for r, m in zip(rows, marks):
        ok, n = by_type.get(r.get("type", ""), (0, 0))
        by_type[r.get("type", "")] = (ok + (m == "1"), n + 1)
    return sum(m == "1" for m in marks), len(rows), by_type


def score(path):
    res = pass_rate(path)
    if res is None:
        print("Chưa chấm xong: mọi dòng của cột pass phải là 1 hoặc 0.")
        return 1
    ok, n, by_type = res
    print("%s: đạt %d/%d (%.0f%%)" % (rel(os.path.abspath(path)), ok, n, 100.0 * ok / n))
    for t, (a, b) in by_type.items():
        print("  %-8s %d/%d" % (t, a, b))
    reject_ok, reject_n = by_type.get("tu_choi", (0, 0))
    meets = ok / n >= PASS_RATE and reject_ok == reject_n
    print("Chuẩn §7 (≥ %d%% tổng và 100%% tu_choi): %s" % (PASS_RATE * 100, "ĐẠT" if meets else "CHƯA ĐẠT"))
    return 0
