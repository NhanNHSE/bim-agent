# Bảng điểm bộ chấm: qwen4-35b-a3b-365755

Model qwen4-35b-a3b · render có · cập nhật 2026-12-17 03:23

Đã chạy xong **2/2** lần (0 lần đang dở) · máy chấm đạt **0/2** · 72 lượt gọi AI · 127 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1/1 | 0/1 | ảnh không lên điểm 1 | 90 % | 3 | 23 | 20 phút | kết quả (1) |
| 03-biet-thu-tan-co-dien | 1/1 | 0/1 | hết vòng 1 | 0 % | 8 | 49 | 106,9 phút | kết quả (1), chuẩn IFC (1), số tầng (1), chiều cao (1), cạnh ngắn (1), cạnh dài (1) |

## Chưa dựng được (agent tự ghi)

- 02-nha-cap-4-mai-thai: Không có gói phong cách riêng 'mái Thái' / nhà quê — dùng gói gần nhất (truyền thống) và đổi màu vật liệu; Hiên chỉ là phòng hở trong khối, chưa có mái hiên/sảnh riêng nhô ra; Chưa có chi tiết trang trí hoa văn, lam gỗ riêng cho hiên
- 03-biet-thu-tan-co-dien: Mái Thái nhiều lớp (nhiều tầng mái xếp lớp) — thư viện chỉ có mái chóp/bằng/cong/tôn một lớp; sẽ dùng mái chóp ngói nâu đỏ vươn 0,8 m; Cột thật sự chịu lực đỡ ban công — cột trong thư viện chỉ là trang trí, kết cấu do máy sinh tự động; Phào chỉ trắng quanh cửa sổ như một lớp chi tiết riêng — gói tân cổ điển có sẵn phào chỉ nhưng không kiểm soát riêng từng vị trí

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1 | chưa đạt | ảnh không lên điểm | v005 | 5,8 (5,8) | 17/18 | kết quả | 02-nha-cap-4-mai-thai/lan-1 |
| 03-biet-thu-tan-co-dien | 1 | chưa đạt | hết vòng | – | – (–) | 0/26 | kết quả, chuẩn IFC, số tầng, chiều cao, cạnh ngắn, cạnh dài, IfcWall, IfcSlab, IfcRoof, IfcColumn, IfcRailing, IfcWindow, IfcDoor, IfcStair, IfcCovering, phòng 'khách', phòng 'ăn', phòng 'bếp', phòng 'ngủ', phòng 'sinh hoạt', phòng 'thờ', phòng 'giặt', phòng 'sân thượng', vật liệu 'ngói', vật liệu 'sơn', vật liệu 'kính' | 03-biet-thu-tan-co-dien/lan-1 |
