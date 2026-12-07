"""Tạo tài khoản DEMO cho web MathDuel (chỉ dùng trên máy để demo, không phải người dùng thật).

Chạy:  python codebase/seed_demo.py            → tạo tài khoản còn thiếu
       python codebase/seed_demo.py --reset    → xoá mọi người dùng / phiên / trận, đưa elo câu về mức AI gắn, rồi tạo lại

Mật khẩu chung của mọi tài khoản demo nằm ở DEMO_PASSWORD dưới đây và trong docs/demo-accounts.md.
Elo, số trận, số thắng của học sinh demo là số đặt sẵn để thấy nhiều mức elo khác nhau, không phải kết quả thi đấu thật.
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store  # noqa: E402

DEMO_PASSWORD = "mathduel2026"

TEACHERS = [("gv.lan", "Cô Nguyễn Thu Lan"), ("gv.hung", "Thầy Trần Văn Hùng")]
# (tên đăng nhập, họ tên, elo, số trận, số thắng, đã làm test xếp hạng?)
STUDENTS = [
    ("hs.an", "Phạm Minh An", 1680, 34, 25, 1),
    ("hs.binh", "Lê Thanh Bình", 1470, 27, 17, 1),
    ("hs.chi", "Đỗ Khánh Chi", 1270, 19, 10, 1),
    ("hs.dung", "Vũ Tiến Dũng", 1230, 16, 8, 1),
    ("hs.em", "Hoàng Gia Em", 1060, 11, 4, 1),
    ("hs.giang", "Bùi Thu Giang", 880, 8, 2, 1),
    ("hs.moi", "Ngô Bảo Mới", 1000, 0, 0, 0),   # chưa làm test xếp hạng: dùng để demo test
]
TOPICS = ["HAM_SO", "VECTO_OXYZ", "NGUYEN_HAM_TICH_PHAN", "XAC_SUAT", "THONG_KE", "HINH_KHONG_GIAN_CO_DIEN",
          "MU_LOGARIT", "LUONG_GIAC", "DAY_SO_CAP_SO", "TO_HOP"]


def main():
    rnd = random.Random(2026)
    if "--reset" in sys.argv:
        for t in ("users", "sessions", "matches", "answers"):
            store.q("DELETE FROM %s" % t, commit=True)
        store.q("UPDATE questions SET elo=elo_ai, n_attempts=0, n_correct=0", commit=True)
        print("Đã xoá người dùng / phiên / trận và đưa elo câu về mức AI gắn.")
    made = 0
    for u, name in TEACHERS:
        try:
            store.create_user(u, DEMO_PASSWORD, name, "teacher", "Tài khoản demo")
            made += 1
        except ValueError:
            pass
    for u, name, elo, games, wins, placed in STUDENTS:
        topic = {t: round(elo + rnd.uniform(-180, 160)) for t in rnd.sample(TOPICS, 6)} if placed else {}
        try:
            store.create_user(u, DEMO_PASSWORD, name, "student", "Tài khoản demo", elo, topic, placed, games, wins)
            made += 1
        except ValueError:
            pass
    print("Đã tạo %d tài khoản demo. Danh sách: docs/demo-accounts.md" % made)


if __name__ == "__main__":
    main()
