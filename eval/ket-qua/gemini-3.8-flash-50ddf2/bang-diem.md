# Bảng điểm bộ chấm: gemini-3.8-flash-50ddf2

Model gemini-3.8-flash · render có · cập nhật 2026-12-11 13:12

Đã chạy xong **2/2** lần (0 lần đang dở) · máy chấm đạt **0/2** · 50 lượt gọi AI · 27,2 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 05-chung-cu-9-tang | 2/2 | 0/2 | ảnh không lên điểm 2 | 90 % | 6,5 | 25 | 13,6 phút | kết quả (2), số tầng (1), chiều cao (1), cạnh ngắn (1), IfcWall (1) |

## Chưa dựng được (agent tự ghi)

- 05-chung-cu-9-tang: Chia chi tiết các phòng (2 phòng ngủ, bếp, wc) bên trong từng căn hộ (thư viện dựng mỗi căn hộ thành một không gian loai can_ho); Chia chi tiết các phòng chức năng (2 phòng ngủ, bếp, wc riêng) bên trong từng căn hộ (thư viện hiện tại quy định loại phòng can_ho dựng thành một không gian mở đại diện cho một căn hộ)

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 05-chung-cu-9-tang | 1 | chưa đạt | ảnh không lên điểm | v008 | 6,2 (6,2) | 19/22 | kết quả, số tầng, chiều cao | 05-chung-cu-9-tang/lan-1 |
| 05-chung-cu-9-tang | 2 | chưa đạt | ảnh không lên điểm | v006 | 6,8 (6,8) | 19/22 | kết quả, cạnh ngắn, IfcWall | 05-chung-cu-9-tang/lan-2 |
