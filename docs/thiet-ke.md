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

  Bản đầu chỉ cam kết đủ 4 mức cho **nhà ở thấp tầng** (nhà phố, nhà cấp 4, biệt thự, villa; tối đa 5 tầng, bê tông cốt thép). Loại công trình khác (chung cư, trường học, văn phòng, nhà xưởng, chùa) được dựng hình, kiểm thoát nạn theo QCVN 06, quy chuẩn riêng của từng loại và kết cấu sơ bộ, và gắn nhãn "Chưa kiểm đủ quy chuẩn" kèm danh sách phần đã kiểm, phần chưa kiểm (quyết định 70, 73).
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
- **Tầng hầm, dốc xe** (quyết định 37, 38): tầng ghi `ham` đứng đầu danh sách tầng, cao độ âm; ±0.00 luôn là sàn tầng
  đầu tiên trên mặt đất. Dốc xe (`doc_xe`) nằm ngoài nhà, đầu thấp chạm tường hầm và khoét cửa xe ở đó.
- **Mái bằng, tum thang, thang máy** (quyết định 39, 40): mái `kieu = "bang"` có tường chắn mái chạy theo mép ngoài. Tum
  thang là một khối nhỏ trên mái, có mái bằng riêng. Phòng `thang_may` xếp chồng qua các tầng thành giếng thang và một
  cabin.
- **Từ vựng chung cư** (quyết định 41, 42): thêm phòng căn hộ, thương mại, thang máy, để xe; vách kính cửa hàng; lan can
  kính; gói phong cách hiện đại; vật liệu tường ngoài riêng cho từng tầng (ví dụ tầng 1 ốp đá).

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
  - mỗi lúc chỉ chạy một việc nặng; việc nhẹ không gọi AI (mở bản có sẵn, dựng bản sửa tay, hoàn tác) được chạy cạnh việc nặng của dự án khác;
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
   - mỗi loại công trình có một căn mẫu cố tình sai (`designs/<loai>-mau-loi.json`); test khóa đúng các phát hiện của từng căn;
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
| 32 | **Luật theo loại:** luật viết cho nhà ở riêng lẻ (TCVN 13967, mật độ xây dựng, kết cấu sơ bộ BTCT) chỉ chạy với nhà ở. Loại khác chạy luật nguyên tắc (lối đi, ranh đất), luật mô hình 3D và diện tích người dùng nêu; kết quả mang nhãn "Chưa kiểm quy chuẩn và kết cấu" ở màn kết quả, báo cáo và khung tên bản vẽ, kèm danh sách luật không áp dụng. *Phần nhãn thay bằng quyết định 73; loại khác nay có luật riêng (quyết định 70)* | Chạy luật nhà ở cho mọi loại; tự đặt số cho loại chưa có nguồn | Luật nhà ở áp vào trường học cho kết quả sai; không có nguồn thì không kiểm và nói rõ là chưa kiểm. Duyệt cùng kế hoạch đợt 5 |
| 33 | **Ảnh mốc theo loại:** mỗi loại một căn mẫu viết tay (khác công trình trong ca chấm) dựa vào ảnh ★; chủ dự án duyệt render của nó, ảnh đó thành ảnh mốc 7/10 của loại (`agent/anh_moc/<loai>.jpg`). Loại chưa có ảnh mốc thì chấm theo ảnh mốc biệt thự và ghi chú lại | Một ảnh mốc biệt thự cho mọi loại | So trường học với biệt thự thì điểm không nói lên gì; căn mẫu khác ca chấm để ảnh mốc không khớp sẵn đáp án. Duyệt cùng kế hoạch đợt 5 |
| 34 | **Phòng hở** `phong.ho`: hành lang hở, hiên là một phòng trong khối nhà; cạnh giáp ngoài trời không xây tường, giá trị là kiểu lan can ở các cạnh đó từ tầng 2. Cột, dầm khung ở mép hở sơn như cột (vật liệu IFC vẫn là bê tông); cạnh ngắn của khối có phòng hở dài hơn 4,5 m được chia thêm cột; tường ngăn giáp phòng hở sơn màu tường ngoài; tầng 1 phòng hở tính là lối vào | Mục `hanh_lang_ho` riêng ngoài khối, có cột và mái riêng; hiên dựng như ban công | Dùng lại khung tự sinh (cột ≤ 4,5 m đã nằm dọc mép khối) nên hàng cột đều sẵn; mái khối che luôn hành lang; agent chỉ thêm một trường. Claude chốt khi làm bước 1 (2026-12-11) |
| 35 | **Kiểu lan can** chung cho ban công và phòng hở: `con_tien`, `song_thep` (song đứng khe ≤ 10 cm, trụ ≤ 2 m), `tuong_lung` (tường 11 cm có gờ đỉnh, màu tường ngoài), `khong`. Công trình không phải nhà ở: lan can cao ít nhất 1,1 m | Một kiểu lan can cho mỗi gói phong cách | Trường học, chung cư dùng song thép hoặc tường lửng; chọn theo từng chỗ. Claude chốt khi làm bước 1 (2026-12-11) |
| 36 | Từ vựng thêm cho trường học: phòng `hoc`, cột vuông (`cot.mau = vuong`), sơn vàng nhạt, xám, xanh nhạt, tôn giả ngói đỏ, thép sơn xám (vai trò `lan_can_thep`). Bảng khối lượng tách lợp tôn với lợp ngói, tách lan can theo kiểu, đếm cột vuông riêng | Thêm gói phong cách riêng cho trường học | Đổi màu và vật liệu đã đủ cho ảnh mẫu trường học; gói phong cách hiện đại để bước 2. Claude chốt khi làm bước 1 (2026-12-11) |
| 37 | **Tầng hầm** `tang.ham`: tầng hầm đứng đầu danh sách, ±0.00 là sàn tầng đầu tiên trên mặt đất. Tường bao hầm BTCT; nền hầm là bản BTCT 0,3 m ở đáy hầm; phần tầng 1 ngoài hầm vẫn có nền từ cốt sân; móng dưới hầm nằm dưới đáy hầm | Hầm là mục riêng ngoài danh sách tầng; ±0.00 là tầng đầu danh sách | Mọi chỗ cũ coi `tang[0]` là tầng 1 chỉ cần đổi sang "tầng 1 thật"; bản không có hầm dựng ra IFC giống từng byte. Claude chốt khi làm bước 2 (2026-12-11) |
| 38 | **Dốc xe** `doc_xe`: dốc thẳng ngoài nhà, đầu cao ở cốt sân, đầu thấp nằm trên cạnh hầm; IfcRamp gồm bản dốc và hai tường chắn cao hơn sân 0,9 m; khoét cửa xe 2,4 m ở tường hầm; dốc quá 15 % thì cảnh báo; ảnh render khoét mặt cỏ chỗ dốc | Dốc trong nhà; dốc cong | Dốc thẳng ngoài nhà đủ cho chung cư và văn phòng; kiểm được bằng hình chữ nhật. Claude chốt khi làm bước 2 |
| 39 | **Mái bằng** `mai.kieu = "bang"`: lớp chống thấm IfcRoof FLAT_ROOF trên vùng mái (trừ chỗ có khối cao hơn); tường chắn mái IfcWall PARAPET cao `tuong_chan_m` (mặc định 1,1 m, 0 = không có), mặt ngoài thẳng mặt tường dưới, có gờ đỉnh, không chạy dọc khối cao hơn hay giữa hai mái bằng liền nhau. Tum thang là khối nhỏ trên mái, không cần code riêng | Tường chắn mái là phần của tường tầng trên cùng | Tách tường chắn mái ra đo được khối lượng riêng và bật tắt theo từng vùng mái. Claude chốt khi làm bước 2 |
| 40 | **Thang máy**: phòng `thang_may` xếp chồng → lỗ sàn ở mọi tầng; mỗi chồng một IfcTransportElement ELEVATOR ở tầng thấp nhất; cửa mẫu `thang_may` (cửa lùa thép); luật lối đi nối các phòng thang máy chồng nhau như thang bộ | Mục thang máy riêng ngoài phòng | Dùng lại cách làm của thang bộ; agent chỉ cần xếp phòng. Claude chốt khi làm bước 2 |
| 41 | Từ vựng chung cư: phòng `can_ho` (một không gian), `thuong_mai`, `thang_may`, `de_xe`; cửa sổ `mat_kinh` (vách kính khung nhôm, ô đứng ≤ 1,5 m, đố ngang khi cao trên 3 m, bệ 0); lan can `kinh` | Chia căn hộ thành từng phòng | Ảnh mẫu và ca chấm chỉ cần nhìn và đếm căn hộ; chia phòng trong căn để sau. Claude chốt khi làm bước 2 |
| 42 | Gói phong cách `hien_dai` (tường trắng, gờ xám, khung nhôm xám, không chỉ cửa, lan can 1,1 m) và `tang.vat_lieu_tuong` để đổi vật liệu tường ngoài theo tầng | Gói phong cách riêng cho từng tầng | Một trường cho đủ trường hợp tầng 1 ốp đá, tầng trên sơn. Claude chốt khi làm bước 2 |
| 43 | **Khung nhà cao tầng**: từ 6 tầng, cạnh dài cột tăng 0,05 m mỗi tầng (tối đa 0,8 m), móng tăng 0,2 m mỗi tầng (tối đa 3,2 m); từ 5 tầng trở xuống giữ số cũ. Khối sâu quá 9 m: lời dặn bảo agent chia thành các dải song song để khung có hàng cột giữa; không tự chèn cột giữa phòng. Bảng khối lượng thêm đào hầm, đáy hầm, tường hầm, dốc xe, mái bằng, tường chắn mái, lan can kính, thang máy (đơn giá ước tính) | Tự chèn cột giữa khối sâu | Cột tự chèn dễ rơi giữa phòng; chia dải giữ được luật "cột không đứng giữa phòng". Claude chốt khi làm bước 2 |
| 44 | **Máy chấm ảnh không đếm**: lời dặn máy chấm ảnh nói số tầng, căn, phòng đã được luật kiểm từ bản thiết kế, đừng đếm trong ảnh; lời dặn agent nói số lượng lấy theo mô tả, không theo lời chấm ảnh | Gửi số tầng thật cho máy chấm | Ca 05 (2026-12-11): Gemini nhìn ảnh nói "mới 8 tầng thay vì 9" trên bản đủ 9 tầng nổi, agent thêm tầng 10 nên trượt số tầng và chiều cao. Chấm ảnh chỉ để chấm vẻ ngoài. Claude chốt khi làm bước 2 |
| 45 | Máy chấm bộ ca: hình bao mặt bằng (cạnh ngắn, cạnh dài) không tính IfcRamp, như móng và cọc (PHIEN_BAN 3) | Nới khoảng rong_m của ca 05 | Dốc xe chạy ngoài sân không phải thân nhà: ca 05 đo cạnh ngắn 36 m khi thân nhà sâu 17–21 m. Người dùng duyệt 2026-12-11 |
| 46 | **Vách kính treo** (`vach_kinh`): phủ cả một mặt khối trong một dải tầng, thay tường bao mặt đó; mỗi mặt mỗi tầng một IfcCurtainWall không có hình riêng, đố (IfcMember) và tấm kính, băng kính mờ che đầu sàn (IfcPlate) gộp vào nó (IfcRelAggregates). Đoạn kính tính như đoạn hở: tường ngăn chạy tới mép, cột sau kính lộ ra, phào bỏ qua; cửa đi trên mặt đó lắp thẳng vào vách, cửa sổ là lỗi | Vách kính là một loại cửa sổ khổ lớn; vách kính theo phòng | Mặt văn phòng là cả mặt kính liền nhiều tầng, chia đố đều; theo mặt khối thì agent khai một dòng cho cả mặt. Claude chốt khi làm bước 3 |
| 47 | **Lưới cột khai báo** (`khoi.luoi_cot_m`): chia đều mỗi cạnh khối thành nhịp ≤ lưới, cột ở mọi giao điểm (kể cả giữa sàn, cột vuông), dầm theo đường lưới, ô sàn theo ô lưới. Luật mới cho mọi loại công trình: cột lưới đứng giữa thang bộ, giếng thang máy là lỗi `cot_trong_loi` | Giữ cách chia dải khối hẹp như chung cư | Sàn văn phòng cần không gian mở 8–9 m; chia dải làm vỡ sàn mở. Claude chốt khi làm bước 3 |
| 48 | **Lam che nắng** (`lam`): một IfcShadingDevice (USERDEFINED, ObjectType LOUVER vì IFC4 không có kiểu lam) mỗi lam, lam nhôm dọc cách đều chạy liền từ chân tầng đầu tới đỉnh tầng cuối, bỏ đoạn mặt bị khối khác che; mặt có vách kính thì lam đứng ngoài đố; lam che cửa đi là lỗi `lam_che_cua` | Lam ngang; lam theo từng tầng | Lam dọc liền là hình ảnh văn phòng phổ biến; một cấu kiện mỗi mặt dễ đếm, dễ tính khối lượng. Claude chốt khi làm bước 3 |
| 49 | **Vườn trên mái và lan can kính mép mái** (`mai.vuon`, `mai.lan_can = kinh`, chỉ mái bằng): thảm cỏ IfcCovering ROOFING lùi khỏi tường chắn và khối trên mái một lối đi 1,2 m, bồn cây bụi IfcGeographicElement xếp dọc mép thảm cỏ; mép mái là lan can kính thay tường chắn. Luật lối đi coi mái bằng của tầng dưới có lan can đủ cao là sân thượng đi ra được | Sân thượng là ban công | Tầng trên lùi vào để lại mái tầng dưới làm sân thượng; dùng lại mái bằng sẵn có. Claude chốt khi làm bước 3 |
| 50 | Mẫu văn phòng `designs/van-phong-mau.json` theo ảnh Quebec: mặt kính ở mặt trước và mặt phải, mặt trái tường xám có cửa sổ đứng và lam xám đậm (máy ảnh phối cảnh nhìn từ trước bên trái thấy một mặt kính, một mặt tường như ảnh mẫu); tầng 8 là khối riêng lùi 2,4 m có lưới cột riêng 12 m (ghi giả định cần dầm chuyển) | Tầng 8 cùng khối, sân thượng có mái che | Sân thượng ngoài trời đúng ảnh mẫu hơn; kết cấu chưa kiểm cho văn phòng nên ghi rõ giả định. Claude chốt khi làm bước 3 |
| 51 | Gemini trả về rỗng vì chạm giới hạn token ra (MAX_TOKENS) thì gọi lại đúng một lần; cắt lần hai mới dừng và lưu trạng thái. Hết tiền trả trước (402) báo bằng lời thường, không thử lại | Hạ giới hạn token ra để hỏng nhanh hơn; gọi lại nhiều lần | Model thỉnh thoảng nghĩ lặp tới ~65 nghìn token (2 lần trong đợt chấm bước 3, một lần ngay ở bản đầu của nhà cấp 4), gọi lại thì qua; hạ giới hạn có thể cắt cả bản thiết kế lớn thật. Claude chốt khi làm bước 3 |
| 52 | Máy chấm bộ ca: từ khoá phòng "hầm" tính cả mọi IfcSpace trên tầng có cao độ dưới ±0.00, mỗi phòng một lần (PHIEN_BAN 4) | Dặn agent đặt tên phòng dưới hầm bắt đầu bằng "Hầm" | Ca 07 hai lần đều có tầng hầm với 3–4 "Khu để xe…" mà vẫn trượt vì máy chấm chỉ đọc tên; dặn agent đặt tên cho vừa máy chấm là học tủ. Người dùng duyệt 2026-12-11 |
| 53 | **Mái cong** `mai.kieu = "cong"`: mặt lợp là trường độ cao z = z_mép + tanθ·chạy·(0,85s + 0,15s²) (võng nhẹ), mép giữa thẳng, chỉ đoạn ≤ 2,8 m gần góc vểnh lên (0,3 × bán kính) và vươn ra (0,13 × bán kính) theo bình phương khoảng cách tới góc; lưới chia theo từng mặt mái nên bờ dải, bờ nóc khớp đúng. Bờ nóc, bờ dải, đầu kìm, đầu đao là ống quét theo đường 3D (IfcRoof cùng các mặt lợp, vật liệu `bo_mai`). Góc nằm dưới mái dốc khác hoặc ở cạnh tựa khối cao hơn thì không vểnh | Mái chóp phẳng cộng đầu đao gắn rời; mái cong cả mép | Lần thử đầu võng cả mép, bán kính vểnh 4 m: trông như mái Trung Hoa. Mép thẳng, góc vút ngắn là dáng mái Bắc Bộ trong ảnh chùa Dâu, Bút Tháp. Claude chốt khi làm bước 4 (2026-12-11) |
| 54 | **Chồng diêm** `mai.chong_diem`, `lui_m`, `co_diem_m` (chỉ mái cong): tầng mái dưới là mái vành bao quanh hình chữ nhật lùi `lui_m` từ mép tường; cổ diêm gỗ (ván và cột trốn) đứng trên hình đó, lộ ra `co_diem_m` từ đỉnh mái dưới tới mép giữa tầng mái trên; tầng trên vươn min(vươn, 0,8 × lùi). Hình vuông thì tầng trên thành mái chóp nhọn | Hai mái riêng chồng nhau do agent tự xếp | Một trường cho cả gác chuông, tam quan, thượng điện; cao độ tầng trên tự tính nên không hở, không chồng. Lần đầu tính mép trên từ mặt cổ diêm nên cổ diêm bị che gần hết; đổi thành khoảng lộ ra. Claude chốt khi làm bước 4 |
| 55 | **Chia gian** `khoi.nhip_x_m`, `nhip_y_m`: bề rộng từng gian, khoảng từng hàng cột; cột ở mọi giao điểm. Tổng lệch kích thước khối quá 2 cm, hoặc khai cùng `luoi_cot_m`, là lỗi `nhip_khoi` | Lưới đều | Chùa, đình có gian giữa rộng nhất, hiên hẹp; lưới đều không tả được. Claude chốt khi làm bước 4 |
| 56 | **Khung gỗ theo gói phong cách** (`khung: go`, `cot_go_m` trong gói): cột tròn gỗ thon ngọn kê chân tảng đá trên mặt nền (móng, giằng dưới nền vẫn bê tông), xà gỗ rộng 0,22 m; cột ở mép hở `lo_ra` như cột bê tông. Bảng khối lượng tính gỗ cột (π/4·Ø²·cao), gỗ xà (đo IFC), chân tảng riêng, không tính bê tông, cốp pha, thép cho chúng. Cột trang trí `cot.mau = go` dùng cùng mẫu cột | Khung gỗ là loại kết cấu riêng trong bản thiết kế | Chọn gói truyền thống là ra khung gỗ, agent không phải khai thêm. Claude chốt khi làm bước 4 |
| 57 | Gói `truyen_thong_bac_bo`: tường vôi vàng, nền, bậc, phào đá xanh, gỗ lim, ngói mũi hài (vân ngói dẹt, ô 1,5 m, nhuộm đỏ cam), sân trước lát gạch bát (vai trò `san_truoc`, ghi vào thuộc tính khu đất để render lát sân). Cửa đi `buc_ban`: các cánh 0,8 m, song con tiện trên, pano dưới, tính như cửa gỗ | Dùng gói tân cổ điển đổi màu | Chùa cần vật liệu và màu riêng; sân gạch bát là một phần hình ảnh chùa Bắc Bộ. Claude chốt khi làm bước 4 |
| 58 | Trình xem 3D trên web hiện cả cột, dầm khung có `lo_ra = 1` (giống ảnh render); khung khuất trong tường vẫn bỏ. Bảng khối lượng thêm lợp ngói mũi hài, bờ nóc, bờ dải (m), đầu đao (cái), cổ diêm (m²) với đơn giá ước tính | Bỏ mọi khung tự sinh trên web | Trước đó hàng cột hiên trường học và cột gỗ chùa có trên ảnh render mà mất trên web. Claude chốt khi làm bước 4 |
| 59 | **Khối thông tầng** `khoi.thong_tang`: một không gian cao suốt các tầng của khối, không sàn, không dầm bên trong; tường bao dựng một lần từ chân tới mái; phòng lát ở `tu_tang` và cao tới mái. Tầng trên trong lòng chỉ được có phòng nằm trong một khối thường chồng lên (văn phòng, gác lửng), không thì lỗi `phong_tren_khoang_thong`; khoảng thông không tính diện tích sàn và không báo tầng trống | Một tầng cao 10 m duy nhất; khoảng thông tầng là mục riêng | Văn phòng 2 tầng trong góc xưởng cần tầng 2; khối thường chồng lên dùng lại khung, sàn, tường ngăn sẵn có. Claude chốt khi làm bước 5 (2026-12-11) |
| 60 | **Khung thép theo gói phong cách** (`khung: thep`, gói `cong_nghiep`): cột, kèo, dầm chữ I (IfcIShapeProfileDef) chọn tiết diện theo nhịp và chiều cao bằng công thức sơ bộ; cột mép lùi vào sau lớp tường, cột trong lòng xưởng một cây suốt chiều cao, cột giữa kéo tới đáy kèo; kèo ở các đường khung có cột cả hai cạnh dài; móng, giằng móng vẫn bê tông. Tầng cao quá 6 m (tới 12 m) chỉ cho nhà xưởng (`tang_cao`); nhịp quá 12 m (tới 36 m) chỉ khung thép (`nhip_lon`) | Tiết diện hộp; khung BTCT nhịp lớn | Ca 06 đòi "tiết diện chữ I thật, không phải hộp"; nhà xưởng tiền chế là khung thép. Claude chốt khi làm bước 5 |
| 61 | **Mái tôn** `mai.kieu = "ton"`: dốc 3–15°, nóc theo cạnh dài; tôn sóng (ảnh render tạo sóng bằng bump theo `song_m` của vật liệu), xà gồ chữ C (IfcCShapeProfileDef) từng nhịp cách ≤ `xa_go_m` trên kèo, máng xối, tôn ốp đầu hồi; `cua_troi`: cửa trời dọc nóc có lá chớp, cách đầu hồi min(8 m, dài/6), rộng ≤ 1/3 cạnh ngắn. Hai mái tôn kề nhau không vươn ở cạnh chung, có máng xối giữa; lời dặn agent: mỗi nhịp một mái để nhà không quá cao | Mái chóp đổi vật liệu tôn | Dốc thấp, xà gồ, cửa trời là đặc điểm ca 06; mái chóp lợp ngói dốc ≥ 15°. Hai nhịp 30 m chung một mái thì nóc cao hơn khoảng cao 11–14 m của ca 06. Claude chốt khi làm bước 5 |
| 62 | **Tường bao nhà xưởng** (`tuong_gach_m` trong gói): IfcWall gạch cao 1,5 m ở tầng đầu, trên là IfcCovering CLADDING tôn sóng tới mái, xà gồ tường C150 bên trong cách ≤ 1,8 m; cửa khoét qua mọi lớp nó cắt qua (`cut_wall_layers`) | Một IfcWall hai vật liệu | Đúng mô tả ca 06 "tường gạch 1,5 m, trên là tôn"; hai lớp đo khối lượng riêng. Claude chốt khi làm bước 5 |
| 63 | **Cầu trục** `cau_truc` (id, khối, nhịp, sức nâng, cao độ ray): dầm ray chữ I theo bước cột ở hai hàng cột của nhịp (tim ray cách mặt cột 0,35 m) đặt trên vai cột, cầu trục dầm đơn IfcTransportElement CRANEWAY có palăng. Lỗi khi nhịp không có, ray thấp hơn 3 m, hay cách đỉnh cột dưới 1,5 m | Cầu trục là thuộc tính của khối | Mục riêng thì đếm được IfcTransportElement, đơn giá theo tấn và sửa được ở chế độ chuyên sâu. Claude chốt khi làm bước 5 |
| 64 | Cửa cuốn `mau = cuon` tới 8 × 7 m (mẫu khác tới 6 × 5 m, lỗi `cua_qua_lon`): lá cuốn, thanh đáy, ray dẫn, hộp cuốn phía trong; không có chỉ cửa. Phòng `xuong`. Cửa trên tường của khối thông tầng được cao tới đỉnh tường | Cửa cuốn là cửa đi khổ lớn thường | Cửa cuốn 6 × 6 m là cấu kiện công nghiệp ca 06 kiểm. Claude chốt khi làm bước 5 |
| 65 | Khối lượng nhà xưởng: thép kết cấu (tấn = thể tích × 7,85, không gồm xà gồ), xà gồ (tấn), lợp tôn sóng (m² mặt mái), ốp tôn tường (m² trừ cửa), cửa trời (m), cửa cuốn (m²), cầu trục (tấn sức nâng), nền xưởng (m²), đơn giá ước tính. Thép không vào bê tông cột, dầm; trát trần chỉ tính phòng có trần | Tính thép theo kg/m² sàn | Đo từ IFC thật như các hạng mục khác; tiết diện đã có kg/m. Claude chốt khi làm bước 5 |
| 66 | Góc nhìn render `ben_trong` (không thuộc bộ mặc định): máy ảnh đứng ở một đầu không gian lớn nhất, nhìn dọc chiều dài, máy để thẳng và dịch ống kính lên để thấy khung mái; đèn vùng sát mái không đổ bóng | Đưa ảnh trong vào máy chấm ảnh | Tiêu chí ca 06 "nhìn từ trong xưởng thấy rõ khung kèo, xà gồ" cần ảnh để duyệt bằng mắt. Đèn lớn có đổ bóng làm loang mảng sáng trên cột thép. Claude chốt khi làm bước 5 |
| 67 | Mẫu nhà xưởng `designs/nha-xuong-mau.json` theo ảnh Tema: hai dãy xưởng chữ L (96 × 36 m có cửa trời và cầu trục 5 tấn, 48 × 36 m), mỗi dãy hai nhịp 18 m, bước cột 8 m, cao 9 m tới đỉnh cột, mỗi dãy một mái tôn, văn phòng 2 tầng 12 × 18 m ở góc, 9 cửa cuốn | Một khối chữ nhật | Ảnh mẫu là các dãy xưởng dài ghép nhau; chữ L thử được máng xối giữa hai mái và văn phòng chồng trong lòng xưởng. Claude chốt khi làm bước 5 |
| 68 | **Model chạy trên máy (thử nghiệm)**: nguồn AI thứ hai bên cạnh Gemini, qua llama-server (llama.cpp, API kiểu OpenAI) với Qwen3.5-9B Q4_K_M. Chọn bằng `BIM_MODEL`; chỉ dùng thư viện chuẩn; llama.cpp vào `.tools/`, model vào `models/`. Giữ Gemini làm mặc định tới khi bộ chấm cho thấy model local đạt tương đương | Thay hẳn Gemini; dùng Ollama | Gói miễn phí Gemini chỉ 20 lượt/ngày; model local không giới hạn và không gửi dữ liệu ra ngoài, nhưng model 9B trên card 8 GB chậm (đọc ~290 token/s, viết ~17 token/s ở ngữ cảnh 10 nghìn) và có thể kém hơn, nên phải đo bằng bộ chấm. Ollama chưa nạp được phần nhìn ảnh của bản GGUF này. Người dùng yêu cầu thử 2026-12-12; model để trong thư mục `models/` theo ý người dùng |
| 69 | **Thông số chạy model local**: lấy mẫu theo trang model (Qwen3.5 chế độ suy nghĩ: temperature 1.0, top_p 0.95, top_k 20, presence_penalty 1.5), suy nghĩ tối đa 4096 token, cả câu trả lời tối đa 12288 token, bộ nhớ đệm KV q8_0; khai theo từng model trong `tools.json`. Câu trả lời bị cắt thì bỏ và nhắc model nghĩ ngắn hơn, chia bản thiết kế lớn ra viết làm hai lượt | Giữ mặc định của llama-server; tắt hẳn phần suy nghĩ; giới hạn 8 nghìn token | Lần chạy đầu một câu trả lời lặp chữ suốt 30 phút (18.700 token). Bản thiết kế ca 03 dài 4.600 token nên 8 nghìn token trừ phần suy nghĩ là quá sát. Đo 2026-12-12: bộ nhớ đệm f16 ở ngữ cảnh 65k làm tràn card 8 GB (viết 2,7 token/giây); q8_0 viết 22 token/giây. Tắt suy nghĩ thì nhanh hơn nữa nhưng có thể thiết kế kém hơn: để thử sau nếu cần |
| 70 | **Bộ luật cho công trình không phải nhà ở** (luật bước 0–3): thoát nạn QCVN 06:2022 (10 luật) cho chung cư, trường học, văn phòng, nhà xưởng, chùa; QCVN 04:2021 cho chung cư (7 luật); TCVN 8793:2011 / 8794:2011 cho trường, TCVN 4604:2012 cho nhà xưởng. Quy chuẩn bắt buộc → lỗi, tiêu chuẩn tự nguyện → cảnh báo, điều kiện người dùng chưa nêu → gợi ý. Giả định: bậc chịu lửa I, cấp S0, nhà xưởng hạng C; chùa không có nhóm F nên chỉ áp các điều không phụ thuộc nhóm (bỏ khoảng cách thoát nạn và chiều cao PCCC), chính điện 1 m²/người. Mỗi khoản mục trích nguyên văn trong `rules/sources.json` | Giữ nhãn "chưa kiểm" (quyết định 32); dùng TCVN 4601 cho văn phòng | API Gemini hết tiền, người dùng chọn viết luật trong lúc chờ và duyệt kế hoạch (2026-12-17). TCVN 4601 chỉ áp cho trụ sở cơ quan nhà nước. Luật làm lộ lỗi thật của căn mẫu: văn phòng chỉ có một thang thoát nạn (QCVN 06 mục 3.2.6) nên đã thêm thang thứ hai |
| 71 | Ô **`cap_hoc`** (tiểu học, THCS, THPT) và **`so_cong_nhan`** trong bản thiết kế: cấp học chọn TCVN 8793 hay 8794, trống thì không kiểm phần riêng của trường; số công nhân không bắt buộc, trống thì luật nhà xưởng chỉ dùng điều kiện theo diện tích | Đoán cấp học từ lời mô tả; bắt buộc nhập số công nhân | Ngưỡng của hai tiêu chuẩn trường khác nhau; Bảng G.9 không có hệ số người cho xưởng. Người dùng duyệt cùng kế hoạch luật (2026-12-17) |
| 72 | **Kết cấu sơ bộ cho công trình** (luật bước 4): nhịp dầm theo loại khung (BTCT 9/12 m, thép đỡ sàn 12/18 m, gỗ 6/8 m: cảnh báo/lỗi), ô sàn cạnh ngắn 6/9 m, cột không có cột đỡ thành dầm chuyển (cảnh báo), đáy dầm trên đường thoát nạn từ 2 m (QCVN 06 mục 3.3.6); `cua_cat_dam` và `cua_trung_cot` (cửa không đè lên cột, thông báo gợi ý `cach_m` tránh được) cho mọi loại. Bộ dựng tự thêm dầm đỡ dưới mép khối tầng lùi; ô sàn 8,4 × 8,4 m của văn phòng giữ cảnh báo | Tự thêm dầm phụ chia ô; báo lỗi ở dầm chuyển | Người dùng chọn cả ba đề xuất (2026-12-17). Số nhịp là kinh nghiệm (`xac_nhan: false`), để nhắc kỹ sư, không thay tính toán. Luật cửa trùng cột bắt cả cột BTCT khuất trong tường mà ảnh phối cảnh không vẽ |
| 73 | **Nhãn phạm vi kiểm tra theo loại** (`rules/coverage.py`): công trình khác nhà ở mang nhãn "Chưa kiểm đủ quy chuẩn" kèm hai danh sách bằng lời thường, "Đã kiểm" và "Chưa kiểm", riêng cho từng loại và cấp học, ở màn kết quả, `bao-cao.md`, `kiem-tra.txt` và khung tên bản vẽ. Test đối chiếu hai chiều: luật nào đang chạy cũng thuộc một mục "đã kiểm", mục "đã kiểm" nào cũng có luật chạy thật. Bỏ danh sách mã luật nhà ở không áp dụng (`skipped_rules`, `Rule.thay`) | Giữ nhãn chung một câu; liệt kê mã luật bị bỏ | Từ luật bước 1, câu "bộ luật mới có điều khoản cho nhà ở riêng lẻ" đã sai; người đọc cần biết điều gì đã kiểm và chưa kiểm, không cần mã luật nhà ở. Test chéo giữ danh sách không lệch khi thêm luật. Claude chốt khi làm luật bước 5 |
| 74 | **Căn mẫu cố tình sai cho mỗi loại** (`designs/<loai>-mau-loi.json`): sinh bằng `scripts/make_faulty_designs.py` từ căn mẫu đã duyệt cộng một lô thao tác sửa cùng dạng agent dùng; mỗi lỗi một dòng trong `gia_dinh`. Test khóa đúng các phát hiện mới so với căn mẫu (không thừa, không thiếu) và file trên đĩa khớp script | Viết tay từng file như căn biệt thự sai | Sửa căn mẫu rồi chạy lại script là căn sai theo kịp; viết tay thì lệch dần. Căn biệt thự sai giữ bản viết tay từ trước. Claude chốt khi làm luật bước 5 |
| 75 | **Agent sửa được mọi mục của bản thiết kế** qua `sua_thiet_ke` (thêm `cap_hoc`, `so_cong_nhan`, `cau_truc`; trừ `khuon`), test khóa danh sách mục trùng khuôn mẫu. Lời dặn agent có mục "công trình khác nhà ở" nêu các ngưỡng bộ luật kiểm; số trong lời dặn đối chiếu với hằng số của luật (test khóa) | Chỉ ghi các mục này lúc viết bản đầu | Luật trường học, nhà xưởng nhắc ghi `cap_hoc`, `so_cong_nhan` nhưng agent không sửa được hai mục này; tìm thấy khi làm căn sai. Claude chốt khi làm luật bước 5 |
| 76 | **Kiểm nhanh luôn chạy cả bộ luật**, kể cả khi bản thiết kế còn lỗi dữ liệu: lỗi dữ liệu đứng đầu, kèm ghi chú; luật hay mô hình không chạy được thì báo cảnh báo `chua_kiem_luat` | Dừng ở lỗi dữ liệu và bỏ qua bộ luật trong im lặng (cách cũ) | Agent thấy "còn 1 lỗi", sửa xong hiện ra 15–37 lỗi rồi viết lại cả bản (ca 03, Qwen4). Thử trên 116 bản cũ còn lỗi dữ liệu: 101 bản chạy được bộ luật, mỗi bản dưới 0,5 giây |
| 77 | **Bậc tam cấp phải áp sát sàn** (luật `bac_len_san`, lỗi); lan can sảnh, hiên tầng 1 tự chừa lối ở chỗ có bậc | Bộ dựng tự thêm sảnh | Ảnh ca 03 có bậc đứng giữa bãi cỏ; khoảng 7/27 bản cuối của agent có lan can nằm phía bậc lên |
| 78 | **Ảnh render có phông nền ngoài ranh đất** (đường, vỉa hè, cây), không nằm trong IFC và glTF; nhà mặt tiền hẹp dưới 8 m và sâu hơn 2 lần thì máy ảnh xoay về mặt tiền, hạ thấp; bờ mái ngói gãy từ 20° để vân không xoè | Trồng cây trong lô đất; đổi góc máy cho mọi nhà | Trong lô đất chỉ vẽ những gì thuộc thiết kế. Góc của các căn mẫu đã duyệt giữ nguyên |
| 79 | **Dự án mở từ bản có sẵn, không gọi AI**: 6 căn mẫu đã duyệt hoặc file bản thiết kế `.json` (tải ở mục "Tải về"). File sai khuôn hay còn lỗi dữ liệu thì từ chối bằng lời thường. File chỉ mang bản thiết kế, không mang lịch sử phiên bản và đơn giá đã sửa | Đóng gói cả thư mục dự án | Khi chưa có model thay thế vẫn làm được việc từ đầu tới cuối; một file nhỏ chép sang máy khác được. Người dùng chọn 2026-12-31 |
| 80 | **Thêm, xoá, nhân bản ở chế độ chuyên sâu**: phòng lát kín tầng nên thêm phòng là chia đôi phòng, xoá phòng là gộp vào phòng bên (hoặc để trống); cửa vừa thêm đè lên cột thì tự dời tới chỗ luật gợi ý; xoá và gộp phải bấm hai lần. Test bấm mọi nút trên cả 6 căn mẫu | Vẽ phòng tự do | Thao tác nào cũng ra bản thiết kế dựng được. Kéo thả trên mặt bằng để sau |
| 81 | **Hàng đợi**: việc nhẹ không gọi AI (mở bản có sẵn, dựng bản sửa tay, hoàn tác) chạy cạnh việc nặng của dự án khác; dựng bản sửa thì ngừng xuất hồ sơ bản cũ của chính dự án đó, bản sửa hỏng hay bị huỷ thì xuất lại | Mọi việc xếp một hàng | Bản vẽ 2D mất hơn 2 phút; trước đó sửa một cái cửa phải đợi xuất xong hồ sơ sắp bị thay |
| 82 | Cột khai báo đứng ngay trên cột khai báo ở tầng dưới được coi là có đỡ, không có móng riêng | Báo lỗi cột không đỡ | Sửa lỗi sai của luật `cot_khong_do` khi nhân bản cột lên tầng trên |
| 83 | **Kéo thả trên mặt bằng** ở chế độ chuyên sâu (`lib/design/innerWalls.ts`, `doorDrag.ts`, `screens/editor/PlanEditor.tsx`): kéo tường ngăn thì các phòng hai bên co giãn theo, tầng vẫn kín; bước 5 cm, bắt dính hàng tường cùng tầng và tầng kề; dừng trước cửa của tường vuông góc và khi phòng còn 0,9 m. Kéo cửa thì trượt trên tường hoặc sang tường khác cùng loại (ngoài hoặc ngăn), đè lên cột khuất thì máy chủ tự né. Tường ngoài (nay kéo được, quyết định 94) và buồng thang khoá, có nói lý do. Có phím mũi tên | Kéo cả tường ngoài; vẽ tường tự do | Tường ngoài thuộc khối nhà, kéo theo mái và các tầng trên. Đã quét mọi tường, mọi cửa của 6 căn mẫu (hơn 1.000 lần kéo): không lần nào sinh lỗi dữ liệu |
| 84 | **Hoàn tác từng bước** cho mọi cách sửa bản nháp (nút và Ctrl+Z, tối đa 50 bước, mất khi tải lại trang hay dựng bản mới) | Chỉ có "Huỷ thay đổi" cả bản nháp | Kéo nhầm rất dễ, bỏ cả bản nháp thì mất việc |
| 85 | **Trục định vị suy từ lưới cột** (`drawings/axes.py`): số theo chiều ngang, chữ theo chiều sâu (bỏ I, O, F, J, W, Z); cột lệch nhau tới 0,35 m chung một trục, cột khai báo riêng (sảnh) không thành trục. Mặt bằng ghi khoảng cách trục và tổng phủ bì | Kích thước theo mép tường | Đúng cách đọc bản vẽ thi công; bản thiết kế không phải khai thêm gì |
| 86 | **Tên cửa D/S/VK và bảng thống kê** (`drawings/door_schedule.py`): cùng loại, mẫu, rộng, cao thì chung một tên; tờ cuối có hình từng loại, số bộ theo tầng, diện tích | Mỗi cửa một số riêng | Số bộ và diện tích khớp mô hình, có test trên cả 6 căn mẫu |
| 87 | **Mặt bằng mái** (`drawings/roof_view.py`): hướng nước chảy, độ dốc, độ vươn, đỉnh mái; khe giữa hai mái cắt nhau tự tính vì lõi vẽ không vẽ | Chỉ lấy nét của lõi vẽ | Lõi vẽ thiếu khe mái và để thừa bờ mái nằm trong mái khác |
| 88 | **Mỗi hình một tiến trình lõi vẽ**, tối đa 4 cùng lúc, ưu tiên thấp (`drawings/extract_pass.py`). Ngắt việc thì ngắt cả tiến trình con; khoá Blender do tiến trình đã chết để lại thì tự bỏ | Một lượt vẽ hết các hình | Biệt thự 143 → 61 giây dù thêm 3 tờ; hai dự án xuất cùng lúc vẫn nhanh hơn trước |
| 89 | **Sắp lại mã nguồn**: `backend/` (Python) và `frontend/` (giao diện) nằm cạnh nhau ở gốc, thay cho `bim_agent/` và `web/`; mỗi thư mục con một việc (`design`, `building`, `rules`, `outputs`, `ai`, `agent`, `benchmark`, `server`); file dài tách theo cấu kiện hoặc theo màn hình; `spike/` và code không ai gọi bị bỏ. Hành vi giữ nguyên | Giữ gói `bim_agent` và chỉ tách file; đưa vào `src/` | Người dùng hỏi "tại sao bim-agent nằm trong bim-agent" và muốn code gọn, dễ nhìn, dễ sửa (2026-12-31). Bản cũ và bản mới được so trên 12 file bản thiết kế và hơn 16 nghìn bản làm hỏng ngẫu nhiên; chỗ khác duy nhất: dầm thép dài 0 m trong bản thiết kế hỏng không còn làm văng lỗi |
| 90 | **Quy ước tên**: dữ liệu nghiệp vụ (trường của bản thiết kế, mã luật, mã trạng thái, đường dẫn API) giữ tiếng Việt không dấu vì đã nằm trong file người dùng và lời dặn AI; tên file, hàm, lớp, biến dùng tiếng Anh; lớp CSS tiếng Việt | Đổi hết sang một thứ tiếng | Trước đó cùng một thư mục có cả `truc.py` lẫn `roof_view.py`. Đổi tên dữ liệu thì phải chuyển đổi mọi dự án đã lưu và chấm lại lời dặn AI |
| 91 | **Hạng mục chi phí tự thêm** (cổng, tường rào, sân vườn…): người dùng nhập tên, số lượng, đơn vị, đơn giá ở cuối bảng; lưu cùng đơn giá đã sửa trong `don_gia.json` của dự án nên bản dựng sau vẫn còn; có trong Excel, CSV, báo cáo. Gợi ý điền sẵn số lượng tính từ khu đất (chu vi, phần đất trống), không điền giá. Tính vào tổng, **không** tính vào chi phí trên m² sàn và tỉ lệ so với suất vốn của Bộ Xây dựng | Gộp vào chi phí trên m²; gợi ý luôn đơn giá; đưa cổng, rào vào mô hình 3D | Suất vốn chỉ gồm phần nhà, gộp cổng và sân vào thì so sai. Giá các hạng mục này dao động lớn, chưa có nguồn tin cậy để làm mẫu. Người dùng chọn làm 2026-12-31 |
| 92 | **Tờ chi tiết thang** (`drawings/stair_*.py`): mỗi kiểu thang có mặt bằng từng kiểu tầng, mặt cắt dọc, chi tiết bậc và lan can; tầng giống nhau chung một hình, thang giống nhau chung một bộ. Mô hình dựng thêm cho khớp: lan can thang, chiếu tới ở chân thang (phần dài thừa của ô thang trước đây dồn vào chiếu nghỉ), lỗ sàn nhỏ lại, dầm chạy qua lòng ô thang dời ra mép ô | Vẽ lan can, chiếu tới chỉ trên bản vẽ; mỗi thang một bộ riêng; thu nhỏ cả nhà cao tầng cho vừa một tờ | Bản vẽ phải nói đúng mô hình: vẽ thử thì lộ ra bậc đầu sát cửa buồng thang, dầm ngang đầu người và thang không có lan can. Khối lượng và chi phí các căn mẫu đổi theo. Người dùng chọn làm 2026-12-31 |
| 93 | **Luật kiểm buồng thang** (`rules/stairwells.py`): chỗ đứng trước bậc đầu ≥ bề rộng vế; cửa không mở vào bậc thang, lỗ sàn, gầm thang; cánh cửa mở ra vẫn chừa đủ chiếu thang; lối đi trên thang cao từ 2 m và đủ rộng, tính cả dầm và cột nhô vào. Đo trên cầu thang và khối 3D đã dựng; lời báo kèm số cần sửa. Nhà ở theo TCVN 13967:2024 mục 5.11, loại khác theo QCVN 06 mục 3.4.3, 3.3.6. Bốn căn mẫu vi phạm được sửa mặt bằng: chung cư, trường học, nhà xưởng, biệt thự | Chỉ so kích thước phòng thang với một bảng số; để máy tự nới phòng thang | Tờ chi tiết thang (quyết định 92) làm lộ ra cửa quét lên bậc đầu, cửa phòng kỹ thuật mở vào giữa vế. Căn mẫu là chỗ người dùng bắt đầu và AI noi theo nên phải đúng trước. Tự nới phòng thang là đổi mặt bằng mà người dùng không biết. Người dùng chọn làm 2026-12-31 |
| 94 | **Kéo tường ngoài và cột** trên mặt bằng (`lib/design/outerWalls.ts`, `columns.ts`). Kéo tường ngoài là dời cả đường tường của mọi khối nối liền nhau, suốt các tầng: phòng hai bên co giãn, mái và sân thượng đổi cỡ, ban công, bậc, dốc xe, cột hiên dời theo; một lần thả là một bước lưu, một bước hoàn tác. Dừng trước ranh đất (tính cả độ vươn mái), cửa của tường vuông góc, khối khác, chỗ tầng trên sẽ hẫng. Khoá khi buồng thang bị lệch tầng. Lưới cột chia lại theo nhà mới thì máy chủ tự dời các cửa đè lên cột và nói rõ đã dời cửa nào. Cột chỉ kéo được cột khai riêng (cột hiên). Cột sát ranh đất có móng lệch tâm | Chỉ kéo tường của một tầng hay một khối; để người dùng tự dời từng cửa trúng cột; kéo từng cột khung | Kéo một tầng thì mái, tầng trên và cửa lệch hết. Đo trên 156 lần kéo ở 6 căn mẫu: máy tự dời cửa thì số bản không còn lỗi tăng từ 86 lên 110, phần còn lại là hệ quả thật của việc kéo (thang bị ép ngắn, phòng quá đông người). Cột khung do máy chia theo khối, muốn đổi thì sửa nhịp. Người dùng chọn làm 2027-01-01 |
| 95 | **Thêm, nhân bản khối nhà; thêm tầng hầm, dốc xe, cầu trục** bằng nút ở mục đang chọn (`lib/design/addBlock.ts`, `copyBlock.ts`, `basement.ts`, `cranes.ts`). Bấm một nút là có khối dùng được ngay: phòng ở mỗi tầng, cửa thông sang nhà, cửa sổ, mái; cửa sổ của nhà cũ bị che thì bỏ, trổ chỗ khác và nói rõ. Có nhiều cách đặt thì hỏi (phía nào, mấy tầng), không đủ chỗ thì nói thiếu bao nhiêu mét. Một lần bấm là một bước hoàn tác. Các nhà đứng riêng trên cùng khu đất được kiểm quy chuẩn từng nhà (`design/houses.py`), trừ luật của cả khu như mật độ xây dựng | Thêm khối trống để người dùng tự đặt phòng, cửa; kéo thả khối tự do trên mặt bằng; nhân bản đối xứng gương; gộp mọi nhà vào một lần kiểm như trước | Khối trống nghĩa là hơn chục việc tay và một loạt lỗi kiểm tra trước khi xem được. Gộp chung thì lối thoát của nhà này được tính cho nhà kia: căn chùa cố tình sai lộ thêm một lỗi thật khi tách ra. Bấm thử mọi nút trên 6 căn mẫu (cả khu đất nới rộng): chỉ còn lỗi hầm chung cư rộng hơn 300 m² thiếu lối thoát thứ hai, đúng quy chuẩn. Người dùng chọn làm 2027-01-01 |
| 96 | **Nhân bản đối xứng gương** (`lib/design/placement.ts`): khối áp vào khối khác thì hỏi bản sao "Đối xứng với khối gốc" hay "Giống hệt khối gốc"; nhà đứng riêng thì mỗi bên trái, phải có thêm lựa chọn đối xứng. Khối vốn đối xứng thì không hỏi. Kèm theo đó **cầu thang tự quay về phía có lối vào** (`building/assembly/stair_planning.py`): chân thang ở đầu được nhiều tầng vào nhất, hai vế đổi bên khi cách xếp thường vướng cửa nhiều hơn; cả chồng thang chung một kiểu | Luôn đặt bản sao đối xứng, không hỏi; thêm ô "chân thang ở cạnh nào", "vế lên ở bên nào" vào bản thiết kế; chỉ cho nhân bản đối xứng khối không có thang | Trường chữ U cần hai hành lang cùng nhìn vào sân, còn dãy phòng trọ, dãy xưởng thì thường muốn giống hệt. Thêm ô dữ liệu thì người dùng và AI phải tự lo cho khớp ở mọi tầng, trong khi máy suy ra được từ cửa và chỗ mở thông; cũng đỡ hẳn loại lỗi chân thang quay lưng vào lối đi ở bản do AI vẽ. Lật gương cả 6 căn mẫu thì danh sách kiểm tra giống hệt bản gốc; 6 căn mẫu không đổi chiều thang nào. Người dùng chọn làm 2027-01-01 |
| 97 | **Dời cả khối nhà; nhà phụ đứng rời** (`lib/design/moveBlock.ts`, `outbuildings.ts`). Dời khối là mang theo mọi thứ trong nó (phòng, cửa, mái, ban công, bậc, cột hiên, khối đứng trên nó): kéo trên hình khu đất, gõ số hay phím mũi tên đều như nhau. Khối xây liền khối khác thì hỏi "Chỉ khối này" (trượt dọc tường chung, giữ chỗ áp vào ít nhất 1,5 m, tự trổ lại cửa để phòng nào cũng vào được) hay "Cả nhà". Mục Khu đất có nút thêm nhà bảo vệ, nhà xe: máy tìm chỗ ở từng góc đất, không chắn lối ra, xe chạy được từ đường vào, rồi hỏi đặt góc nào. Nhà phụ là khối thường có thêm chiều cao và cốt nền riêng (`khoi.cao_m`, `khoi.nen_m`), chỉ cho khối một tầng đứng rời. Hàng cột chỉ mượn trong cùng một nhà, nên thêm nhà phụ không làm cột nhà chính đổi chỗ | Để ô vị trí chỉ dời vỏ khối như trước; khai nhà phụ thành một loại mục riêng với cách dựng riêng; cho nhà phụ cao bằng tầng 1 của nhà chính | Trước đó sửa vị trí khối thì phòng và cửa ở lại chỗ cũ. Nhà phụ dùng lại khối thì bản vẽ, khối lượng, chi phí, bộ luật, kéo thả có sẵn hết; nhưng nhà bảo vệ cao 5 m theo tầng 1 văn phòng, hay nhà xe nền cao hơn sân 45 cm thì không dùng được, nên cần hai con số riêng. Người dùng chọn làm 2027-01-01 |
| 98 | **Kiểm khoảng cách chống cháy lan giữa các nhà trên cùng khu đất** (`rules/house_spacing.py`, `rules/fire_facades.py`; QCVN 06:2022 mục 4.34, phụ lục E, theo văn bản hợp nhất 92/2026). Đạt khi có một trong ba điều: đủ 6 m (nhà ở, nhà công cộng), 10 m (tới nhà xe, kho, xưởng), 9 m (giữa các xưởng); cả cụm nhà nhỏ hơn một khoang cháy; hoặc hai mặt tường quay vào nhau đủ ít cửa. Lời báo nói hai nhà nào, đang cách bao nhiêu, cần bao nhiêu. Nút thêm nhà xe, nhà bảo vệ, thêm khối, nhân bản khối chỉ gợi ý chỗ chắc chắn đạt (`lib/design/fireSpacing.ts`): cách từ 6,1 m trở lên thì mặt tường hở hết vẫn đạt. Hết chỗ cho nhà xe thì nói vì sao và chỉ sang nút thêm tầng hầm | Chỉ so với con số trong Bảng E.1, E.2; giữ 10 m cho mọi nhà xe; tính tỷ lệ cửa cả trên giao diện | Chỉ so con số thì báo lỗi oan chung cư, trường học nhỏ vốn được miễn. Giữ 10 m thì sân các căn mẫu hết chỗ để xe dù quy chuẩn cho gần hơn. Tính tỷ lệ cửa ở hai nơi thì dễ lệch nhau; giao diện chỉ cần chắc chắn không gợi ý chỗ sai. Trước đó 5 trong 33 chỗ gợi ý nhà xe, nhà bảo vệ trên căn mẫu quá gần nhà chính. Người dùng chọn làm 2027-01-01 |
| 99 | **Ảnh cắt ngang từng tầng và render riêng từng góc** (`render/blender/cutaway.py`, `render/views.py`, `server/renders.py`). Khi xuất hồ sơ, mỗi tầng khác nhau có một ảnh: bỏ phần nhà cao hơn sàn 1,35 m, nhìn chúc xuống 58°, chỗ tường và cột bị cắt tô đậm, tên phòng ghi trên ảnh; các tầng giống hệt nhau chỉ chụp tầng dưới cùng. Xưởng, chùa có thêm ảnh trong lòng nhà. Phối cảnh và ảnh cắt nhìn được từ bốn phía: xuất chỉ chụp phía trước bên trái, ba phía còn lại chụp khi người dùng bấm (việc `render_goc`, chừng 20 giây), không khoá việc sửa thiết kế | Một ảnh cắt dọc cả nhà; tách các tầng nổi lên nhau; chụp sẵn cả bốn phía khi xuất; đặt tên phòng dưới sàn | Cắt dọc chỉ thấy vài phòng, tách tầng thì nhà cao tầng quá nhỏ trên ảnh. Chụp sẵn bốn phía thì chung cư, văn phòng lâu thêm hơn nửa phút mà phần lớn ảnh không ai xem. Chữ dưới sàn bị tường phía trước che. Thay quyết định 28. Người dùng chọn làm 2027-01-01 |

## 6. Câu hỏi còn mở

- Sản phẩm có thương mại hoá không: **chưa quyết**. Thiết kế vẫn để ngỏ, ví dụ AI nằm sau một lớp giao tiếp. Nếu phát hành thì phải xem lại giấy phép GPL của Blender và Bonsai.
- Hạn mức chi phí AI hằng tháng: chưa có con số.
- Danh sách điều khoản QCVN/TCVN dùng cho luật kiểm tra: cần thu thập và xác nhận ở đợt 2. Có thể bắt đầu từ dữ liệu đã thu thập ở bản cũ.
- Bảng đơn giá mẫu: đã chọn TP. Hồ Chí Minh, năm 2026 (quyết định 18); nguồn cụ thể ghi theo từng dòng của bảng.
