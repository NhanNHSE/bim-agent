# Bảng điểm bộ chấm: qwen3.5-9b-nang-cap

Model qwen3.5-9b · render có · cập nhật 2026-12-12 03:32

Đã chạy xong **2/2** lần (0 lần đang dở) · máy chấm đạt **0/2** · 62 lượt gọi AI · 76,7 phút

Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì "đạt" = code xác nhận không còn lỗi và điểm ảnh đạt ngưỡng.

| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) | Tiêu chí hay trượt |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1/1 | 0/1 | hỏi lại 1 | 0 % | 1 | 21 | 20,2 phút | kết quả (1), chuẩn IFC (1), số tầng (1), chiều cao (1), cạnh ngắn (1), cạnh dài (1) |
| 03-biet-thu-tan-co-dien | 1/1 | 0/1 | hết vòng 1 | 0 % | 1 | 41 | 56,5 phút | kết quả (1), chuẩn IFC (1), số tầng (1), chiều cao (1), cạnh ngắn (1), cạnh dài (1) |

## Chưa dựng được (agent tự ghi)

- 02-nha-cap-4-mai-thai: Mái Thái (kiểu mái đặc trưng của kiến trúc Việt Nam) - thư viện có mái cong/chop/bang/ton nhưng không rõ liệu mái Thái có được hỗ trợ hay không; Hiên uống trà rộng phía trước như một không gian mở độc đáo
- 03-biet-thu-tan-co-dien: Mái Thái nhiều lớp phức tạp (thư viện chỉ có chop, bang, cong, ton); Màu sắc cụ thể ngói nâu đỏ (sẽ dùng ngoi_nau_do); Lan can con tiện màu trắng cụ thể (sẽ dùng lan_can=con_tien với son_trang); Phào chỉ quanh cửa sổ chi tiết; Vòm cửa chi tiết; Hệ thống điện nước, HVAC

## Từng lần chạy

| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |
|---|---|---|---|---|---|---|---|---|
| 02-nha-cap-4-mai-thai | 1 | chưa đạt | hỏi lại | – | – (–) | 0/18 | kết quả, chuẩn IFC, số tầng, chiều cao, cạnh ngắn, cạnh dài, IfcWall, IfcSlab, IfcRoof, IfcColumn, IfcWindow, IfcDoor, phòng 'ngủ', phòng 'khách', phòng 'bếp', phòng 'WC', phòng 'hiên', vật liệu 'ngói' | 02-nha-cap-4-mai-thai/lan-1 |
| 03-biet-thu-tan-co-dien | 1 | chưa đạt | hết vòng | – | – (–) | 0/26 | kết quả, chuẩn IFC, số tầng, chiều cao, cạnh ngắn, cạnh dài, IfcWall, IfcSlab, IfcRoof, IfcColumn, IfcRailing, IfcWindow, IfcDoor, IfcStair, IfcCovering, phòng 'khách', phòng 'ăn', phòng 'bếp', phòng 'ngủ', phòng 'sinh hoạt', phòng 'thờ', phòng 'giặt', phòng 'sân thượng', vật liệu 'ngói', vật liệu 'sơn', vật liệu 'kính' | 03-biet-thu-tan-co-dien/lan-1 |
