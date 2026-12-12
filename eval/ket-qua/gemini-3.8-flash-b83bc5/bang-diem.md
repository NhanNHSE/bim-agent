# Bảng điểm bộ chấm: gemini-3.8-flash-b83bc5

Model gemini-3.8-flash · render có · cập nhật 2026-12-11 16:24

Đã chạy xong **3/6** lần (1 lần đang dở) · máy chấm đạt **0/3** · 80 lượt gọi AI · 58,6 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 0/2 | 0/0 |  | – | – | – | – |  |
| 03-biet-thu-tan-co-dien | 1/2 | 0/1 | ảnh không lên điểm 1 | 100 % | 5 | 20 | 17,9 phút | kết quả (1) |
| 07-van-phong-7-tang | 2/2 | 0/2 | ảnh không lên điểm 2 | 90 % | 6,5 | 23,5 | 13,2 phút | kết quả (2), cạnh ngắn (1) |

## Chưa dựng được (agent tự ghi)

- 03-biet-thu-tan-co-dien: Mái Thái giao nhau phức tạp / nhiều lớp mái chồng lớp (thư viện hỗ trợ mái chóp đơn trên từng khối); Cột thật sự đỡ ban công / kết cấu sảnh riêng (cột trong thư viện là cột trang trí)
- 07-van-phong-7-tang: Chi tiết cụm 3 thang máy chung giếng (thư viện dựng từng giếng thang_may độc lập); Hệ thống MEP chi tiết (chiller/VRV, BMS, trạm biến áp, sprinkler); Hệ thống điều hòa trung tâm VRV/chiller, hệ thống BMS và PCCC chi tiết trên bản vẽ cơ điện; Chi tiết chia cabin vệ sinh nam nữ riêng biệt bên trong cụm WC đơn

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1 | đang dở | | | | | | 02-nha-cap-4-mai-thai/lan-1 |
| 03-biet-thu-tan-co-dien | 1 | chưa đạt | ảnh không lên điểm | v008 | 6,1 (6,1) | 25/26 | kết quả | 03-biet-thu-tan-co-dien/lan-1 |
| 07-van-phong-7-tang | 1 | chưa đạt | ảnh không lên điểm | v006 | 6,8 (6,8) | 19/21 | kết quả, cạnh ngắn | 07-van-phong-7-tang/lan-1 |
| 02-nha-cap-4-mai-thai | 2 | chưa chạy | | | | | | 02-nha-cap-4-mai-thai/lan-2 |
| 03-biet-thu-tan-co-dien | 2 | chưa chạy | | | | | | 03-biet-thu-tan-co-dien/lan-2 |
| 07-van-phong-7-tang | 2 | chưa đạt | ảnh không lên điểm | v006 | 6,4 (6,4) | 20/21 | kết quả | 07-van-phong-7-tang/lan-2 |
