# Bảng điểm bộ chấm: gemini-3.8-flash-e29515

Model gemini-3.8-flash · render có · cập nhật 2026-12-11 06:27

Đã chạy xong **2/2** lần (0 lần đang dở) · máy chấm đạt **0/2** · 32 lượt gọi AI · 16,5 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1/1 | 0/1 | ảnh không lên điểm 1 | 90 % | 5 | 17 | 7,6 phút | kết quả (1) |
| 03-biet-thu-tan-co-dien | 1/1 | 0/1 | ảnh không lên điểm 1 | 90 % | 4 | 15 | 8,9 phút | kết quả (1), IfcRailing (1) |

## Chưa dựng được (agent tự ghi)

- 02-nha-cap-4-mai-thai: Mái Thái đầu hồi chữ A giật cấp (thư viện hiện chỉ hỗ trợ mái chóp 'chop'); Bàn ghế uống trà ngoài hiên (chưa có thư viện nội thất rời ngoài trời)
- 03-biet-thu-tan-co-dien: Cột tròn thực sự đỡ mái/đỡ ban công (trong thư viện cột chỉ mang tính trang trí, sàn ban công tự vươn); Mái Thái giật nhiều lớp phức tạp (thư viện hỗ trợ mái chóp chop gán theo khối)

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1 | chưa đạt | ảnh không lên điểm | v005 | 6 (6) | 17/18 | kết quả | 02-nha-cap-4-mai-thai/lan-1 |
| 03-biet-thu-tan-co-dien | 1 | chưa đạt | ảnh không lên điểm | v002 | 6,1 (6,1) | 24/26 | kết quả, IfcRailing | 03-biet-thu-tan-co-dien/lan-1 |
