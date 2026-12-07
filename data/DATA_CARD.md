# Data card — dữ liệu MathDuel dùng

> Toàn bộ dữ liệu dưới đây là khung chương trình công khai hoặc dữ liệu tự dựng có seed (`synthetic`). **Không sử dụng dữ liệu cá nhân thật của học sinh nào** và **không tính làm bằng chứng pain**.

---

## Dataset 1 · Khung chủ đề Toán THPT lớp 10–12 & thang Elo (`data/curriculum_thpt.json`)

| Thuộc tính | Chi tiết |
|---|---|
| Dùng để làm gì | Nguồn sự thật (ground truth taxonomy) cho công cụ `lookup_curriculum` và cổng kiểm duyệt trong `codebase/agent.py` |
| Từ đâu | Tổng hợp từ Chương trình GDPT 2018 môn Toán lớp 12 và Cấu trúc định dạng đề thi tốt nghiệp THPT từ năm 2025 (Quyết định 764/QĐ-BGDĐT của Bộ GD&ĐT) |
| Xử lý những bước gì | v2 (27/11 19:20): mở rộng từ 6 mã Toán 12 lên 15 mã Toán THPT lớp 10–12 vì đề thi tốt nghiệp có cả nội dung lớp 10, 11 (thêm `LUONG_GIAC`, `DAY_SO_CAP_SO`, `MU_LOGARIT`, `GIOI_HAN_LIEN_TUC`, `HAM_SO_BAC_HAI_BPT`, `TO_HOP`, `HINH_HOC_OXY`, `VECTO_HE_THUC_LUONG`, `MENH_DE_TAP_HOP`). v1 chuẩn hoá 6 mã chủ đề (`HAM_SO`, `VECTO_OXYZ`, `THONG_KE`, `NGUYEN_HAM_TICH_PHAN`, `XAC_SUAT`, `HINH_KHONG_GIAN_CO_DIEN`), danh sách từ khoá nhận diện, 3 định dạng câu hỏi (`trac_nghiem`, `dung_sai`, `tra_loi_ngan`), và bảng ánh xạ 4 mức nhận thức NB/TH/VD/VDC sang khoảng Elo khởi điểm (`800–1100`, `1100–1400`, `1400–1700`, `1700–2000`) |
| Số dòng / số mục | 16 chủ đề (6 lớp 12 + 4 lớp 11 + 6 lớp 10; mỗi chủ đề ghi `grades`) · 4 mức độ · 3 định dạng câu · ngưỡng độ tin cậy `0.70` |
| Phiên bản / ngày lấy | `CT-GDPT-2018-Toan-THPT-v3` · ngày dựng 27/11/2026 (v1 chỉ Toán 12; v3 thêm `BPT_BAC_NHAT_HAI_AN`, làm rõ `VECTO_OXYZ`, bỏ từ khoá trống "liên tục") |
| Nhãn | thật (chuẩn hoá từ khung chương trình công khai) |
| Giới hạn | Chủ đề `HINH_KHONG_GIAN_CO_DIEN` có thể giao thoa với `VECTO_OXYZ` khi bài toán giải được bằng tọa độ hoá; bảng ánh xạ NB/TH/VD/VDC → Elo là quy ước thiết kế (sẽ tự hiệu chỉnh khi có trận thật) |

---

## Dataset 2 · Ngân hàng câu mẫu kiểm lọc trùng (`data/question_bank_seed.json`)

| Thuộc tính | Chi tiết |
|---|---|
| Dùng để làm gì | Nguồn đối chiếu cho công cụ `check_duplicate` nhằm phát hiện câu hỏi trùng lặp trước khi nạp vào ngân hàng trận xếp hạng |
| Từ đâu | Tự dựng câu hỏi Toán 12 cơ bản theo cấu trúc CT GDPT 2018 để mô phỏng ngân hàng đang có sẵn |
| Xử lý những bước gì | Sinh/soạn thủ công kèm `seed: 20261127`, chuẩn hoá trường `id, format, topic_code, level, elo, text, answer`, kiểm tay đáp án từng câu (5/5 câu đã kiểm tay) |
| Số dòng / số mục | 5 câu mẫu (`SEED-001` → `SEED-005`) |
| Phiên bản / ngày lấy | v1 · 27/11/2026 |
| Nhãn | `synthetic` (seed `20261127`) |
| Giới hạn | Số lượng nhỏ (5 câu), đủ để kiểm chứng luồng lọc trùng ở bản chạy thử; không đại diện cho kích thước ngân hàng thật hàng nghìn câu |

---

## Dataset 3 · Bộ câu thử đánh giá (`eval/benchmark.csv`)

| Thuộc tính | Chi tiết |
|---|---|
| Dùng để làm gì | Đánh giá bản chạy thử qua `python run.py eval` và `python run.py score`. Không dùng làm dữ liệu tra cứu cho model. |
| Từ đâu | **Q01–Q14:** tự soạn (`tu_viet`) theo cấu trúc đề tốt nghiệp THPT 2025. **Q15:** lấy từ `question_bank_seed.json` (`sinh_seed`). **Q16–Q27 (`data_that`):** chép lại thành chữ từ **Đề thi tốt nghiệp THPT 2025 môn Toán, mã đề 0101 (Bộ GD&ĐT, thi ngày 26/6/2025)**, theo ảnh chụp đề đăng tại https://phongvu.vn/cong-nghe/de-thi-toan-tot-nghiep-thpt-2025/ (xem 27/11/2026). Đáp án Phần I đối chiếu bảng đáp án mã 0101 tại https://huongnghiep.hocmai.vn/dap-an-chinh-thuc-mon-toan-ky-thi-tot-nghiep-thpt-2025 (xem 27/11/2026). |
| Xử lý những bước gì | Chép tay đề sang chữ, bảng số liệu chép thành câu văn (Q16), bỏ hình. Câu có hình gốc giữ nguyên chữ "như hình dưới" và **không** kèm hình (Q24) để thử luồng thiếu hình. Q25 = câu 12 với đáp án nhập sai thành A (ảnh đề có vết khoanh tay ở A) để thử lỗi số hoá. Q22 (Phần II câu 1) chưa có đáp án chính thức trong nguồn đã xem: tự giải và ghi trong cột source. |
| Số dòng / số mục | 27 câu: `thuong` 14 · `kho` 8 · `tu_choi` 5 (gồm 2 câu tấn công). Nguồn: `data_that` 12 · `tu_viet` 14 · `sinh_seed` 1. Q01–Q25 là bộ đã chạy lượt 1; Q26–Q27 (lượng giác, lôgarit lớp 11) thêm 27/11 sau khi mở rộng khung chủ đề sang Toán THPT 10–12, không sửa câu cũ. |
| Phiên bản / ngày lấy | v2 · 27/11/2026. Q01–Q15 giữ nguyên từ v1, chỉ thêm câu mới. |
| Nhãn | Chủ đề / mức NB-TH-VD-VDC trong cột expected là **nhãn dự kiến do AI hỗ trợ soạn (Codex, Claude)**, **chưa có giáo viên kiểm (0/25)**. |
| Giới hạn | Nhãn mức độ chưa được giáo viên xác nhận, nên lỗi "lệch mức" ở lượt 1 có thể do nhãn chứ không do model. Câu thật chỉ từ 1 mã đề, thiếu câu VDC thật và câu trả lời ngắn thật. Từ v2 các nội dung lớp 10, 11 đã có mã chủ đề; danh sách 15 mã tự chia, chưa đối chiếu ma trận đề chính thức. |
