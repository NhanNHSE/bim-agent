# Bảng điểm bộ chấm: gemini-3.8-flash-c0b097

Model gemini-3.8-flash · render có · cập nhật 2026-12-11 07:34

Đã chạy xong **2/2** lần (0 lần đang dở) · máy chấm đạt **0/2** · 34 lượt gọi AI · 16,2 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 08-truong-tieu-hoc | 2/2 | 0/2 | đạt 1, ảnh không lên điểm 1 | 90 % | 4 | 17 | 8,1 phút | IfcWall (2), kết quả (1) |

## Chưa dựng được (agent tự ghi)

- 08-truong-tieu-hoc: Thiết bị trường học chuyên dụng, bàn ghế học sinh, bảng chống loá, thiết bị PCCC chuyên dụng; Cửa đi 2 cánh mở ra ngoài tiêu chuẩn lớp học (thư viện hiện có cửa kính, cửa gỗ quy chuẩn chung); Thư viện hiện chưa hỗ trợ mái ngói phức tạp hình chữ U liền khối hoặc mái bằng seno thu nước trường học (hiện dùng mái chóp riêng theo từng khối chữ nhật); Chưa có ký hiệu trang thiết bị trường học chuyên dụng (bảng đen, bàn ghế học sinh, bục giảng)

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 08-truong-tieu-hoc | 1 | chưa đạt | đạt | v005 | 7,2 (7,2) | 20/21 | IfcWall | 08-truong-tieu-hoc/lan-1 |
| 08-truong-tieu-hoc | 2 | chưa đạt | ảnh không lên điểm | v003 | 6,5 (6,5) | 19/21 | kết quả, IfcWall | 08-truong-tieu-hoc/lan-2 |
