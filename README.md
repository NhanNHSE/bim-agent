# BIM Agent

**Mô tả công trình bằng lời → nhận mô hình BIM, ảnh phối cảnh, bản vẽ, khối lượng và chi phí.**

Bạn viết như đang nói chuyện với kiến trúc sư. Một agent AI đọc lời mô tả tiếng Việt, tự thiết kế phần bạn không nói,
tự kiểm tra công năng, quy chuẩn và kết cấu, tự sửa tới khi đạt, rồi dựng mô hình **IFC4** thật (mở được bằng Revit,
ArchiCAD). Mọi thứ chạy trên máy của bạn, qua một giao diện web.

*Describe a building in plain Vietnamese. An AI agent designs it, checks and fixes it, then delivers an IFC4 model,
renders, 2D drawings, quantities and a cost estimate. Runs locally with a web UI.*

![Biệt thự 2 tầng tân cổ điển do agent tự thiết kế từ lời mô tả](docs/anh/biet-thu-tu-mo-ta.jpg)

<sub>Biệt thự trên do agent tự thiết kế từ một đoạn mô tả, qua 7 vòng tự kiểm tra và sửa. Ảnh render bằng Blender từ
chính file IFC agent dựng ra.</sub>

<details>
<summary><b>Lời mô tả đã dùng</b> (bấm để xem)</summary>

> Biệt thự 2 tầng tân cổ điển cho gia đình 6 người (ông bà, vợ chồng, 2 con). Lô đất rộng 14 m giáp đường, sâu 22 m.
> Nhà lùi 5 m so với ranh trước, cách ranh trái 1,5 m, cách ranh sau 5 m. Không cần cổng, tường rào.
>
> Hình khối: khối chính 2 tầng rộng 8,5 m, sâu 12 m. Khối phụ 1 tầng sát bên phải, rộng 3,5 m, sâu 6 m, mặt trước
> thụt 1 m so với khối chính. Giữa mặt tiền có sảnh nhô ra 2,4 m, rộng 3,6 m, 2 cột tròn đường kính 0,3 m đỡ ban công
> tầng 2 phía trên. Nền cao hơn sân 0,45 m, 3 bậc tam cấp rộng bằng sảnh. Tầng 1 cao 3,6 m, tầng 2 cao 3,3 m.
>
> Tầng 1: phòng khách 22 m² ngay sau sảnh, cửa chính gỗ 2 cánh 1,6 × 2,6 m; phòng ăn 14 m² sau phòng khách, thông nhau
> không tường ngăn; bếp 12 m² góc sau bên trái, có cửa ra sân sau; phòng ngủ ông bà 15 m² phía trước bên phải, có WC
> riêng 4 m²; cầu thang chữ U giữa nhà sát tường phải, vế rộng 1 m; hành lang rộng 1,2 m nối các phòng và sang khối
> phụ; WC chung 3,5 m² phía sau. Khối phụ: phòng làm việc 13 m² phía trước, kho 6 m² phía sau.
>
> Tầng 2: phòng ngủ master 20 m² phía trước bên trái, WC riêng 5 m², cửa kính ra ban công trên sảnh; phòng thờ 8 m²
> phía trước bên phải; sinh hoạt chung 12 m² giữa nhà cạnh cầu thang; 2 phòng ngủ con 13 m² ở hai góc sau; WC chung
> 4 m² giữa hai phòng con; góc giặt 3 m². Ban công trên sảnh có lan can con tiện ba mặt. Phòng ngủ nào cũng có cửa sổ
> ra ngoài.
>
> Cửa sổ tầng 1 vòm bán nguyệt rộng 1,2 m, cao 2 m kể cả vòm. Cửa sổ tầng 2 chữ nhật 1,2 × 1,6 m; riêng phòng thờ cửa
> sổ vòm.
>
> Mái chóp lợp ngói đất nung nâu đỏ, dốc 30°, vươn 0,8 m; khối phụ có mái chóp riêng thấp hơn. Tường ngoài sơn kem,
> phào chỉ trắng quanh các tầng và cửa sổ, cột và lan can trắng, bậc và nền sảnh đá granite xám.

</details>

## Một lần thiết kế cho ra những gì

| Đầu ra | Nội dung |
|---|---|
| **Mô hình BIM** `model.ifc` | IFC4 đầy đủ: tường, sàn, cột, dầm, móng, mái, cửa, cầu thang, lan can, phòng; có vật liệu và bộ khối lượng `Qto_*` |
| **Mô hình 3D** `model.glb` | Xem xoay trong trình duyệt, bấm vào từng cấu kiện để xem thông số |
| **Ảnh render** | Phối cảnh, mặt tiền, cắt ngang từng tầng thấy các phòng, trong lòng nhà; Blender EEVEE với vân vật liệu thật |
| **Bản vẽ 2D** PDF + DXF | Mặt bằng từng tầng có trục định vị và tên cửa, mặt bằng mái, 4 mặt đứng, 2 mặt cắt, chi tiết cầu thang, bảng thống kê cửa; khổ A3, tỉ lệ tự chọn, cắt thẳng từ mô hình |
| **Khối lượng và chi phí** `.xlsx` | Đo từ IFC: đào đất, bê tông, cốp pha, thép, xây, trát, sơn, lợp mái…; đơn giá TP.HCM 2026, sửa được |
| **Báo cáo kiểm tra** | Lỗi và cảnh báo theo bộ luật công năng, QCVN/TCVN, kết cấu sơ bộ, kèm nguồn điều khoản |

Mọi file đều sinh từ **cùng một mô hình IFC**. Sửa mô hình thì bản vẽ, khối lượng và chi phí đổi theo.

## Giao diện

<table>
  <tr>
    <td width="50%"><img src="docs/anh/giao-dien-mo-ta.jpg" alt="Màn mô tả công trình"></td>
    <td width="50%"><img src="docs/anh/giao-dien-ket-qua.jpg" alt="Màn kết quả với mô hình 3D"></td>
  </tr>
  <tr>
    <td><b>Mô tả bằng lời.</b> Ngắn hay dài đều được; phần bạn không nói, agent tự quyết và ghi lại.</td>
    <td><b>Kết quả.</b> Xem 3D theo từng tầng, bấm chọn cấu kiện, nhờ agent sửa riêng một chỗ, tải IFC, bản vẽ, ảnh.</td>
  </tr>
  <tr>
    <td><img src="docs/anh/giao-dien-ban-ve.jpg" alt="Màn bản vẽ 2D"></td>
    <td><img src="docs/anh/giao-dien-khoi-luong.jpg" alt="Màn khối lượng và chi phí"></td>
  </tr>
  <tr>
    <td><b>Bản vẽ 2D.</b> Các tờ A3 cắt từ mô hình; phóng to, tải PDF hoặc DXF từng tờ hay cả bộ.</td>
    <td><b>Khối lượng và chi phí.</b> Sửa đơn giá ngay trong bảng, thêm hạng mục ngoài mô hình (cổng, tường rào, sân vườn…), tổng tính lại tức thì, tải Excel có công thức.</td>
  </tr>
  <tr>
    <td><img src="docs/anh/giao-dien-hoi-lai.jpg" alt="Agent hỏi lại khi mô tả mâu thuẫn"></td>
    <td valign="top">
      <b>Hỏi lại khi mô tả mâu thuẫn.</b> Agent chỉ dừng lại hỏi khi hai yêu cầu không thể cùng đúng, hoặc làm theo sẽ
      không an toàn. Mỗi chỗ có vài cách xử lý và một cách khuyên dùng.<br><br>
      Ngoài ra còn có:
      <ul>
        <li>sửa bằng lời ("thêm một cửa sổ ở phòng ngủ 2") và hoàn tác;</li>
        <li><b>chế độ chuyên sâu</b>: kéo tường, cửa, cột ngay trên mặt bằng, thêm, nhân bản và dời cả khối nhà, thêm nhà bảo vệ, nhà xe, tầng hầm, dốc xe, cầu trục, sửa từng thông số, bản nháp kiểm tra nhanh, lịch sử và so sánh phiên bản;</li>
        <li>xem từng vòng agent đã làm gì;</li>
        <li>dùng được trên điện thoại và bằng bàn phím.</li>
      </ul>
    </td>
  </tr>
</table>

## Dựng được nhiều loại công trình

<table>
  <tr>
    <td width="33%"><img src="backend/agent/reference_images/biet-thu-mau.jpg" alt="Biệt thự"></td>
    <td width="33%"><img src="backend/agent/reference_images/chung_cu.jpg" alt="Chung cư"></td>
    <td width="33%"><img src="backend/agent/reference_images/van_phong.jpg" alt="Văn phòng"></td>
  </tr>
  <tr>
    <td><b>Nhà ở</b>: nhà phố, nhà cấp 4, biệt thự, villa. Mái chóp, mái bằng, cửa vòm, phào chỉ, lan can con tiện.</td>
    <td><b>Chung cư</b>: tầng điển hình, tầng hầm, dốc xe, thang máy, mặt kính.</td>
    <td><b>Văn phòng</b>: lưới cột, vách kính treo, lam nhôm, vườn trên mái.</td>
  </tr>
  <tr>
    <td><img src="backend/agent/reference_images/truong_hoc.jpg" alt="Trường học"></td>
    <td><img src="backend/agent/reference_images/chua.jpg" alt="Chùa"></td>
    <td><img src="backend/agent/reference_images/nha_xuong.jpg" alt="Nhà xưởng"></td>
  </tr>
  <tr>
    <td><b>Trường học</b>: dãy phòng học, hành lang hở, lan can, mái tôn.</td>
    <td><b>Chùa</b>: mái cong đầu đao, chồng diêm, khung gỗ kê chân tảng, cửa bức bàn.</td>
    <td><b>Nhà xưởng</b>: khung thép chữ I tiền chế, mái tôn có cửa trời, xà gồ, cầu trục, cửa cuốn.</td>
  </tr>
</table>

![Bên trong nhà xưởng: khung thép, xà gồ, cầu trục và cửa cuốn](docs/anh/nha-xuong-ben-trong.jpg)

<sub>Ảnh chụp từ bên trong nhà xưởng mẫu: mọi cấu kiện đều là phần tử IFC thật (`IfcColumn`, `IfcBeam`, `IfcMember`,
`IfcTransportElement`…), không phải hình vẽ trang trí.</sub>

## Cách hoạt động

```mermaid
flowchart LR
    A[Lời mô tả] --> B[Agent AI<br/>ghi yêu cầu, viết bản thiết kế]
    B --> C{Kiểm tra<br/>công năng, quy chuẩn,<br/>kết cấu}
    C -- còn lỗi --> B
    C -- đạt --> D[Dựng IFC4<br/>Blender + Bonsai]
    D --> E{Render và<br/>tự chấm ảnh}
    E -- chưa đẹp --> B
    E -- đạt --> F[Xuất hồ sơ<br/>bản vẽ, khối lượng,<br/>chi phí, báo cáo]
    B -. mô tả mâu thuẫn .-> G[Hỏi lại người dùng]
```

1. **Agent không vẽ hình.** Nó viết một **bản thiết kế** dạng JSON theo khuôn mẫu chặt: khối nhà, tầng, phòng, cửa,
   mái, phong cách. Code tất định dựng bản thiết kế đó thành IFC: cùng bản thiết kế thì luôn ra cùng mô hình.
2. **Kiểm tra bằng code, không bằng cảm giác.** Bộ luật kiểm các lỗi như:
   - phòng chồng nhau, phòng nằm ngoài khối nhà, cửa không có tường;
   - diện tích so với yêu cầu, chiều cao thông thủy, ánh sáng tự nhiên;
   - cầu thang, lan can, hành lang; cửa mở vào bậc thang, đi thang vướng đầu;
   - mật độ xây dựng, vượt ranh đất;
   - kết cấu sơ bộ: nhịp dầm, cột không có gì đỡ, cửa cắt qua dầm.

   Lỗi trả về cho agent kèm vị trí để nó tự sửa.
3. **Tự chấm ảnh.** Agent render ảnh phối cảnh, so với ảnh mốc đã duyệt của cùng loại công trình, rồi tự sửa phần
   trông chưa đạt.
4. **Có giới hạn.** Mỗi lần chạy có số vòng và số lượt gọi AI tối đa. Hết lượt thì dừng, lưu lại, và chạy tiếp được.

Chi tiết: [kiến trúc](ARCHITECTURE.md) · [thiết kế sản phẩm và các quyết định](docs/thiet-ke.md).

## Kết quả đo bằng bộ chấm

[`eval/cases.toml`](eval/cases.toml) có 12 đoạn mô tả đúng như người dùng sẽ gõ. Máy chấm đọc file IFC agent sinh ra và
so với các tiêu chí của từng ca: số tầng, kích thước, loại cấu kiện, các phòng, vật liệu… Kết quả tốt nhất với
`gemini-3.8-flash`:

| Ca | Tiêu chí đạt | Ghi chú |
|---|---|---|
| 01 · Nhà phố 3 tầng + tum | 19 / 23 | |
| 02 · Nhà cấp 4 mái Thái ở quê | 17 / 18 | |
| 03 · Biệt thự 3 tầng tân cổ điển | 25 / 26 | |
| 04 · Villa nghỉ dưỡng ven biển | 18 / 20 | |
| 05 · Chung cư 9 tầng | 19 / 22 | |
| 07 · Văn phòng 7 tầng | 20 / 21 | |
| 08 · Trường tiểu học | 20 / 21 | |
| 11 · Chánh điện chùa | 11 / 14 | chấm trước khi có mái cong; chấm lại ở đợt sau |
| 12 · Mô tả mâu thuẫn | 2 / 2 ✅ | agent dừng lại hỏi đúng chỗ |
| 06 · Nhà xưởng khung thép | chưa chấm lại | vừa có khung thép, cầu trục |
| 09, 10 · Cầu, đường | chưa làm | cần IFC 4.3, để sau |

Tiêu chí còn trượt nhiều nhất là **điểm ảnh tự chấm**: hiện được 6–6,7/10, còn ngưỡng đạt là 7. Bảng điểm từng đợt
chấm nằm ở [`eval/ket-qua/`](eval/ket-qua/).

## Cài đặt và chạy

Cần **Windows x64**, Python 3.11, Node ≥ 24 (chỉ để build giao diện) và một key Gemini miễn phí. Mọi thứ cài vào
trong thư mục dự án, phiên bản ghim, không cài gì vào máy. Chạy lại các lệnh cài nhiều lần đều an toàn.

```bash
git clone https://github.com/NhanNHSE/bim-agent.git && cd bim-agent

python scripts/setup_env.py              # .venv + thư viện Python ghim trong requirements.lock
python scripts/setup_tools.py            # Blender 5.2.5 LTS + Bonsai 0.9.0 + ảnh vân vật liệu vào .tools/ (có kiểm SHA-256)
cd frontend && npm ci && npm run build && cd ..   # giao diện React → frontend/dist

cp .env.example .env                     # rồi dán key Gemini vào GEMINI_API_KEY=
.venv/Scripts/python -m backend ai-thu # thử key (tốn 1 lượt gọi)
.venv/Scripts/python -m backend web    # mở http://127.0.0.1:8765
```

Gỡ: xoá `.venv/`, `.tools/`, `frontend/node_modules/`, `frontend/dist/`.

### Dùng Gemini miễn phí

- Lấy key ở [Google AI Studio](https://aistudio.google.com/apikey), tạo trong một dự án Google **không gắn thanh toán**
  thì sẽ dùng gói miễn phí. Model mặc định là `gemini-3.8-flash`; đổi bằng `BIM_MODEL` trong `.env`.
- Gói miễn phí giới hạn số lượt gọi mỗi phút và mỗi ngày (xem
  [số thật của key bạn](https://aistudio.google.com/rate-limit)). Một lần thiết kế thường dùng 15–30 lượt gọi.
  Chương trình tự giãn nhịp. Hết lượt trong ngày thì nó lưu trạng thái, và hôm sau chạy lại đúng lệnh đó là làm tiếp.
- Ở gói miễn phí, Google được dùng nội dung gửi lên để cải thiện sản phẩm. Chương trình chỉ gửi lời mô tả, bản thiết
  kế và ảnh xem trước. Key nằm trong `.env` (không lên git) và không bao giờ được in ra log.

### Dòng lệnh

```bash
# agent thiết kế từ lời mô tả, tự kiểm tra và sửa, rồi xuất trọn bộ
.venv/Scripts/python -m backend thiet-ke "Nhà cấp 4 mái Thái, 3 phòng ngủ, hiên rộng"

# bản thiết kế có sẵn → IFC, kiểm tra, bản vẽ, khối lượng, chi phí, ảnh, báo cáo
.venv/Scripts/python -m backend xuat designs/biet-thu-mau.json

# chỉ kiểm tra theo bộ luật / chỉ dựng IFC / render một góc
.venv/Scripts/python -m backend kiem designs/chua-mau.json
.venv/Scripts/python -m backend dung designs/nha-xuong-mau.json
.venv/Scripts/python -m backend render out/nha-xuong-mau/model.ifc --views ben_trong cat_1 --corner sau_phai

# chạy bộ chấm trên vài ca
.venv/Scripts/python -m backend cham-ca --ca 02,03 --lan 1
```

Bản thiết kế mẫu của từng loại công trình nằm ở [`designs/`](designs/). Hướng dẫn chi tiết (biến môi trường, kiểm thử
giao diện, bộ chấm, chạy model AI trên máy): [docs/phat-trien.md](docs/phat-trien.md).

## Kiểm thử

```bash
.venv/Scripts/python -m pytest -m "not blender"   # 467 test, không cần Blender
.venv/Scripts/python -m pytest -m blender         # render thật bằng Blender
.venv/Scripts/python -m ruff check .
(cd frontend && npx vitest run && npx tsc --noEmit)    # test logic giao diện, kiểm kiểu
(cd frontend && npm run e2e)                           # dựng lại giao diện, Playwright đi trọn luồng
```

Test và e2e dùng **model giả theo kịch bản**, nên không tốn lượt gọi Gemini. Mọi bước có đầu ra hình ảnh còn được
nghiệm thu bằng mắt, so với ảnh mốc đã duyệt.

## Công nghệ

| Phần | Công nghệ |
|---|---|
| Lõi | Python 3.11, pydantic (khuôn mẫu bản thiết kế, cũng là JSON Schema cho AI) |
| BIM | IfcOpenShell 0.9 (IFC4), Blender 5.2 LTS + Bonsai (render EEVEE, glTF) |
| Bản vẽ, khối lượng | ifcopenshell.draw, shapely, matplotlib (PDF), ezdxf (DXF), openpyxl (Excel) |
| AI | Gemini qua `google-genai`; có lớp thử nghiệm cho model chạy trên máy qua llama.cpp |
| Web | FastAPI + uvicorn (chỉ nghe ở 127.0.0.1), React 19, TypeScript, Vite, three.js |
| Kiểm thử | pytest, ruff, vitest, Playwright |

## Cấu trúc

```
backend/       Python
  design/        khuôn mẫu bản thiết kế, đọc và kiểm nhất quán
  building/      bản thiết kế → IFC4: tường, mái, thang, khung bê tông, thép, gỗ; thư viện cấu kiện, vật liệu
  rules/         bộ luật: công năng, quy chuẩn, thoát nạn, PCCC, kết cấu
  outputs/       bản vẽ, khối lượng, chi phí, ảnh render, báo cáo
  ai/  agent/    gọi model AI; agent tự thiết kế, kiểm tra, sửa
  benchmark/     bộ chấm agent
  server/        máy chủ web
frontend/      giao diện React
designs/       bản thiết kế mẫu            eval/      12 ca kiểm thử và bảng điểm
scripts/       cài môi trường, công cụ     tests/     pytest
docs/          thiết kế, hướng dẫn, ghi chú kỹ thuật
```

Bản đồ mã nguồn và bảng "muốn sửa gì thì mở file nào": [ARCHITECTURE.md](ARCHITECTURE.md).

## Giới hạn

- Kiểm tra quy chuẩn và kết cấu **chỉ ở mức sơ bộ**. Kết quả để tham khảo ý tưởng; cần kiến trúc sư và kỹ sư có chứng
  chỉ kiểm tra trước khi xin phép hay thi công.
- Chi phí là ước tính theo bảng đơn giá mẫu, không thay dự toán.
- Chưa làm: cầu, đường (IFC 4.3); chia phòng bên trong căn hộ chung cư; nội thất.
- Đã thử thay Gemini bằng model **chạy trên máy** (llama.cpp): Qwen3.5-9B chưa đủ sức xếp phòng (0/2 ca đạt);
  Qwen4-35B-A3B làm nhà cấp 4 gần bằng Gemini (17/18 tiêu chí) nhưng chậm gấp 2,6 lần và chưa dựng được biệt thự 3
  tầng. Gemini vẫn là mặc định. Chi tiết ở [docs/phat-trien.md](docs/phat-trien.md).

## Lịch sử

Dự án được **xây lại từ đầu** từ ngày 3/12/2026. Hệ thống cũ (chatbot tra cứu QCVN và bộ sinh nhà phố) giữ ở tag
[`legacy-v1`](https://github.com/NhanNHSE/bim-agent/tree/legacy-v1). Những gì học được từ bản cũ:
[docs/legacy-v1.md](docs/legacy-v1.md).

| Đợt | Nội dung |
|---|---|
| 1 | Bản thiết kế → IFC4 → render có vân vật liệu |
| 2 | Bộ luật kiểm tra, khung BTCT, khối lượng, chi phí, bản vẽ 2D, lệnh xuất trọn bộ |
| 3 | Agent Gemini tự thiết kế, kiểm tra, sửa; tự chấm ảnh; bộ chấm 12 ca |
| 4 | Giao diện web: mô tả, theo dõi agent, hỏi lại, kết quả 3D, bản vẽ, chi phí, sửa bằng lời, chế độ chuyên sâu |
| 5 | Công trình ngoài nhà ở: trường học, chung cư, văn phòng, chùa, nhà xưởng |
| 6 *(tiếp theo)* | Chấm gộp đủ 12 ca, nâng điểm ảnh, nhà ở đạt trọn tiêu chí |
