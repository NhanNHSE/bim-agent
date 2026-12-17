# Kiến trúc bim-agent (bản xây lại)

> Thiết kế sản phẩm đã duyệt: [docs/thiet-ke.md](docs/thiet-ke.md). File này ghi **cách dựng** phần mềm: công nghệ, thư mục, ranh giới giữa các phần, luồng dữ liệu. Cập nhật mỗi khi đổi một trong các mục đó.
> Trạng thái (2026-12-12): đợt 1–4 xong; đợt 5 (công trình ngoài nhà ở) xong phần dựng, còn chấm gộp ở bước 6. Các phần ghi "(đợt N)" là phần thêm ở đợt đó. Hướng dẫn chạy và kiểm thử chi tiết: [docs/phat-trien.md](docs/phat-trien.md).

## 1. Công nghệ (phiên bản ghim)

| Phần | Công nghệ | Ghim ở | Ghi chú |
|---|---|---|---|
| Ngôn ngữ lõi | Python 3.11 | `pyproject.toml` | `.venv` trong dự án, cài bằng `python scripts/setup_env.py` |
| Khuôn mẫu bản thiết kế | pydantic 2.14.4 | `requirements.lock` | Đợt 3 dùng chính khuôn này làm JSON Schema cho Gemini |
| Ghi/đọc IFC | ifcopenshell 0.9.0.post1 | `requirements.lock` | Đúng bản Bonsai đang dùng, nên cả dự án chỉ có một phiên bản |
| Render, glTF | Blender 5.2.5 LTS + Bonsai 0.9.0-post1 | `tools.json` | Cài vào `.tools/` bằng `python scripts/setup_tools.py`; chạy ngầm, mỗi việc một tiến trình |
| Hình học 2D (khối lượng, bản vẽ) | shapely 2.2.0, numpy 2.4.6 | `requirements.lock` | |
| Bản vẽ | ifcopenshell.draw (cắt, loại nét khuất), matplotlib 3.11.2 (PDF, PNG), ezdxf 1.4.5 (DXF) | `requirements.lock` | Lõi vẽ chạy trong `.venv`, không cần Blender |
| Bảng chi phí | openpyxl 3.1.5 | `requirements.lock` | Excel có công thức |
| Test, lint | pytest 9.2.0, ruff 0.17.6 | `requirements.lock` | |
| Vật liệu có vân | Ảnh PBR CC0 (ambientCG) | `tools.json` | Tải vào `.tools/textures/`, có kiểm SHA-256 |
| AI (agent) | google-genai 3.7.0, model `gemini-3.8-flash`, gói miễn phí | `requirements.lock`, `bim_agent/ai/config.py` | Key trong `.env`; đổi model bằng `BIM_MODEL` |
| Máy chủ web | FastAPI 0.166.0, uvicorn 0.56.0 | `requirements.lock` | Chỉ nghe ở 127.0.0.1; API dưới `/api`, còn lại phục vụ `web/dist` (quyết định 26) |
| Giao diện | React 19.3.1, TypeScript 7.0.2, Vite 8.4.2, three.js 0.187.0, font Be Vietnam Pro (@fontsource 5.3.1) | `web/package.json` + `package-lock.json` | Node ≥ 24 chỉ để build; không thư viện router hay quản lý trạng thái |
| Test giao diện | vitest 5.1.2, Playwright 1.65.2 (kênh Edge có sẵn), httpx 0.29.0 (TestClient) | như trên, `requirements.lock` | |

## 2. Thư mục

```
bim_agent/
  design/      bản thiết kế: khuôn mẫu (schema.py), đọc file, kiểm tra tính nhất quán (check.py),
               tầng điển hình (typical.py: nở bản thiết kế, gộp phát hiện lặp về mục gốc)
  geometry/    hình học thuần Python: ghép hình chữ nhật, suy ra tường, mái chóp, mái cong (roof.py), quét profile,
               tiện tròn
  library/     thư viện cấu kiện (cửa vòm, cột tròn, cột vuông, lan can con tiện, song thép, tường lửng, phào chỉ,
               cầu thang…), gói phong cách (styles/*.json), bảng vật liệu (materials.json)
  structure/   khung BTCT sơ bộ tự sinh từ khối nhà: cột, dầm, giằng, móng (frame.py)
  build/       bản thiết kế → mô hình trung gian (model.py) → file IFC (ifc_writer.py); khung thép, mái tôn, cầu
               trục của nhà xưởng (steel.py)
  render/      chạy Blender: runner.py (trong .venv) gọi scene.py (chạy bên trong Blender)
  rules/       bộ luật kiểm tra (công năng, quy chuẩn, kết cấu sơ bộ, mô hình 3D), nguồn điều khoản nguon.json
  quantities/  đo khối lượng từ IFC (measure.py), bảng hạng mục (boq.py, he_so.json), ghi Qto vào IFC
  cost/        ước tính chi phí theo bảng đơn giá JSON (don_gia_tphcm_2026.json), xuất Excel và CSV
  drawings/    bản vẽ 2D: extract (lõi vẽ → nét theo mét), planes (chọn chỗ cắt), elements (phần tử dùng chung),
               plan_view (ghi chú mặt bằng), elevation_view (ghi chú mặt đứng, mặt cắt), sheet (dàn trang), pdf, dxf
  export.py    lệnh xuất trọn bộ và báo cáo bao-cao.md
  ai/          lớp giao tiếp AI (đợt 3): kiểu tin nhắn chung (base.py), Gemini thật (gemini.py: giãn nhịp, thử lại,
               hết lượt ngày), model chạy trên máy qua llama-server API kiểu OpenAI (local.py: tự bật máy chủ, đổi lịch
               sử sang tin nhắn OpenAI), model giả theo kịch bản cho test (fake.py), đọc key và cài đặt (config.py)
  agent/       agent (đợt 3): phiên làm việc trên đĩa (session.py), bộ công cụ (tools.py), lời dặn sinh từ schema
               và thư viện (prompts.py), tự chấm ảnh so với ảnh mốc (cham_anh.py, anh_moc/), vòng lặp và 6 điều kiện dừng (loop.py)
  eval/        bộ chấm (đợt 3): đo IFC và so với mong_doi (grader.py), chạy cả bộ và bảng điểm (runner.py)
  web/         máy chủ web (đợt 4): app.py (API, SSE, phục vụ bản build), du_an.py (dự án, trạng thái hiển thị),
               hang_doi.py + viec.py (hàng đợi một luồng, tiến trình con: thiết kế, trả lời, sửa bằng lời, hoàn tác,
               dựng lại bản sửa tay `sua_tay` không gọi AI, xuất), tien_trinh.py (nhật ký agent → các bước dễ đọc, vấn đề từng vòng và vòng đã sửa, các lượt),
               ket_qua.py (dữ liệu màn kết quả của bản đã giao), mo_hinh_3d.py (IFC → glb cho trình xem, kèm
               thông số từng cấu kiện và danh sách tầng; không chứa khung kết cấu), chi_phi.py (bảng khối lượng và
               chi phí của bản đã xuất; đơn giá người dùng sửa lưu ở don_gia.json, tính lại và ghi lại xlsx/csv ngay,
               không chạy agent), chuyen_sau.py (chế độ chuyên sâu: bản nháp nhap.json sửa bằng thao tác của
               sua_thiet_ke, kiểm tra nhanh không dựng IFC, so sánh và lịch sử phiên bản, nhật ký công cụ, bảng nhãn
               ô nhập từ khuôn mẫu pydantic), cai_dat.py (cài đặt agent dùng chung du-an/cai-dat.json)
  __main__.py  dòng lệnh: python -m bim_agent ...
designs/       bản thiết kế viết tay (JSON), vd biet-thu-mau.json
tests/         test nhanh (không cần Blender) và test đánh dấu `blender` (chậm)
scripts/       cài môi trường, công cụ; kiểm tra ca thử
eval/          12 ca "mô tả → mô hình" (cases.toml); ket-qua/<đợt chấm>/ bảng điểm (thư mục từng lần chạy gitignored)
out/           kết quả sinh ra (gitignored)
models/        model AI chạy trên máy, tải bằng scripts/setup_tools.py --ai-local (gitignored)
web/           giao diện React (đợt 4): src/screens (màn hình; Xem3D tải lười để chỉ màn kết quả kéo three.js;
               mỗi thẻ kết quả là một đường dẫn /du-an/<mã>/{anh,ban-ve,khoi-luong,bao-cao}, chế độ chuyên sâu
               /du-an/<mã>/chuyen-sau?chon=<id>),
               src/lib (dữ liệu dự án và phép đổi thuần, trinh-xem.ts = trình xem three.js), src/styles.css (token),
               e2e/ (Playwright); build ra web/dist
du-an/         dự án người dùng tạo trên giao diện (gitignored)
```

Quy ước đặt tên: **dữ liệu nghiệp vụ** (khoá JSON của bản thiết kế, tên lớp pydantic tương ứng, tên vật liệu) viết tiếng Việt không dấu, như `tang`, `phong`, `cua`, `rong_m`, vì người dùng sẽ thấy chúng ở chế độ chuyên sâu. **Code** (module, hàm, biến) viết tiếng Anh.

## 3. Ranh giới giữa các phần

```
design  ←  geometry  ←  structure  ←  library  ←  build  ←  render
(chỉ dữ liệu)  (chỉ toán)   (khung BTCT)    (cấu kiện)   (lắp ráp, ghi IFC)  (Blender)

build  ←  rules, quantities ← cost, drawings  ←  export
ai  ←  agent (dùng design, build, rules, render)  ←  eval
```

- `design` không biết gì về hình học hay IFC.
- `geometry` là toán thuần (đa giác, lưới tam giác); không import ifcopenshell, không import pydantic.
- `library` dùng `geometry` để sinh hình học cấu kiện từ thông số; không ghi IFC.
- `build` là nơi duy nhất ghi IFC. Mô hình trung gian (`build/model.py`) chỉ gồm dữ liệu thuần: cấu kiện, lớp IFC, vị trí, các khối hình học (đùn profile, lưới, bản sao). Nhờ vậy phần lớn được test mà không cần ghi file.
- `render/scene.py` chạy **bên trong Blender** và chỉ đọc file IFC. Nó không import gì từ `bim_agent`, trừ bảng vật liệu dạng JSON.
- `rules`, `quantities`, `drawings` chỉ đọc (bản thiết kế, mô hình đã lắp, file IFC); không sửa mô hình. Riêng `quantities.write_qto` ghi thêm bộ Qto vào file IFC (thay bộ cũ của chính nó nếu chạy lại).
- `ai` không biết gì về nhà cửa: chỉ có tin nhắn, lời gọi công cụ, ảnh, JSON. `agent` chỉ gọi AI qua giao diện `Model`, nên mọi test của agent và bộ chấm chạy bằng model giả, không tốn lượt Gemini.
- AI không bao giờ tự quyết là đạt: công cụ `hoan_tat` do code kiểm (0 lỗi, điểm ảnh ≥ 7 khi chấm so với ảnh mốc = 7), vòng lặp do code đếm. AI chỉ viết và sửa bản thiết kế qua công cụ; mỗi bản lưu thành phiên bản mới, không ghi đè.
- Phần ghi chú và dàn trang (`elements`, `plan_view`, `elevation_view`, `sheet`) không biết định dạng file: chúng tạo các phần tử (nét, chữ, kích thước, cao độ) theo mét trên mặt phẳng nhìn; `pdf.py` và `dxf.py` vẽ lại cùng các phần tử đó. Chiều phụ thuộc: `elements` ← `plan_view`, `elevation_view` ← `sheet` ← `pdf`, `dxf`.

## 4. Luồng dữ liệu (đợt 1)

```
designs/biet-thu-mau.json
   │  design.load(): kiểm khuôn mẫu (pydantic) + kiểm nhất quán (id, tham chiếu, phòng nằm trong khối…)
   ▼
BanThietKe  (ý đồ: khu đất, tầng, khối, phòng, cửa, cột, ban công, mái, phong cách, giả định)
   │  build.plan(): suy ra tường từ ranh giới phòng, sàn từ khối, lỗ mở, cấu kiện từ thư viện
   ▼
Model  (danh sách cấu kiện + hình học; thuần dữ liệu)
   │  build.ifc_writer.write(): IFC4, đơn vị mét, GUID tất định
   ▼
out/<tên>/model.ifc
   │  render.runner: Blender chạy ngầm (-b), tiến trình riêng, có giới hạn thời gian và số luồng
   ▼
out/<tên>/render/*.png, out/<tên>/model.glb
```

Lệnh:

```bash
.venv/Scripts/python -m bim_agent dung designs/biet-thu-mau.json        # → out/biet-thu-mau/model.ifc
.venv/Scripts/python -m bim_agent render out/biet-thu-mau/model.ifc     # → ảnh render + glTF
```

Mỗi lệnh là một điểm lưu: render hỏng thì chạy lại riêng render, không phải dựng lại IFC.

### Xuất trọn bộ (đợt 2)

```
bản thiết kế ─► model.ifc ─► đo khối lượng (ifcopenshell.geom) ─► Qto ghi vào model.ifc
                    │                 └─► bảng hạng mục ─► × đơn giá ─► chi-phi.xlsx / .csv
                    ├─► bộ luật (bản thiết kế + mô hình + IFC) ─► kiem-tra.txt / .json
                    ├─► ifcopenshell.draw ─► nét theo mét ─► ghi chú, dàn trang ─► ban-ve.pdf, ban-ve.dxf, ban-ve/*.png
                    └─► Blender ─► render/*.png, model.glb
                                                     tất cả ─► bao-cao.md, xuat.json
```

```bash
.venv/Scripts/python -m bim_agent xuat designs/biet-thu-mau.json [--no-render] [--don-gia file.json]
```

### Bản vẽ

- Lượt 1 của lõi vẽ: mặt bằng mọi tầng (cắt ở cao độ mặc định của ifcopenshell.draw) và 4 mặt đứng.
- Mặt cắt A-A (y = const, nhìn về phía sau nhà) và B-B (x = const, nhìn sang phải) do `drawings/planes.py` chọn: một mặt đi dọc vế thang, cả hai tránh trục tường, dầm, cột. Đặt bằng "camera" (IfcAnnotation ObjectType `DRAWING`, thân là hộp kéo theo hướng nhìn) thêm vào bản sao IFC trong bộ nhớ, **mỗi mặt cắt một lượt** (xem bẫy ở mục 8).
- Mặt bằng: tô tường và cột, cánh cửa mở 90° và cung quét (vẽ lại từ bản thiết kế), tên và diện tích lọt lòng của phòng, chuỗi kích thước theo mép khối, ranh đất, ký hiệu mặt cắt. Mặt đứng, mặt cắt: bỏ nét dưới mặt sân, đường mặt đất, chuỗi kích thước cao độ, ký hiệu cốt.
- Tỉ lệ chuẩn 1:100 (1:200, 1:500 khi không vừa); hai hình một tờ phải thu nhỏ thì tách mỗi hình một tờ. Khổ A3 ngang, khung tên dọc bên phải có câu "cần kiến trúc sư và kỹ sư có chứng chỉ kiểm tra".
- DXF: mm thật 1:1 trong model space, mỗi tờ một hàng; lớp `CAT-<loại cấu kiện>`, `NHIN`, `TO-*` (hatch), `KICH-THUOC` (dimension thật), `CHU`, `CAO-DO`, `CUA-DI-MO`, `RANH-DAT`, `MAT-DAT`, `KY-HIEU`.

### Agent (đợt 3)

```
lời mô tả ─► vòng lặp (loop.py) ─► Gemini (lời dặn + lịch sử + khai báo 8 công cụ)
                 ▲                       │ gọi công cụ
                 │                       ▼
                 └── kết quả công cụ ◄── tools.py: ghi_yeu_cau, viet_thiet_ke / sua_thiet_ke (lưu vNNN.json),
                                          dung_va_kiem_tra (IFC + bộ luật), render_va_cham (Blender + 1 lượt chấm ảnh),
                                          xem_thiet_ke, hoi_lai, hoan_tat (code kiểm đạt)
phiên: out/phien/<ngày-giờ>/  mo-ta.txt, vNNN.json, ifc/, xem/, nhat-ky.jsonl, state.json (lịch sử, vòng, lượt, kết thúc)
```

- Dừng khi: đạt, hỏi lại, bế tắc (cùng lỗi 3 vòng liền hoặc 3 lần liền không gọi công cụ), hết vòng (8) hoặc hết lượt (40), người dùng tạo file `dung`, ảnh không lên điểm (3 lần chấm liền không vượt mốc 0,3; đưa bản đạt luật có điểm cao nhất). Hết lượt ngày hoặc lỗi AI là **tạm dừng**: state.json đã lưu, `thiet-ke --tiep <phiên>` chạy tiếp từ đúng chỗ.
- Gemini 3 đòi gửi lại `thought_signature` của lời gọi công cụ: lịch sử lưu nguyên `Content` (model_dump_json) để chạy tiếp vẫn hợp lệ. Chỉ giữ ảnh của lượt chấm mới nhất trong lịch sử cho đỡ token.
- **Gói lịch sử:** chữ ký suy nghĩ chiếm phần lớn lịch sử (lần chạy thật đầu: ~60 nghìn token vào mỗi lượt gọi). Hết một vòng mà lịch sử dài quá 60 nghìn ký tự thì code thay cả lịch sử bằng một tin tóm tắt (lời mô tả, yêu cầu, số vòng, bản mới nhất đầy đủ, điểm ảnh các bản, kết quả công cụ vừa chạy, ảnh mới nhất). Tin của người dùng mở lượt mới nên chữ ký cũ không còn phải gửi.
- **Theo đúng số người dùng nêu:** phòng có `dt_yeu_cau_m2` (agent chép từ mô tả, không tự đổi; người dùng sửa được ở chế độ chuyên sâu). Luật `dien_tich_yeu_cau` so với diện tích lọt lòng: thiếu quá 15 % là cảnh báo, thừa quá 15 % là gợi ý. Lý do: lần chạy thật đầu (2026-12-10) agent thu phòng ngủ 15 m² còn 10,4 m² mà không báo; tiêu chí "khớp mô tả" của lượt chấm ảnh chỉ nhìn ngoài nhà.
- **Ảnh mốc** `bim_agent/agent/anh_moc/biet-thu-mau.jpg`: ảnh xem trước của căn mẫu đã duyệt, gửi kèm mỗi lần chấm và quy ước là 7/10. Tạo lại bằng `python scripts/tao_anh_moc.py`.
  Từ đợt 5 mỗi loại công trình có ảnh mốc riêng `anh_moc/<loai>.jpg` (vd `truong_hoc.jpg`), tạo từ căn mẫu
  `designs/<loai>-mau.json` bằng `python scripts/tao_anh_moc.py --loai truong_hoc` sau khi chủ dự án duyệt render.
  `cham_anh.anh_moc_cho(loai)` chọn ảnh; loại chưa có ảnh riêng thì dùng ảnh biệt thự và state.json ghi chú lại.

### Loại công trình, tầng điển hình (đợt 5)

- `loai_cong_trinh` (mặc định `nha_o`) chọn ảnh mốc và bộ luật. Mỗi luật ghi `loai` là tập loại công trình điều khoản
  viết cho (`None`: mọi loại); luật TCVN 13967, mật độ xây dựng, kết cấu sơ bộ BTCT có `loai=NHA_O`.
  Loại khác mang nhãn `NHAN_CHUA_KIEM` ("Chưa kiểm đủ quy chuẩn") ở màn kết quả, `bao-cao.md`, `kiem-tra.txt` và
  khung tên bản vẽ, kèm câu `rules.chua_kiem(loai, cap_hoc)` ("Đã kiểm: …. Chưa kiểm: …") từ `rules/pham_vi.py`: mỗi
  mục "đã kiểm" là một câu thường kèm tiền tố nguồn của các luật làm nên nó (`Muc`), riêng cho từng loại và cấp học.
  tests/test_rules_pham_vi.py đối chiếu hai chiều với luật đang chạy của từng loại: thêm luật mà quên sửa danh sách,
  hay danh sách nêu điều không có luật nào kiểm, thì test đỏ. Nhà ở không có nhãn.
- Phần chung của luật an toàn cháy (QCVN 06:2022/BXD) ở `rules/pccc.py`: nhóm F theo loại công trình (Bảng 6), số
  người theo hệ số không gian sàn (Bảng G.9; xưởng theo `so_cong_nhan`), chiều cao PCCC (mục 1.4.9: tới bậu cửa sổ
  cao nhất của tầng trên cùng, bỏ tum kỹ thuật; lan can ban công, hành lang hở, mái có vườn tính tới mép trên), và
  `EscapeGraph`: đồ thị thoát nạn một tầng (nút là cửa đi và điểm trên ranh hai phòng thông nhau; trong hành lang, sảnh,
  thang tầng 1 và các phòng `through`, nút nối thẳng với nhau). Lối ra: tầng 1 là cửa ra ngoài và cạnh hở của phòng hở;
  tầng khác là cửa vào buồng thang. `from_door` cho quãng tới lối ra gần nhất và cửa có nằm giữa hai lối ra không
  (hai lối ra mà bước đầu đi ngược hướng nhau); `farthest` cho điểm xa nhất trong phòng (Bảng G.2b, G.3).
  `BanThietKe.cap_hoc` (tiểu học, THCS, THPT) và `so_cong_nhan` chọn ngưỡng cho trường học và nhà xưởng.
  Sảnh chỉ tính người ở tầng 1 (sảnh đón khách); sảnh thang dưới hầm, ở tum là lối đi phụ trợ (chú thích G.3).
- Luật thoát nạn QCVN 06 ở `rules/thoat_nan.py` (tập `THOAT_NAN`, 10 luật, nhóm `quy_chuan`, không áp cho nhà ở):
  số lối ra của gian phòng (3.2.5) và của tầng (3.2.6, 3.2.7), lối ra phân tán (3.2.8), kích thước lối ra (3.2.9),
  hành lang (3.3.5, 3.3.6), vế thang (3.4.1–3.4.3), khoảng cách tới lối ra (Phụ lục G), chiều cao PCCC và diện tích
  tầng (Phụ lục H), buồng thang N1 khi cao trên 28 m (3.4.13, chỉ cảnh báo vì bản thiết kế không ghi loại buồng thang),
  thang tầng 1 ra ngoài không xuyên phòng (3.2.1a). Chùa chưa có nhóm F nên bỏ khoảng cách và chiều cao PCCC.
  Giả định chung: bậc chịu lửa I, cấp S0; nhà xưởng hạng C. Phòng thông nhau (`mo_thong`) gộp thành một gian; lối ra
  ở tầng 1 là cửa ra ngoài của phòng không phụ trợ và cạnh hở, ở tầng trên là cửa vào buồng thang.
- Luật QCVN 04 cho nhà chung cư ở `rules/chung_cu.py` (tập `CHUNG_CU`, 7 luật, nhóm `quy_chuan`, `loai={"chung_cu"}`):
  diện tích sử dụng căn hộ từ 25 m² (2.2.4.1; thông thủy cộng toàn bộ ban công giáp cạnh căn, mục 1.4.13), tỷ lệ căn
  dưới 45 m² (2.2.4.2, chỉ gợi ý vì không biết loại dự án), phòng ngủ từ 9 m² (2.2.4.4), chiều cao thông thủy theo loại
  phòng (2.2.10), cửa sổ cứu nạn 600 × 600 mm cho căn không có ban công (2.2.11), lan can 1,4 m (2.2.12: đọc
  `cao_m` của mọi `IfcRailing`, ban công và phòng hở trên tầng 1 không có lan can, tường chắn mái có vườn), số thang
  máy theo số tầng (mục 1.4.14: kể tum, không kể hầm) và 70 căn một thang (2.4.1, 2.4.2), thang máy chữa cháy khi cao
  PCCC trên 50 m hay hầm sâu quá 9 m (2.4.3, cảnh báo). Chung cư được dựng lan can 1,4 m
  (`assemble.RAILING_APARTMENT`; công trình công cộng khác 1,1 m, nhà ở theo gói phong cách).
- Luật trường học ở `rules/truong_hoc.py` (tập `TRUONG_HOC`, 9 luật, `loai={"truong_hoc"}`, mức cảnh báo vì là
  tiêu chuẩn): số tầng (TCVN 8793 4.2.4: tiểu học quá 3 tầng; TCVN 8794 4.2.4: trung học quá 4 tầng); riêng tiểu học
  kiểm thêm TCVN 8793: phòng học ở tầng hầm (5.1.4), chiều cao thông thủy theo Bảng 1 (5.1.7), hành lang lọt lòng
  từ 2,1 m và lan can hành lang hở từ 1 m (5.1.8), cầu thang bậc ≤ 150 mm, mặt bậc ≥ 300 mm, dốc 22–24°, vế thang
  chính 1,8 / 2,1 m (trên 200 học sinh), vế phụ 1,2 m (5.1.9; thang rộng nhất tầng là thang chính), phòng học lấy
  sáng một phía rộng ≤ 7,2 m (5.2.2), diện tích 1,25 m²/học sinh với lớp 35 em (5.2.3, gợi ý), hai cửa từ 1 m (5.2.7,
  5.2.8). Chưa rõ cấp học (`cap_hoc` trống) thì không kiểm; THCS, THPT mới có mục 4.2.4 (chưa đọc được mục 5 của
  TCVN 8794). Trường tiểu học được dựng cầu thang bậc 150 mm dốc 23° (`assemble.PRIMARY_RISER`, `PRIMARY_SLOPE`).
- Luật nhà xưởng ở `rules/nha_xuong.py` (tập `NHA_XUONG`, `loai={"nha_xuong"}`, cảnh báo): TCVN 4604 3.1.8 từ nền tới
  đáy kèo (hay chiều cao tầng) từ 3,6 m; 4.2.7 cửa trời dài không quá 84 m. Bộ dựng đặt cửa trời lùi vào một bước
  cột (hàng cột ngang đầu tiên) từ mỗi đầu hồi; không tìm được hàng cột thì lùi `MONITOR_INSET` (8 m, tối đa 1/6).
- Kết cấu sơ bộ cho công trình không phải nhà ở ở `rules/ket_cau.py` (`CONG_TRINH`, luật bước 4). Luật nhà ở giữ
  nguyên; mỗi luật công trình là bản cho công trình của một luật nhà ở:
  `nhip_dam_cong_trinh` (dầm BTCT 9/12 m, thép đỡ sàn 12/18 m, gỗ 6/8 m: cảnh báo/lỗi), `o_san_cong_trinh` (cạnh ngắn
  6/9 m, sơ bộ sàn dày cạnh ngắn / 40), `cot_khong_do_cong_trinh` (cột đứng trên dầm sàn dưới → dầm chuyển, cảnh báo;
  ở tầng trên cùng như tum → gợi ý; không đứng trên dầm nào → lỗi), `dam_thap_thoat_nan` (QCVN 06 3.3.6, 2 m). Nguồn
  `so_bo_ket_cau_cong_trinh` (kinh nghiệm, chưa xác nhận). Chỉ xét dầm, sàn thật sự được dựng (`built_beams`: id có
  trong mô hình; `panel_slab`: tấm sàn phủ tâm ô), đáy dầm đo từ cấu kiện (`beam_bottom`, khung thép là tiết diện chữ I
  thật), phát hiện gom một dòng mỗi mức cho cả công trình. `cua_cat_dam` chạy cho mọi loại, bỏ cửa không có tường chủ
  (vách kính treo).
- `cua_trung_cot` (mọi loại, nguồn `nguyen_tac`): lỗ cửa chồng quá 1 cm theo chiều dài tường và theo cao độ lên cột nằm
  trong tường hoặc đứng cách mặt tường tới `COLUMN_REACH` (0,1 m, cột thép sát mặt trong tường). Xét cả cột BTCT khuất
  trong tường: ảnh phối cảnh không vẽ chúng (`lo_ra`) nhưng trong IFC cột xuyên qua cửa. Thông báo gợi ý `cach_m` gần
  nhất ở hai phía tránh được mọi cột và cửa khác trên cùng tường (làm tròn ra ngoài 5 cm), không có thì bảo thu hẹp
  cửa. `Context.wall_refs` tra được cả id từng lớp của tường nhiều lớp, và `_on_wall` lấy tầng theo cửa: cửa tầng lửng
  nhà xưởng khoét vào lớp tôn của tường tầng 1 cao suốt hai tầng.
- Căn mẫu cố tình sai (luật bước 5): `designs/<loai>-mau-loi.json` sinh bằng `scripts/tao_mau_loi.py` từ căn mẫu đã
  duyệt cộng một lô thao tác `agent.tools.apply_ops` (mỗi lỗi một dòng `gia_dinh`). tests/test_rules_mau_loi.py khóa
  đúng các phát hiện mới so với căn mẫu và kiểm file trên đĩa khớp script. Tên phòng, tầng đặt giữa câu thông báo đi
  qua `rules.base.thuong` (chỉ viết thường chữ đầu: "phòng học A2", "WC nam"). Agent sửa được mọi mục của khuôn mẫu
  trừ `khuon` (`LIST_SECTIONS`, `VALUE_SECTIONS` có cả `cau_truc`, `cap_hoc`, `so_cong_nhan`; test khóa).
- Khung (`structure/frame.py`) liên quan: `support_beams()` thêm dầm đỡ (`kind = "do"`) ở sàn ngay dưới khối bắt đầu
  từ tầng trên, theo tim tường các cạnh nằm trên sàn mà chưa có dầm, kéo tới dầm vuông góc gần nhất và chia nhịp ở mỗi
  dầm cắt qua; đánh số sau các dầm cũ cùng cao độ. `void(k, i)`: cao độ trong lòng khối thông tầng không có dầm lưới bên
  trong và ô sàn của khối đó (sàn lửng dùng khung riêng của khối thường chồng bên trong). `steel_frame()` xét dầm đỉnh
  tầng dưới mái tôn theo điểm giữa dầm (chỗ hai mái giáp nhau, đầu dầm nằm ngoài từng mái).
- Tầng điển hình: `Tang.giong_tang` trỏ tới tầng mẫu. Bản thiết kế lưu (và agent đọc, người dùng sửa) ở dạng gọn.
  `design.typical.expand(bt)` chép phòng, cửa, cột, ban công của tầng mẫu sang từng tầng giống nó, id bản sao là
  `<id gốc>~<id tầng>` (khuôn mẫu cấm `~` trong id, nên bản sao luôn nhận ra được). Ba chỗ nở: `Assembly.__init__`
  (nên IFC, khối lượng, bản vẽ thấy đủ tầng qua `asm.bt`), `rules.Context` và `design.check.consistency`.
  Không có tầng điển hình thì `expand` trả lại đúng đối tượng cũ: IFC giống từng byte.
- `typical.merge_copies` gộp phát hiện lặp lại ở các bản sao về mục gốc (tầng mẫu cũng có thì bỏ; chỉ bản sao có thì
  giữ một dòng, ghi "lặp lại ở tầng …"). Ở giao diện, bấm vào bản sao trong hình 3D (`P2-ngu~T5`) mở mục gốc ở tầng mẫu.
- Phòng hở (`Phong.ho`, quyết định 34): `Assembly.storey_walls` chia mỗi cạnh đường bao thành khoảng có tường và khoảng
  giáp phòng hở; tường bao chỉ dựng ở khoảng có tường (đầu giáp khoảng hở cắt vuông và kéo thêm nửa bề dày tường ngăn để
  che đầu tường ngăn). `asm.open_edges[tầng]` (theo phòng) và `asm.open_runs[tầng]` (đã gộp) ghi các đoạn không tường;
  `on_open_edge()` dùng cho: sơn cột, dầm khung lộ ra (vai trò `cot`, vật liệu IFC vẫn là bê tông), luật `cot_trong_phong`
  bỏ qua cột ở mép hở, luật `loi_di` nối phòng hở tầng 1 ra ngoài. Lan can phòng hở (`<phòng>-LC`, từ tầng 2) và lan can
  ban công dùng chung `Assembly.railing()` theo kiểu `con_tien | song_thep | tuong_lung`. `structure/frame.py` chia thêm
  cột ở cạnh ngắn của khối khi phòng hở chạy dọc cạnh đó dài hơn 4,5 m.
- Tầng hầm (`Tang.ham`, quyết định 37): `bt.ground_index` là chỉ số tầng 1 thật, `bt.tang_1` là id của nó;
  `elevation()`/`top()` trừ chiều cao các tầng hầm. Mọi chỗ cần "tầng 1" (nền, bậc, lối vào, ban công tầng trệt, luật lối
  đi, mật độ) dùng hai thuộc tính này, không dùng `tang[0]`. Tường bao hầm vai trò `tuong_ham`; đáy hầm `NEN-<hầm>-k`
  dày `BASEMENT_SLAB`; nền tầng 1 chỉ phủ phần ngoài hầm (`_difference_loops`). `structure/frame.py`: cột tầng 1 ngoài hầm
  có móng riêng, móng dưới hầm nằm dưới đáy hầm.
- Dốc xe (`BanThietKe.doc_xe`, quyết định 38): `design.check.ramp_geometry` tính chiều dài, độ sâu, độ dốc;
  `Assembly.ramps()` dựng IfcRamp (`lib.ramp`) và khoét cửa xe `<dốc>-LO` vào tường hầm tìm bằng `wall_on()`. Render
  (`scene.ground`) khoét mặt cỏ và sân lát theo hình bao của IfcRamp; máy ảnh bỏ các đỉnh dưới cốt sân khi đặt khung.
- Mái bằng (`Mai.kieu = "bang"`, quyết định 39): `Assembly.flat_roof()` dựng lớp mái (vai trò `mai_bang`) và tường chắn
  mái `<mái>-TC` (IfcWall PARAPET) theo các đoạn mép ngoài không tựa vào khối cao hơn (`_chain_paths`). Phào tầng chỉ
  nhường chỗ cho mái chóp, nên tầng có mái bằng vẫn có gờ phân tầng.
- Thang máy (quyết định 40): `Assembly.shaft_holes()` khoét sàn cho cả phòng thang và thang máy; `shaft_stacks()` gom
  phòng thang máy chồng nhau, `lifts()` đặt một IfcTransportElement `TM-<phòng thấp nhất>` mỗi chồng.
- Từ vựng chung cư (quyết định 41, 42): `lib.storefront` (cửa sổ `mat_kinh`), `lib.lift_door`, `lib.glass_railing`
  (lan can `kinh`), gói `styles/hien_dai.json` (không có profile `chi_cua` nên không có chỉ cửa), `Tang.vat_lieu_tuong`
  (tra trong `materials.json`, sai tên là lỗi `vat_lieu`).
- Vách kính treo (quyết định 46): `build/facade.py` tính bố cục trên một đoạn mặt nhà (đố dọc, đố ngang, tấm kính, băng
  kính mờ, chỗ cửa đi); `Assembly.storey_walls()` coi phần mặt có vách kính như đoạn hở và ghi `glass_runs`;
  `glass_door()` lắp cửa đi vào vách; `curtain_walls()` dựng IfcCurtainWall `<vách>-<tầng>` không có hình, các phần có
  `Element.parent` để `ifc_writer` gộp bằng IfcRelAggregates. Luật `thieu_hinh` chấp nhận cấu kiện không hình có phần con
  có hình.
- Lưới cột (quyết định 47): `structure/frame.py` `_even()` chia cạnh khối, `grid_point()`, cột giữa sàn mặt cắt vuông, dầm
  và ô sàn theo lưới; luật `cot_trong_loi` (`rules/cong_nang.py`) áp cho mọi loại công trình.
- Lam che nắng, vườn mái (quyết định 48, 49): `Assembly.fins()` (IfcShadingDevice USERDEFINED/LOUVER, `Element.object_type`),
  `Assembly.roof_garden()` (`<mái>-CO` thảm cỏ, `<mái>-BON` bồn cây), lan can kính mép mái `<mái>-LC` trong `flat_roof()`.
  Khối lượng: `VACH_KINH`, `LAM_NHOM`, `VUON_MAI`, `BON_CAY`.
- Chùa (quyết định 53–58): `geometry/roof.py` dựng mái cong (`curved_roof`: trường độ cao võng, góc vểnh và vươn, lưới
  theo từng mặt mái; `inner=` cho mái vành của chồng diêm), `co_diem()` (ván cổ diêm theo bụng tầng mái trên, cột trốn),
  `ornaments()` (bờ nóc, bờ dải, đầu kìm, đầu đao: ống quét `tube()` theo đường 3D, `curl()`). `Assembly.curved_roof()` xếp
  một hoặc hai tầng mái, `free_corners()` bỏ vểnh ở góc nằm dưới mái khác. Khung gỗ: `Style.frame == "go"` →
  `structure/frame.py` cột Ø `cot_go_m`, xà rộng 0,22 m, nhịp theo `khoi.nhip_x_m/nhip_y_m` (`_spans`); `Assembly.structure()`
  dựng `library.components.wood_column()` (chân tảng + thân thon) trên mặt nền, xà có thuộc tính `go = 1`. Cửa
  `panel_door()` (mẫu `buc_ban`). Khối lượng: `GO_COT`, `GO_XA`, `CHAN_TANG`, `LOP_NGOI_MUI_HAI`, `BO_MAI`, `DAU_DAO`,
  `CO_DIEM`; cột, xà gỗ không vào bê tông, cốp pha, thép. Sân lát: vai trò `san_truoc` → thuộc tính `san_truoc` của
  IfcSite → `render/scene.py ground()`. Trình xem web (`web/mo_hinh_3d.py`) hiện khung có `lo_ra = 1` như ảnh render.
- Nhà xưởng (quyết định 59–67): khoảng thông của khối `thong_tang` tính ở `design.check.hall_voids()` (dùng cho luật,
  diện tích sàn), `opening_room()` cho chiều cao cửa trên tường thông tầng, `crane_rails()`/`crane_span_lines()` cho cầu
  trục. `Assembly.storey_walls()` dựng tường mặt thông tầng một lần ở `tu_tang` cao tới `wall_top()` (đáy tôn mái nếu có
  mái tôn) và ghi cùng `WallRef` vào mọi tầng của khối; `ext_wall()` tách gạch `<tầng>-TNnn` và tôn ốp `<tầng>-OTnn`
  (`Clad`); `cut_layers()` khoét cửa qua mọi lớp. `slabs()` bỏ sàn trong lòng thông tầng và dưới mái tôn. Gói có
  `khung: thep` thì `structure()` gọi `steel_frame()`: cột chữ I (`column_runs` gộp các tầng trong lòng thông tầng),
  dầm chỉ ở cao độ có sàn hoặc mái của khối chứa nó, không dưới mái tôn. `build/steel.py` chứa phần thuần hình học:
  `ISection` và công thức tiết diện, `MetalRoof` (toạ độ dọc nóc s, ngang t; tôn sóng, cửa trời, lá chớp, úp nóc, đầu
  hồi, máng xối), `crane_meshes()`. `metal_roof_elements()` dựng IfcRoof GABLE_ROOF, tôn đầu hồi `<mái>-HOI1/2`, kèo
  `<mái>-KEOnn` theo `frame_lines()`, xà gồ `<mái>-XGnnn` (IfcMember PURLIN), cột cửa trời `<mái>-CTnnn`; `girts()` xà gồ
  tường `XGTnnn`; `cranes()` dầm ray `<ct>-DRnn`, vai cột `<ct>-VCnn`, cầu trục `<ct>`. `Extrusion.shape` cho
  `ifc_writer` ghi IfcIShapeProfileDef/IfcCShapeProfileDef thay cho đa giác. Cửa cuốn: `library.components.roller_door()`.
  Khối lượng: `THEP_KET_CAU`, `XA_GO`, `LOP_TON_SONG`, `OP_TON_TUONG`, `CUA_TROI`, `CUA_CUON`, `CAU_TRUC`, `NEN_XUONG`
  (thuộc tính `thep = 1` loại cấu kiện thép khỏi bê tông). Render: `scene.corrugate()` tạo sóng tôn; góc nhìn
  `ben_trong` (`biggest_space()`, `inside_view()`).

### Bộ chấm (đợt 3)

```
eval/cases.toml ─► mỗi ca × 3 lần: phiên agent ở eval/ket-qua/<đợt>/<ca>/lan-k/ ─► IFC bản cuối
                   ─► grader.py: số tầng, chiều cao, hình bao, đếm lớp IFC, phòng, vật liệu ─► cham-ca.json
                   ─► bang-diem.json, bang-diem.md (dựng lại từ các thư mục, chạy lại ra cùng kết quả)
```

- Tên đợt chấm = model + dấu vân tay của lời dặn, công cụ, tiêu chí ảnh, số vòng: đổi prompt là sang đợt mới để so sánh.
- Thứ tự lần 1 mọi ca rồi lần 2, lần 3. Hết lượt ngày thì dừng cả bộ; chạy lại là bỏ qua lần đã xong, làm tiếp lần dở.
- Kết quả chấm lưu kèm khoá (mong_doi, chuẩn, phiên bản máy chấm): đổi một trong số đó là tự chấm lại, không gọi AI.

```bash
.venv/Scripts/python -m bim_agent cham-ca [--ca 02,03,12] [--lan 3] [--khong-render]
```

## 5. Quy ước hình học

- Đơn vị **mét** ở mọi nơi: bản thiết kế, mô hình trung gian, IFC (`IfcSIUnit` LENGTHUNIT không tiền tố).
- Trục: **x** dọc mặt tiền (trái → phải khi đứng ngoài đường nhìn vào), **y** từ mép đất giáp đường vào trong, **z** hướng lên.
- Cao độ ±0.00 là mặt sàn tầng 1. Sân nằm ở `khu_dat.cot_san_m` (thường âm).
- Cạnh của phòng: `truoc` (phía đường, y nhỏ), `sau`, `trai` (x nhỏ), `phai`.
- Phòng của một tầng lát kín mặt bằng tầng đó, đo tới **mặt ngoài** tường bao. Tường bao nằm phía trong đường bao. Tường ngăn nằm giữa ranh giới hai phòng.
- Góc tường bao được vát chéo (mỗi tường là một hình thang trên mặt bằng), nên không có khối chồng lên nhau ở góc. Đầu tường
  giáp đoạn không tường của phòng hở thì cắt vuông.

## 6. Dựng tất định

- GUID của mỗi cấu kiện = băm (tên bản thiết kế + id cấu kiện), không ngẫu nhiên.
- Header IFC có dấu thời gian cố định. Thứ tự tạo thực thể chỉ phụ thuộc vào bản thiết kế.
- Test: dựng hai lần, so từng byte.

## 7. Chạy Blender ổn định, nhẹ máy

- Mỗi lúc chỉ một tiến trình Blender (file khoá `out/.blender.lock`).
- `blender -b -t 4`: giới hạn 4 luồng CPU. Render EEVEE với số mẫu có giới hạn; độ phân giải tối đa 1920×1200 trong đợt 1.
- Có giới hạn thời gian (mặc định 600 giây); quá hạn thì dừng tiến trình và chạy lại một lần.
- Nhật ký đầy đủ của Blender ghi vào `out/<tên>/render/blender.log`.

### Cảnh render (`render/scene.py`)

- Vật liệu lấy theo tên kiểu bề mặt trong IFC, tra bảng `library/materials.json`. Vật liệu có `van` dùng bộ ảnh PBR trong `.tools/textures/<van>/` (Color, Roughness, Displacement), không cần UV: chiếu hộp theo toạ độ thế giới (`co_van_m` = kích thước thật của một ô ảnh); mái (`anh_xa: "mai"`) trải ảnh dọc theo dốc mái. `nhuom` nhân màu `mau` vào ảnh, `loi` là độ nổi khối.
- Nền cỏ rộng 3 km (che hết phần trời dưới đường chân trời) ở cao độ sân `cot_san_m` (đọc từ pset `BimAgent_KhuDat` của `IfcSite`), sân lát trước nhà rộng bằng công trình (không tính tường hầm). Chỗ có IfcRamp thì cỏ và sân lát được khoét lỗ.
- Máy ảnh: hướng nhìn cố định, khoảng cách tìm nhị phân sao cho mọi đỉnh của công trình nằm gọn trong khung; căn giữa bằng dịch ống kính (shift), nên ảnh tầm mắt giữ các cạnh đứng thẳng.
- Nắng chiếu từ phía trước bên phải (`sun_azimuth` 300°, cao 38°): mặt tiền sáng, mặt bên trái trong bóng, có bóng đổ rõ.
- Tham số góc nhìn, nắng, độ phơi sáng có thể đổi qua `extra` của `runner.render()` (`azimuth`, `elevation`, `eye_azimuth`, `sun_azimuth`, `sun_elevation`, `exposure`, `fill`).
- Góc nhìn `ben_trong` (chỉ khi gọi `--views ben_trong`): máy ảnh trong IfcSpace có thể tích lớn nhất, đèn vùng sát mái không đổ bóng (`in_power`, `lens_in`, `shift_in`).

## 8. Bẫy đã gặp

- **Không gọi `bpy.ops.wm.read_factory_settings()` và không chạy Blender với `--factory-startup`.** Cả hai tắt Bonsai, và Blender xoá luôn các thư viện đi kèm Bonsai trong `.tools/.../extensions/.local`. Lần mở sau Blender tự cài lại, nhưng tiến trình đang chạy sẽ lỗi (`No geometry kernel registered`). Muốn cảnh trống thì tự xoá đối tượng.
- `ifcopenshell.api.unit.assign_unit()` không truyền gì thì mặc định là **milimét**. Dự án luôn gán mét tường minh.
- Tên vật liệu trong `ifcopenshell.geom`: `material.name` chỉ là kiểu `IfcSurfaceStyleShading-94`. Tên thật lấy từ `file.by_id(material.instance_id()).Name`.
- Profile đặt trên mặt phẳng XZ để khoét qua tường: trục đùn phải là (0, −1, 0) thì trục Y cục bộ mới hướng lên.
- ifcopenshell.draw 0.9.0.post1: `cells=True` văng lỗi (tắt, tự tô vùng cắt bằng shapely); `door_arcs` không vẽ gì với cửa của dự án (tự vẽ); không có `addDrawing` trong Python nên mặt cắt tự chọn phải đặt bằng IfcAnnotation `DRAWING`, và **nhiều camera trong một lượt làm mất cấu kiện**: cấu kiện nằm trước mặt phẳng của camera này cũng biến khỏi hình của camera kia. Mỗi camera một lượt.
- Mặt bằng của lõi vẽ không có mặt đất: móng lộ ra quanh nhà. Bỏ IfcFooting khi vẽ.
- google-genai: sai key trả **400** (`API_KEY_INVALID`), không phải 401/403. SDK mặc định không tự thử lại; thử lại do `ai/base.py` làm.
- google-genai: `HttpOptions.timeout` được gửi lên máy chủ thành header `X-Server-Timeout`; quá hạn thì Gemini trả **504** "Deadline expired". Bản thiết kế lớn (2 tầng ~20 phòng) viết mất hơn 3 phút, nên thời hạn mỗi lượt là 10 phút và quá giờ chỉ gọi lại 1 lần (gửi lại y nguyên thường lại quá giờ).
- Đếm phòng theo từ khoá trong tên: "WC phòng ngủ 1" chứa chữ "ngủ". Tiếng Việt đặt danh từ chính lên đầu nên máy chấm tính mỗi phòng cho từ khoá xuất hiện sớm nhất.
- Các bẫy của bản cũ: [docs/legacy-v1.md](docs/legacy-v1.md) mục 5.
