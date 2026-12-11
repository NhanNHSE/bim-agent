# Thiết kế bim-agent (bản xây lại)

> Trạng thái: **đã duyệt với chủ dự án ngày 2026-12-04**, qua 7 phần, mỗi phần duyệt riêng.
> Làm trên nhánh `rebuild`. Bản cũ ở tag `legacy-v1`; vì sao bỏ và các bài học: [legacy-v1.md](legacy-v1.md).
> Bản phác giao diện (riêng tư, chủ dự án xem được): https://claude.ai/artifact/7nsSgTnFRAJ8rbJRqzaWos

## 1. Tóm tắt

- **Làm gì:** người dùng **mô tả công trình bằng lời**. Một AI agent tự thiết kế, tự kiểm tra, tự sửa cho tới khi đạt, rồi trả về 4 đầu ra:
  1. xem 3D và ảnh render đẹp;
  2. file IFC để làm tiếp trong Revit hoặc ArchiCAD;
  3. bản vẽ 2D (PDF, DXF);
  4. khối lượng và chi phí ước tính.
- **Vì sao xây lại:** hai bản trước (bim-agent v1, BIM-Assistant) cho **kết quả trông kém**. Có ba nguyên nhân:
  - mọi cấu kiện chỉ là hộp chữ nhật;
  - tô bóng phẳng;
  - quan trọng nhất là **không có vòng lặp tự hoàn thiện**: máy dựng một lần rồi trả kết quả, không ai nhìn lại.
- **Cho ai:** bất kỳ ai có nhu cầu. Người mới dùng được ngay, người tìm hiểu sâu thì dùng được tối ưu (dễ bắt đầu, có chiều sâu).
- **Mức "đúng" của bản đầu:** đạt cả 4 mức:
  1. đúng mô tả và đẹp ngang 6 ảnh mẫu;
  2. hợp lý về công năng;
  3. đúng QCVN/TCVN;
  4. kết cấu sơ bộ hợp lý.

  Bản đầu chỉ cam kết đủ 4 mức cho **nhà ở thấp tầng** (nhà phố, nhà cấp 4, biệt thự, villa; tối đa 5 tầng, bê tông cốt thép). Loại công trình khác vẫn dựng hình, nhưng gắn nhãn "chưa kiểm quy chuẩn và kết cấu".
- **Ràng buộc:**
  - chạy trên máy của chủ dự án, không có hạn chót;
  - **ưu tiên ổn định và nhẹ máy hơn tốc độ**;
  - chi phí AI có giới hạn.
- **Không làm trong bản đầu:**
  - mái cong (trừ mái chùa ở đợt 5, quyết định 29);
  - đăng nhập và nhiều người dùng;
  - chạy trên máy chủ;
  - thay thế dự toán chính thức hay việc kiểm tra của kỹ sư có chứng chỉ.
- **Mục tiêu phụ:** làm portfolio. Sản phẩm phải là một AI agent thật: có công cụ, có vòng lặp, có bộ chấm đo được.

## 2. Giả định

| Giả định | Hệ quả nếu sai |
|---|---|
| AI lúc chạy là Gemini, gọi bằng key Google AI Studio của chủ dự án. Gói miễn phí có giới hạn số lượt, và Google có thể dùng dữ liệu gửi lên | Chỉ gửi lời mô tả và ảnh xem trước, không gửi file. AI nằm sau một lớp giao tiếp để đổi sang nhà cung cấp khác |
| Blender 5.2.5 LTS + Bonsai 0.9.0-post1 chạy ngầm dựng được đủ cấu kiện, bản vẽ và render | Đã thử nhanh: cửa, cửa sổ, cầu thang, mái, lan can, render EEVEE, xuất glTF đều chạy được. Bản vẽ chạy ngầm chưa thử |
| Máy chỉ có một người dùng và chạy một dự án mỗi lúc | Hàng đợi việc nặng chỉ cần một luồng |
| Điều khoản QCVN/TCVN cần dùng thu thập được và được người xác nhận | Chưa có thì luật kiểm tra ghi "[điều khoản]" và không được coi là đạt quy chuẩn |
| Số liệu mong đợi của 12 ca do Claude đặt, chưa có kỹ sư duyệt | Bộ chấm đo sự ổn định của agent, chưa phải chứng nhận chuyên môn |

## 3. Thiết kế

### 3.1 Nền tảng (phương án A)

Ứng dụng web chạy trên máy người dùng (localhost). Phía sau là **Blender + Bonsai chạy ngầm**, mỗi lần chạy là một tiến trình riêng. Agent điều khiển mọi thứ qua bộ công cụ. Thư viện cụ thể (web, hàng đợi, lưu trữ) chọn ở bước lập kế hoạch và ghi vào `ARCHITECTURE.md`.

### 3.2 Agent

- **Một agent duy nhất** (Gemini) có bộ công cụ, chạy theo vòng lặp. Không dùng nhiều agent.
- **Công cụ** (tên dự kiến):
  - `hieu_yeu_cau`: tách mô tả thành yêu cầu rõ ràng và những điều phải tự quyết;
  - `sua_thiet_ke`: sửa bản thiết kế;
  - `kiem_tra`: kiểm tra công năng, quy chuẩn, kết cấu trên bản thiết kế;
  - `dung_ifc`: dựng mô hình bằng Blender + Bonsai;
  - `render_xem_truoc`: render ảnh nhẹ;
  - `tu_cham_anh`: agent nhìn ảnh, chấm theo tiêu chí hình ảnh;
  - `xuat_file`: xuất IFC, glTF, PDF, DXF, bảng khối lượng.
- **Code quyết định đạt hay không**, không phải AI. AI chỉ đề xuất cách sửa.
- Mọi bước hiện lên giao diện để người dùng theo dõi.

### 3.3 Bản thiết kế

Đây là dữ liệu trung tâm. Bản thiết kế **ghi ý đồ chứ không ghi hình học**, gồm:
- loại công trình (nhà ở, trường học, chung cư, văn phòng, chùa, nhà xưởng; quyết định 30);
- khu đất;
- khối nhà;
- tầng;
- phòng, tường, cửa (chọn từ **thư viện cấu kiện**);
- mái;
- kết cấu;
- **gói phong cách**;
- danh sách **giả định**: những điều agent tự quyết vì mô tả không nói tới.

Tính chất:
- Có khuôn mẫu (schema) để code kiểm tra trước khi dựng.
- Lưu theo **phiên bản**; không bao giờ ghi đè bản cũ.
- **Dựng tất định:** cùng một bản thiết kế luôn ra cùng một file IFC.
- **Tầng điển hình** (quyết định 31): tầng ghi `giong_tang` nhận lại phòng, cửa, ban công, cột của tầng mẫu. Bản lưu chỉ có
  tầng mẫu; dựng, kiểm tra, vẽ đều chạy trên bản đã nở. Bản sao mang id `<id gốc>~<id tầng>`, nên từ hình 3D hay một phát
  hiện luôn lần được về mục gốc.
- **Phòng hở** (quyết định 34): phòng ghi `ho` (hành lang hở, hiên) không có tường ở các cạnh giáp ngoài trời. Cột khung
  tự sinh dọc mép đó lộ ra thành hàng cột và được sơn; lan can chạy dọc các cạnh đó từ tầng 2; ở tầng 1 phòng hở là lối
  vào từ sân.

Mọi đầu ra đều sinh từ **một file IFC duy nhất của mỗi phiên bản**.

### 3.4 Vòng lặp tự hoàn thiện

```
① hiểu mô tả → ② sửa bản thiết kế → ③ kiểm tra trên bản thiết kế (công năng, quy chuẩn, kết cấu sơ bộ)
→ ④ dựng IFC, kiểm tra trên hình 3D → ⑤ render xem trước, agent tự chấm → sửa → lặp lại từ ②
```

- Mỗi phát hiện thuộc một trong 3 mức: **lỗi** (phải sửa), **cảnh báo** (ghi vào báo cáo), **gợi ý**.
- **6 điều kiện dừng:**
  - đạt: không còn lỗi và điểm ảnh ≥ 7, chấm so với ảnh mốc là căn mẫu chủ dự án đã duyệt (quyết định 24);
  - mô tả mâu thuẫn: dừng và **hỏi lại người dùng**, kèm các cách xử lý để chọn;
  - bế tắc: cùng một lỗi lặp lại 3 vòng;
  - hết ngân sách: tối đa 8 vòng, hoặc hết lượt gọi AI;
  - người dùng bấm dừng;
  - ảnh không lên điểm: chấm 3 lần liền không vượt mốc 0,3 điểm mà đã có bản đạt mọi luật; đưa ra bản đạt luật có điểm ảnh cao nhất (quyết định 25).
- Agent chỉ dừng lại hỏi khi các yêu cầu mâu thuẫn nhau hoặc làm theo sẽ không an toàn. Mô tả chỉ thiếu thông tin thì agent tự quyết và ghi vào danh sách giả định.
- **Người dùng tự chỉnh thông số thì agent tôn trọng.** Thay đổi vi phạm luật chỉ bị cảnh báo; agent không tự sửa ngược lại.

### 3.5 Đầu ra và cách chạy

- **Dựng hình:**
  - Blender + Bonsai chạy ngầm, dùng thư viện cấu kiện chi tiết (cửa vòm có khung và đố, cột tròn, lan can con tiện, mái có diềm…);
  - vật liệu PBR có vân, nguồn CC0.
- **Xem 3D:** xuất glTF, xem bằng Three.js bản mới, có ánh sáng môi trường, bóng mềm và nét viền cạnh.
- **Ảnh render** bằng Blender, 3 góc: phối cảnh 3/4, tầm mắt người, cắt ngang.
- **Bản vẽ:** sinh từ mô hình bằng lõi vẽ của Bonsai (`ifcopenshell.draw`, quyết định 19) rồi xuất PDF và DXF. Không sửa tay trên bản vẽ.
- **Khối lượng** đo từ IFC. **Chi phí** = khối lượng × bảng đơn giá; người dùng sửa được bảng đơn giá.
- **Câu ghi chú bắt buộc trên giao diện:**
  - "Cần kỹ sư có chứng chỉ kiểm tra";
  - "Ước tính, không thay dự toán".
- **Danh sách tiêu chí hình ảnh** rút ra từ 6 ảnh mẫu. Agent dùng nó để tự chấm, người dùng dùng nó để duyệt.
- **Ổn định và nhẹ máy:**
  - mỗi lúc chỉ chạy một việc nặng;
  - trong vòng lặp chỉ render bản xem trước nhẹ; render đẹp chỉ làm ở cuối hoặc khi người dùng bấm;
  - giới hạn số luồng CPU/GPU;
  - **lưu trạng thái sau mỗi bước** để chạy tiếp được nếu máy tắt đột ngột (máy từng tự khởi động lại, Kernel-Power 41).

### 3.6 Giao diện

Bản phác 6 màn ở đường link đầu tài liệu:
1. mô tả công trình;
2. agent đang thiết kế và tự sửa;
3. kết quả: 3D, ảnh render, báo cáo kiểm tra, sửa bằng lời;
4. bản vẽ 2D, khối lượng và chi phí;
5. chế độ chuyên sâu;
6. agent hỏi lại khi mô tả mâu thuẫn.

Bố cục **3 vùng**:
- trái: trò chuyện với agent;
- giữa: kết quả, chia thành các thẻ 3D / Ảnh / Bản vẽ / Khối lượng / Báo cáo;
- phải: thông tin, cảnh báo, giả định.

**Chế độ chuyên sâu** có:
- cây bản thiết kế;
- sửa thông số, có cảnh báo tức thì;
- xem bản thiết kế dạng mã;
- lịch sử phiên bản, so sánh, quay lại bản cũ;
- nhật ký công cụ agent đã gọi;
- cài đặt agent.

Việc nặng chạy nền. Giao diện tiếng Việt. Bản đầu không cần đăng nhập.

### 3.7 Kiểm thử

1. **Test cho code tất định:**
   - bản thiết kế → IFC luôn ra cùng một kết quả;
   - mỗi luật kiểm tra có ít nhất một ví dụ đạt và một ví dụ vi phạm;
   - khối lượng so với số đã tính tay trên một mô hình mẫu.
2. **Bộ chấm agent:** 12 ca trong [`eval/cases.toml`](../eval/cases.toml).
   - Mỗi ca chạy trọn vòng lặp **3 lần** (vì AI không cho cùng kết quả mỗi lần).
   - Máy chấm đọc IFC và so với `mong_doi`.
   - Bảng điểm gồm: tỉ lệ đạt, số vòng trung bình, số lượt gọi AI, thời gian.
   - Chạy bằng một lệnh; kết quả từng lần được lưu để so sánh khi đổi prompt hoặc model.
3. **Duyệt bằng mắt:** so ảnh render với 6 ảnh mẫu theo danh sách tiêu chí hình ảnh. Chủ dự án duyệt cuối mỗi đợt.

### 3.8 Xử lý lỗi

| Sự cố | Cách xử lý |
|---|---|
| Gemini lỗi tạm thời | Thử lại, khoảng chờ tăng dần |
| Hết lượt gọi Gemini | Dừng, lưu trạng thái, báo "chạy tiếp được khi có lượt" |
| AI trả bản thiết kế sai khuôn mẫu | Code từ chối và yêu cầu AI sửa; lần đó tính vào số vòng |
| Blender treo hoặc chết | Tiến trình riêng có giới hạn thời gian; khởi động lại và chạy lại đúng bước đó |
| Máy tắt đột ngột | Mở lại thì chạy tiếp từ bước cuối đã lưu |
| Mọi lỗi | Không ghi đè phiên bản cũ. Báo bằng lời thường kèm việc nên làm tiếp; chi tiết kỹ thuật để trong nhật ký |

### 3.9 Chia đợt

Đợt sau chỉ bắt đầu khi đợt trước đã được duyệt bằng mắt.

| Đợt | Nội dung | Bản chạy thử |
|---|---|---|
| 1. Dựng cho đẹp (chưa dùng AI) | Bản thiết kế viết tay của một căn biệt thự mẫu; thư viện cấu kiện; vật liệu; render | Ảnh render đặt cạnh ảnh mẫu; IFC mở được trong phần mềm khác |
| 2. Kiểm tra và đầu ra | Luật công năng, QCVN/TCVN, kết cấu sơ bộ; bản vẽ PDF/DXF; khối lượng và chi phí | Bộ bản vẽ và bảng chi phí của căn mẫu; cố tình làm sai một chỗ để thấy luật bắt được |
| 3. Agent | Gemini và bộ công cụ; vòng lặp tự sửa; tự chấm ảnh; bộ chấm 12 ca | Gõ mô tả là ra mô hình; bảng điểm 12 ca |
| 4. Giao diện web | 6 màn như bản phác, nối vào agent; chạy nền, lưu trạng thái | Dùng trọn luồng trên trình duyệt |
| 5. Công trình dạng nhà ngoài nhà ở | Trường học, chung cư, văn phòng, chùa, nhà xưởng dựng trông đúng loại, kèm nhãn "chưa kiểm"; mỗi loại một căn mẫu và ảnh mốc | Ảnh mỗi loại đặt cạnh ảnh mẫu ★; bảng điểm 12 ca |
| 6. Nhà ở đủ 4 mức và portfolio | Nhà phố, nhà cấp 4, villa đạt đủ 4 mức; README, video demo, bảng điểm | Sản phẩm để giới thiệu |

Đợt 1 đi trước vì nguyên nhân thất bại lớn nhất là **trông kém**. Lõi dựng hình chưa đẹp thì agent hay giao diện tốt đến đâu cũng vô ích.

Cách làm mỗi đợt: Claude viết đặc tả và test nghiệm thu, khoá test lại trước. Phần viết code giao cho Antigravity (agy) chạy trong vòng tự kiểm tra `agy_loop`; khi agy hết lượt dùng (từ 2026-12-04) thì Claude tự viết, vẫn theo test đã khoá. Claude nghiệm thu cuối.

## 4. Rủi ro đã biết

| Rủi ro | Cách giảm |
|---|---|
| Lan can của Bonsai từng lỗi ở bản cũ (ifcopenshell 0.8.1) | Thử sớm trong đợt 1; nếu cần thì tự dựng lan can từ thư viện cấu kiện |
| Bản vẽ của Bonsai khi chạy ngầm chưa được thử | Thử ngay đầu đợt 2; phương án dự phòng là tự cắt mặt bằng từ IFC rồi vẽ bằng ezdxf |
| Render làm nặng máy, máy từng tự khởi động lại | Render nhẹ trong vòng lặp, giới hạn luồng, lưu trạng thái sau mỗi bước |
| Agent tự chấm ảnh không đáng tin | Code quyết định đạt dựa trên kiểm tra đo được; điểm ảnh chỉ là một tiêu chí, có ngưỡng; người duyệt bằng mắt ở cuối đợt |
| Gói miễn phí Gemini hết lượt hoặc đổi điều khoản | Đếm lượt gọi; lưu trạng thái khi hết lượt; AI nằm sau lớp giao tiếp để đổi được |
| Phạm vi rất lớn (4 đầu ra × 4 mức đúng) | Chỉ cam kết nhà ở thấp tầng; chia 5 đợt, mỗi đợt có bản chạy thử |

## 5. Nhật ký quyết định

| # | Quyết định | Các phương án đã cân nhắc | Lý do chọn |
|---|---|---|---|
| 1 | Xây lại từ đầu trong một repo (`bim-agent`, nhánh `rebuild`); bỏ cả bản cũ lẫn BIM-Assistant | Sửa tiếp bản cũ; giữ hai repo | Kết quả cũ trông kém từ gốc (hộp chữ nhật, không có vòng lặp); chủ dự án muốn tập trung vào một repo |
| 2 | Người dùng mô tả bất kỳ công trình nào bằng lời; không có danh sách kiểu nhà cố định | Cho người dùng chọn kiểu nhà trước | Chủ dự án nói rõ đây là mục tiêu; bắt chọn kiểu nhà làm họ bối rối |
| 3 | Mức "đạt" về hình ảnh là 6 ảnh mẫu (tô bóng có vật liệu, mức chi tiết LOD 300) | Chỉ tô bóng kiểu Revit; render kiểu Lumion | Chủ dự án cung cấp ảnh mẫu |
| 4 | Dựng hình bằng Blender 5.2.5 + Bonsai 0.9.0 chạy ngầm | Tự dựng hình bằng code, PBR, glTF | Có sẵn cấu kiện IFC thật, render đẹp, sinh được bản vẽ; đã thử chạy ngầm thành công |
| 5 | Cả 4 đầu ra: 3D và ảnh, IFC, bản vẽ, khối lượng và chi phí | Ít đầu ra hơn | Chủ dự án chọn cả 4 |
| 6 | Sửa thiết kế bằng cả lời nói lẫn chỉnh thông số trực tiếp | Chỉ một cách | Phục vụ cả người mới lẫn người dùng sâu |
| 7 | Bản đầu đạt cả 4 mức đúng, nhưng chỉ cho nhà ở thấp tầng | Mọi loại công trình đạt đủ ngay; chỉ cần đẹp | Chủ dự án muốn đủ 4 mức; thu hẹp loại công trình để làm được |
| 8 | Phương án A: ứng dụng web trên máy + Blender chạy ngầm | B: chạy bên trong Blender; C: add-in cho Revit/ArchiCAD | B khó cho người mới và vướng giấy phép GPL khi phát hành; C cần bản quyền Revit và đối tượng hẹp |
| 9 | AI lúc chạy là Gemini qua key Google AI Studio | Dùng thuê bao Claude để chạy sản phẩm; API trả phí khác | Thuê bao chỉ dùng cho cá nhân; chủ dự án đã có key AI Studio; gói Claude và gói Antigravity dành cho việc phát triển |
| 10 | Một agent có công cụ và vòng lặp tự hoàn thiện; 12 ca làm bộ chấm | Chuỗi bước cố định không lặp; nhiều agent | Thiếu vòng lặp là nguyên nhân chính khiến bản cũ kém (chủ dự án đồng ý); một agent đơn giản hơn và đủ để gọi là agent trong portfolio |
| 11 | Bản thiết kế ghi ý đồ, có khuôn mẫu, lưu theo phiên bản, dựng tất định | AI sinh thẳng hình học hoặc IFC | Kiểm tra được trước khi dựng; sửa từng phần; dựng lại ra đúng kết quả cũ |
| 12 | Code quyết định đạt; 5 điều kiện dừng; tôn trọng chỉnh sửa của người dùng | Để AI tự quyết khi nào xong | Tránh AI tự cho là đạt; tránh vòng lặp vô tận; người dùng có quyền cuối |
| 13 | Ổn định và nhẹ máy hơn tốc độ | Mục tiêu dưới 2 phút cho mỗi mô tả | Chủ dự án đổi yêu cầu; máy từng tự khởi động lại |
| 14 | Giao diện 3 vùng, có chế độ cơ bản và chuyên sâu | Chỉ có ô trò chuyện; giao diện kiểu phần mềm CAD | Chủ dự án duyệt qua bản phác 6 màn |
| 15 | Kiểm thử 3 lớp; xử lý lỗi bằng lưu trạng thái và tiến trình riêng | — | Chủ dự án duyệt phần 6 |
| 16 | 5 đợt, đợt 1 là dựng cho đẹp và chưa dùng AI | Làm agent hoặc giao diện trước | Rủi ro lớn nhất là kết quả trông kém, nên xử lý trước |
| 17 | Kết cấu sơ bộ: máy tự sinh khung BTCT (cột, dầm, móng đơn, giằng móng) theo khối nhà, ghi vào IFC, nằm khuất trong tường | Chỉ kiểm nhịp trên bản thiết kế, bê tông và thép ước theo m² sàn | Kiểm được nhịp dầm, ô sàn, cột liên tục; khối lượng sát thực tế; IFC đủ phần kết cấu (chủ dự án chọn, 2026-12-04) |
| 18 | Đơn giá tham khảo theo TP. Hồ Chí Minh, năm 2026; người dùng sửa được từng dòng | Hà Nội; một bảng chung cả nước | Chủ dự án chọn (2026-12-04) |
| 19 | Bản vẽ dùng thẳng lõi vẽ `ifcopenshell.draw` (lõi mà Bonsai dùng) trong Python của dự án, rồi tự thêm chú thích và xuất DXF (ezdxf), PDF (matplotlib) | Điều khiển Bonsai trong Blender | Đã thử chạy ngầm được (3 mặt bằng, 4 mặt đứng, 2 mặt cắt, 70 s); ít khâu hơn; không cần Inkscape (chủ dự án chọn, 2026-12-04) |
| 20 | Agent dùng model `gemini-3.8-flash` (đặt được trong cấu hình) | gemini-4-hydrogen; gemini-3.5-flash-lite; gemini-4-carbon | Chủ dự án chọn (2026-12-05) |
| 21 | Chỉ dùng gói Gemini miễn phí: tự giãn nhịp gọi, đếm lượt, hết lượt thì lưu trạng thái; bộ chấm chạy tiếp được qua nhiều ngày | Trả phí khi chạy bộ chấm; trả phí từ đầu | Chủ dự án chọn (2026-12-05). Hệ quả: Google được dùng lời mô tả và ảnh xem trước gửi lên; bộ chấm 12 ca × 3 lần có thể mất nhiều ngày |
| 22 | Đợt 3 làm agent và bộ chấm trên những gì đang dựng được; mô tả đòi thứ chưa có thì agent ghi rõ "chưa dựng được"; mở rộng từ vựng ở đợt 5 theo bảng điểm | Thêm từ vựng nhà hiện đại trước khi làm agent | Chủ dự án chọn (2026-12-05), giữ thứ tự roadmap |
| 23 | Gọi Gemini bằng google-genai 3.7.0 (ghim); key trong `.env` đã gitignore, không in ra log | Key trong biến môi trường Windows | Chủ dự án chọn (2026-12-05) |
| 24 | Tự chấm ảnh so với **ảnh mốc**: mỗi lần chấm gửi kèm ảnh xem trước của căn biệt thự mẫu đã duyệt, quy ước là 7/10; ngưỡng đạt giữ 7 | Hạ ngưỡng xuống 5; giữ cách chấm cũ | Chấm tuyệt đối thì chính căn mẫu đã duyệt chỉ được 5,2/10, agent không bao giờ đạt và tiêu hết 8 vòng. Chủ dự án chọn (2026-12-05) |
| 25 | Thêm điều kiện dừng "ảnh không lên điểm": 3 lần chấm liền không vượt mốc 0,3 điểm, đã có bản đạt luật → dừng, đưa bản tốt nhất | Để agent dùng hết số vòng | Lần chạy thật đầu: điểm đứng yên 5,0–5,6 qua 5 lần render, tốn ~35–40 lượt gọi mỗi ca. Chủ dự án chọn (2026-12-05) |
| 26 | Giao diện: FastAPI + uvicorn phía sau; React + TypeScript + Vite + three.js phía trước; Node chỉ dùng để build | Mẫu HTML do máy chủ sinh, không cần build | Màn chuyên sâu nhiều tương tác (cây thiết kế, sửa thông số, so sánh phiên bản). Chủ dự án chọn (2026-12-10) |
| 27 | Màn 1 ẩn ô Tỉnh/thành và Phong cách tới khi có thật (đợt 5) | Hiện nhưng làm mờ "sắp có" | Không hứa thứ chưa làm được. Chủ dự án chọn (2026-12-10) |
| 28 | Ảnh cắt bổ thấy nội thất để đợt 5 | Làm trong đợt 4 | Đợt 4 chỉ nối giao diện vào những gì lõi đã có. Chủ dự án chọn (2026-12-10) |
| 29 | Đợt 5 làm **công trình dạng nhà ngoài nhà ở** (trường học → chung cư → văn phòng → chùa → nhà xưởng, gần đạt trước, khó sau), kể cả mái chùa cong; nhà ở đủ 4 mức và portfolio sang đợt 6; cầu, đường để sau | Nhà ở trước như thứ tự chốt 2026-12-04 | Chủ dự án chọn (2026-12-11) |
| 30 | Bản thiết kế thêm trường `loai_cong_trinh` (mặc định `nha_o`); khuôn vẫn là `ban-thiet-ke/1` | Khuôn riêng cho từng loại | Mọi bản cũ vẫn đọc được; một cách làm cho mọi loại. Duyệt cùng kế hoạch đợt 5 (2026-12-11) |
| 31 | **Tầng điển hình** `giong_tang`: bản lưu gọn, mọi bước dựng, kiểm, vẽ chạy trên bản đã nở; phát hiện lặp ở các tầng giống nhau gộp về mục gốc | Agent viết đủ mọi tầng; nhân tầng ngầm lúc dựng | Trường 15 phòng đã làm Gemini quá giờ 5 lần (đợt 3); bản ngắn tốn ít token; sửa tầng mẫu là sửa mọi tầng. Duyệt cùng kế hoạch đợt 5 |
| 32 | **Luật theo loại:** luật viết cho nhà ở riêng lẻ (TCVN 13967, mật độ xây dựng, kết cấu sơ bộ BTCT) chỉ chạy với nhà ở. Loại khác chạy luật nguyên tắc (lối đi, ranh đất), luật mô hình 3D và diện tích người dùng nêu; kết quả mang nhãn "Chưa kiểm quy chuẩn và kết cấu" ở màn kết quả, báo cáo và khung tên bản vẽ, kèm danh sách luật không áp dụng | Chạy luật nhà ở cho mọi loại; tự đặt số cho loại chưa có nguồn | Luật nhà ở áp vào trường học cho kết quả sai; không có nguồn thì không kiểm và nói rõ là chưa kiểm. Duyệt cùng kế hoạch đợt 5 |
| 33 | **Ảnh mốc theo loại:** mỗi loại một căn mẫu viết tay (khác công trình trong ca chấm) dựa vào ảnh ★; chủ dự án duyệt render của nó, ảnh đó thành ảnh mốc 7/10 của loại (`agent/anh_moc/<loai>.jpg`). Loại chưa có ảnh mốc thì chấm theo ảnh mốc biệt thự và ghi chú lại | Một ảnh mốc biệt thự cho mọi loại | So trường học với biệt thự thì điểm không nói lên gì; căn mẫu khác ca chấm để ảnh mốc không khớp sẵn đáp án. Duyệt cùng kế hoạch đợt 5 |
| 34 | **Phòng hở** `phong.ho`: hành lang hở, hiên là một phòng trong khối nhà; cạnh giáp ngoài trời không xây tường, giá trị là kiểu lan can ở các cạnh đó từ tầng 2. Cột, dầm khung ở mép hở sơn như cột (vật liệu IFC vẫn là bê tông); cạnh ngắn của khối có phòng hở dài hơn 4,5 m được chia thêm cột; tường ngăn giáp phòng hở sơn màu tường ngoài; tầng 1 phòng hở tính là lối vào | Mục `hanh_lang_ho` riêng ngoài khối, có cột và mái riêng; hiên dựng như ban công | Dùng lại khung tự sinh (cột ≤ 4,5 m đã nằm dọc mép khối) nên hàng cột đều sẵn; mái khối che luôn hành lang; agent chỉ thêm một trường. Claude chốt khi làm bước 1 (2026-12-11) |
| 35 | **Kiểu lan can** chung cho ban công và phòng hở: `con_tien`, `song_thep` (song đứng khe ≤ 10 cm, trụ ≤ 2 m), `tuong_lung` (tường 11 cm có gờ đỉnh, màu tường ngoài), `khong`. Công trình không phải nhà ở: lan can cao ít nhất 1,1 m | Một kiểu lan can cho mỗi gói phong cách | Trường học, chung cư dùng song thép hoặc tường lửng; chọn theo từng chỗ. Claude chốt khi làm bước 1 (2026-12-11) |
| 36 | Từ vựng thêm cho trường học: phòng `hoc`, cột vuông (`cot.mau = vuong`), sơn vàng nhạt, xám, xanh nhạt, tôn giả ngói đỏ, thép sơn xám (vai trò `lan_can_thep`). Bảng khối lượng tách lợp tôn với lợp ngói, tách lan can theo kiểu, đếm cột vuông riêng | Thêm gói phong cách riêng cho trường học | Đổi màu và vật liệu đã đủ cho ảnh mẫu trường học; gói phong cách hiện đại để bước 2. Claude chốt khi làm bước 1 (2026-12-11) |

## 6. Câu hỏi còn mở

- Sản phẩm có thương mại hoá không: **chưa quyết**. Thiết kế vẫn để ngỏ, ví dụ AI nằm sau một lớp giao tiếp. Nếu phát hành thì phải xem lại giấy phép GPL của Blender và Bonsai.
- Hạn mức chi phí AI hằng tháng: chưa có con số.
- Danh sách điều khoản QCVN/TCVN dùng cho luật kiểm tra: cần thu thập và xác nhận ở đợt 2. Có thể bắt đầu từ dữ liệu đã thu thập ở bản cũ.
- Bảng đơn giá mẫu: đã chọn TP. Hồ Chí Minh, năm 2026 (quyết định 18); nguồn cụ thể ghi theo từng dòng của bảng.
