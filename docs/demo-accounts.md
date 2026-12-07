# Tài khoản demo — web MathDuel

Chỉ dùng để demo trên máy (`python run.py web` → http://localhost:8000). Không phải người dùng thật. Elo / số trận của học sinh demo là số đặt sẵn để thấy nhiều mức elo khác nhau.

Tạo lại: `python codebase/seed_demo.py --reset` (xoá người dùng, phiên, trận; đưa elo câu về mức AI gắn; tạo lại các tài khoản dưới đây).

**Mật khẩu chung cho mọi tài khoản demo:** `mathduel2026`

| Vai trò | Tên đăng nhập | Họ tên | Elo | Hạng | Ghi chú |
|---|---|---|---|---|---|
| Giáo viên | `gv.lan` | Cô Nguyễn Thu Lan | — | — | nạp đề, duyệt câu |
| Giáo viên | `gv.hung` | Thầy Trần Văn Hùng | — | — | |
| Học sinh | `hs.an` | Phạm Minh An | 1680 | Kim cương | 34 trận |
| Học sinh | `hs.binh` | Lê Thanh Bình | 1470 | Bạch kim | 27 trận |
| Học sinh | `hs.chi` | Đỗ Khánh Chi | 1270 | Vàng | ghép PvP được ngay với `hs.dung` |
| Học sinh | `hs.dung` | Vũ Tiến Dũng | 1230 | Vàng | |
| Học sinh | `hs.em` | Hoàng Gia Em | 1060 | Bạc | |
| Học sinh | `hs.giang` | Bùi Thu Giang | 880 | Đồng | |
| Học sinh | `hs.moi` | Ngô Bảo Mới | — | — | chưa làm test xếp hạng: dùng để demo test |

Hạng theo elo: Đồng < 950 · Bạc 950–1149 · Vàng 1150–1349 · Bạch kim 1350–1549 · Kim cương ≥ 1550.

Học sinh mới tự đăng ký được ở trang đăng nhập. Tài khoản giáo viên chỉ tạo bằng `codebase/seed_demo.py`.

**Demo PvP người với người:** mở 2 cửa sổ (1 cửa sổ thường + 1 cửa sổ ẩn danh), đăng nhập `hs.chi` và `hs.dung`, cả hai bấm "Tìm đối thủ".
