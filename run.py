"""MathDuel — một lệnh cho mọi việc (Python 3.10+, chỉ thư viện chuẩn).

  python run.py                         nhập câu hỏi, xem kết quả kiểm duyệt (gõ dòng trống 2 lần để thoát)
  python run.py web                     chạy web tại http://localhost:8000
  python run.py check                   kiểm eval/benchmark.csv và eval/metric_spec.json
  python run.py eval [--try N] [--wait S] [--fake]
  python run.py score eval/run-N.csv
  python run.py simulate [--try N] [--wait S] [--rate-from eval/run-N.csv]
"""
import argparse
import os
import runpy
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import common  # noqa: E402  (đặt encoding UTF-8 cho console và thêm codebase/ vào sys.path)


def interactive():
    print("MathDuel — dán một câu hỏi (kèm '| Đáp án nguồn: …' nếu có) rồi Enter. Dòng trống 2 lần để thoát.")
    blanks = 0
    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not text:
            blanks += 1
            if blanks >= 2:
                return 0
            continue
        blanks = 0
        output, s, _ = common.run_case("cli", text)
        print(output or "[lỗi] " + s["error"])
        print("   model: %s · %d lần gọi model · %d lần gọi công cụ · token vào %d / ra %d"
              % (", ".join(s["models"]) or "—", s["model_calls"], s["tool_calls"], s["tokens_in"], s["tokens_out"]))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="run.py", description="MathDuel")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("web", help="chạy web")
    sub.add_parser("check", help="kiểm bộ câu thử và metric")
    p_eval = sub.add_parser("eval", help="chạy bộ câu thử")
    p_eval.add_argument("--try", dest="limit", type=int, nargs="?", const=3, help="chỉ chạy N câu đầu (mặc định 3)")
    p_eval.add_argument("--wait", type=float, default=0, help="nghỉ S giây giữa hai câu")
    p_eval.add_argument("--fake", action="store_true", help="không gọi agent, chỉ thử bộ chạy")
    p_score = sub.add_parser("score", help="tính tỉ lệ đạt")
    p_score.add_argument("path")
    p_sim = sub.add_parser("simulate", help="mô phỏng chi phí")
    p_sim.add_argument("--try", dest="limit", type=int, nargs="?", const=10, help="chỉ chạy N phiên (mặc định 10)")
    p_sim.add_argument("--wait", type=float, default=0)
    p_sim.add_argument("--rate-from", help="lượt eval đã chấm để lấy tỉ lệ đạt")
    args = parser.parse_args(argv)

    if args.cmd is None:
        return interactive()
    if args.cmd == "web":
        sys.argv = [os.path.join(ROOT, "codebase", "web.py")]
        runpy.run_path(sys.argv[0], run_name="__main__")
        return 0
    import evaluate
    if args.cmd == "check":
        return evaluate.check()
    if args.cmd == "eval":
        return evaluate.run(limit=args.limit, wait=args.wait, fake=args.fake)
    if args.cmd == "score":
        return evaluate.score(args.path)
    import simulate
    return simulate.run(limit=args.limit, wait=args.wait, rate_from=args.rate_from)


if __name__ == "__main__":
    sys.exit(main())
