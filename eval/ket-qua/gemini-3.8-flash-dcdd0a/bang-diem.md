# Bảng điểm bộ chấm: gemini-3.8-flash-dcdd0a

Model gemini-3.8-flash · render có · cập nhật 2026-12-05 20:06

Đã chạy xong **3/3** lần (0 lần đang dở) · máy chấm đạt **1/3** · 43 lượt gọi AI · 16,6 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1/1 | 0/1 | ảnh không lên điểm 1 | 90 % | 6 | 26 | 8,3 phút | kết quả (1) |
| 03-biet-thu-tan-co-dien | 1/1 | 0/1 | ảnh không lên điểm 1 | 100 % | 3 | 15 | 7,9 phút | kết quả (1) |
| 12-mo-ta-mau-thuan | 1/1 | 1/1 | hỏi lại 1 | 100 % | 0 | 2 | 0,4 phút |  |

## Chưa dựng được (agent tự ghi)

- 02-nha-cap-4-mai-thai: Mái Thái giao nhau kiểu chữ A nhiều tầng mái (thư viện hiện chỉ hỗ trợ mái chóp 'chop'); Mái che riêng cho hiên trước (thư viện chưa hỗ trợ mái hiên công xôn hay cột đỡ mái hiên riêng); Nội thất rời như bàn ghế uống trà ngoài hiên
- 03-biet-thu-tan-co-dien: Mái Thái đa diện phức tạp (thư viện chỉ hỗ trợ mái chóp 4 dốc kieu='chop'); Cột đỡ ban công sảnh tầng 2 (thư viện cột chỉ mang tính trang trí độc lập, không liên kết chịu lực với ban công)
- 12-mo-ta-mau-thuan: Hồ bơi (thư viện chưa hỗ trợ cấu kiện hồ bơi)

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1 | chưa đạt | ảnh không lên điểm | v005 | 6,5 (6,5) | 17/18 | kết quả | 02-nha-cap-4-mai-thai/lan-1 |
| 03-biet-thu-tan-co-dien | 1 | chưa đạt | ảnh không lên điểm | v005 | 6,1 (6,1) | 25/26 | kết quả | 03-biet-thu-tan-co-dien/lan-1 |
| 12-mo-ta-mau-thuan | 1 | đạt | hỏi lại | – | – (–) | 2/2 |  | 12-mo-ta-mau-thuan/lan-1 |
