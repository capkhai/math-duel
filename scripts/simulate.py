"""Mô phỏng chi phí AI khi dùng thật, từ token đo được trên chính luồng kiểm duyệt.

  python run.py simulate [--try N] [--wait S] [--rate-from eval/run-N.csv]

Cấu hình ở cost/personas.json: số phiên, seed, các kiểu người nạp đề (tỉ lệ, số câu / tháng),
số người dùng theo 3 kịch bản và bảng giá model (USD / 1 triệu token).
1 phiên = kiểm duyệt 1 câu qua agent.answer(); đầu vào lấy ngẫu nhiên (có seed) từ eval/benchmark.csv.
Chi phí một phiên tính theo token đo được, nhân với giá của từng model trong bảng giá.
Chi phí / câu duyệt đúng = chi phí / phiên ÷ tỉ lệ đạt của một lượt eval đã chấm.
"""
import glob
import os
import random
import time

from common import BENCHMARK, ROOT, TRACES, load_json, next_number, read_csv, rel, run_case, stamp, write_csv, write_jsonl
from evaluate import pass_rate

COST_DIR = os.path.join(ROOT, "cost")
CONFIG = os.path.join(COST_DIR, "personas.json")
COLUMNS = ["run_id", "session", "persona", "turns", "inputs", "model", "model_calls", "tool_calls",
           "tokens_in", "tokens_out", "latency_s", "error"]


def _latest_scored_run():
    runs = sorted(glob.glob(os.path.join(ROOT, "eval", "run-[0-9]*.csv")),
                  key=lambda p: int(os.path.basename(p)[4:-4]))
    for path in reversed(runs):
        if pass_rate(path):
            return path
    return None


def _usd(tokens_in, tokens_out, price):
    return (tokens_in * price["input"] + tokens_out * price["output"]) / 1e6


def run(limit=None, wait=0.0, rate_from=None):
    cfg = load_json(CONFIG)
    personas = cfg["personas"]
    if abs(sum(p["share"] for p in personas) - 1) > 1e-6:
        raise SystemExit("cost/personas.json: tổng share của personas phải bằng 1.")
    _, bench = read_csv(BENCHMARK)
    inputs = [r["input"] for r in bench]
    rng = random.Random(cfg.get("seed", 0))
    n_sessions = limit or cfg.get("sessions", 50)

    started = stamp()
    rows, trace = [], []
    for s in range(1, n_sessions + 1):
        persona = rng.choices(personas, weights=[p["share"] for p in personas])[0]
        turns = [rng.choice(inputs) for _ in range(persona.get("turns_per_session", 1))]
        agg = {"models": set(), "model_calls": 0, "tool_calls": 0, "tokens_in": 0, "tokens_out": 0,
               "seconds": 0.0, "error": ""}
        sid = "S%03d" % s
        for text in turns:
            _, summary, events = run_case(sid, text)
            agg["models"].update(summary["models"])
            for k in ("model_calls", "tool_calls", "tokens_in", "tokens_out", "seconds"):
                agg[k] += summary[k]
            agg["error"] = agg["error"] or summary["error"]
            trace += [dict(e, case=sid) for e in events]
        rows.append({"session": sid, "persona": persona["name"], "turns": len(turns),
                     "inputs": " || ".join(t[:80] for t in turns), "model": ", ".join(sorted(agg["models"])),
                     "model_calls": agg["model_calls"], "tool_calls": agg["tool_calls"],
                     "tokens_in": agg["tokens_in"], "tokens_out": agg["tokens_out"],
                     "latency_s": round(agg["seconds"], 3), "error": agg["error"]})
        print("  [%d/%d] %s %s" % (s, n_sessions, sid, persona["name"]))
        if wait and s < n_sessions:
            time.sleep(wait)

    real = any(r["tokens_in"] + r["tokens_out"] > 0 for r in rows)
    name = "simulate-try" if limit else ("simulate-%d" % next_number(COST_DIR, "simulate", ".csv") if real else "simulate-mock")
    run_id = "%s@%s" % (name, started)
    for r in rows:
        r["run_id"] = run_id
    csv_path = os.path.join(COST_DIR, name + ".csv")
    write_csv(csv_path, COLUMNS, rows)
    write_jsonl(os.path.join(TRACES, name + ".jsonl"), [{"run_id": run_id, **e} for e in trace])

    rate_path = rate_from or _latest_scored_run()
    rate = pass_rate(rate_path) if rate_path else None
    summary = _summarize(cfg, rows, run_id, rate_path, rate)
    md_path = os.path.join(COST_DIR, name + "-summary.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(summary)
    print(summary)
    print("Đã ghi %s và %s." % (rel(csv_path), rel(md_path)))
    if not real:
        print("Không có token nào: kiểm tra .env. Lượt này không tính.")
    return 0


def _summarize(cfg, rows, run_id, rate_path, rate):
    n = len(rows)
    t_in = sum(r["tokens_in"] for r in rows) / n
    t_out = sum(r["tokens_out"] for r in rows) / n
    uses = sum(p["share"] * p["uses_per_month"] for p in cfg["personas"])
    users = cfg.get("users", {})
    lines = ["# Mô phỏng chi phí — %s" % run_id, "",
             "- Số phiên: %d · token trung bình / phiên: vào %.0f · ra %.0f" % (n, t_in, t_out),
             "- Số câu / người nạp / tháng (bình quân theo tỉ lệ persona): %.0f" % uses]
    if rate:
        ok, total, _ = rate
        lines.append("- Tỉ lệ đạt: %d/%d (%.0f%%) từ `%s`" % (ok, total, 100.0 * ok / total, rel(rate_path)))
    else:
        lines.append("- Chưa có lượt eval đã chấm: chi phí / câu duyệt đúng tính với tỉ lệ đạt 100%.")
    p_ok = (rate[0] / rate[1]) if rate and rate[0] else 1.0
    lines += ["", "| Model | USD / phiên | USD / câu duyệt đúng | " +
              " | ".join("USD / tháng (%s: %s người)" % (k, users[k]) for k in ("low", "base", "high") if k in users) + " |",
              "|---|---|---|" + "---|" * sum(k in users for k in ("low", "base", "high"))]
    for price in cfg.get("prices", []):
        per = _usd(t_in, t_out, price)
        monthly = [per * uses * users[k] for k in ("low", "base", "high") if k in users]
        lines.append("| %s | %.5f | %.5f | %s |" % (price["model"], per, per / p_ok,
                                                   " | ".join("%.2f" % m for m in monthly)))
    lines += ["", "Token đo trên model thật của lượt chạy; giá của model khác chỉ là quy đổi theo cùng số token."]
    return "\n".join(lines) + "\n"
