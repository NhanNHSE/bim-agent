# Bảng điểm bộ chấm: gemini-3.8-flash-7fe6bd

Model gemini-3.8-flash · render có · cập nhật 2026-12-05 19:48

Đã chạy xong **3/3** lần (0 lần đang dở) · máy chấm đạt **1/3** · 77 lượt gọi AI · 39,8 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1/1 | 0/1 | hết vòng 1 | 90 % | 8 | 34 | 16,9 phút | kết quả (1) |
| 03-biet-thu-tan-co-dien | 1/1 | 0/1 | hết vòng 1 | 90 % | 8 | 41 | 22,5 phút | kết quả (1), chiều cao (1), IfcWall (1) |
| 12-mo-ta-mau-thuan | 1/1 | 1/1 | hỏi lại 1 | 100 % | 0 | 2 | 0,4 phút |  |

## Chưa dựng được (agent tự ghi)

- 02-nha-cap-4-mai-thai: Bàn ghế ngồi uống trà ngoại thất (chưa có mô hình nội/ngoại thất rời); Mái Thái giao nhau kiểu chữ T/L phức tạp (thư viện chỉ hỗ trợ mái chóp trên từng khối HCN)
- 03-biet-thu-tan-co-dien: Mái Thái nhiều tầng/nhiều đầu hồi (thư viện hiện chỉ có mái chóp 4 dốc kieu=chop)
- 12-mo-ta-mau-thuan: Hồ bơi (chưa có trong thư viện cấu kiện); Thang máy cao tầng (công trình 12 tầng cần thang máy chuyên dụng)

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1 | chưa đạt | hết vòng | v015 | – (5,4) | 17/18 | kết quả | 02-nha-cap-4-mai-thai/lan-1 |
| 03-biet-thu-tan-co-dien | 1 | chưa đạt | hết vòng | v020 | – (5,6) | 23/26 | kết quả, chiều cao, IfcWall | 03-biet-thu-tan-co-dien/lan-1 |
| 12-mo-ta-mau-thuan | 1 | đạt | hỏi lại | – | – (–) | 2/2 |  | 12-mo-ta-mau-thuan/lan-1 |
