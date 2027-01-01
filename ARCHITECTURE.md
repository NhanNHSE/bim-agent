# Kiến trúc BIM Agent

> File này cho biết **mã nguồn nằm ở đâu và vì sao xếp như vậy**. Đọc xong là biết muốn sửa gì thì mở file nào.
> Cài đặt, chạy, kiểm thử: [docs/phat-trien.md](docs/phat-trien.md). Thiết kế sản phẩm và các quyết định:
> [docs/thiet-ke.md](docs/thiet-ke.md). Cách dựng chi tiết từng loại công trình, từng luật và các bẫy đã gặp:
> [docs/ghi-chu-ky-thuat.md](docs/ghi-chu-ky-thuat.md).

## 1. Nhìn từ trên xuống

```
lời mô tả ─► agent (AI + công cụ) ─► bản thiết kế (JSON) ─► mô hình IFC ─► bản vẽ, khối lượng, chi phí, ảnh render
                    ▲                                          │
                    └────────────── bộ luật báo lỗi ◄──────────┘
```

Mọi thứ xoay quanh **bản thiết kế**: một file JSON ghi khu đất, tầng, khối, phòng, cửa, mái… AI hay người dùng đều chỉ
sửa file này; mô hình 3D, bản vẽ, khối lượng, chi phí luôn được sinh lại từ nó.

## 2. Thư mục

```
backend/          Python: dựng nhà, kiểm luật, xuất hồ sơ, agent, máy chủ web
frontend/         giao diện React
designs/          bản thiết kế mẫu (JSON); *-mau-loi.json là căn cố tình sai để thử bộ luật
eval/             12 ca chấm "mô tả → mô hình" và bảng điểm
scripts/          cài môi trường, cài công cụ, sinh ảnh mốc và căn mẫu sai
tests/            test Python, chia thư mục giống backend/
docs/             tài liệu
.tools/ models/   Blender, ảnh vân, model AI chạy trên máy (tải bằng script, không lên git)
du-an/ out/       dự án của người dùng, file sinh ra khi chạy lệnh tay (không lên git)
```

### backend/

Các thư mục xếp theo thứ tự dữ liệu chảy qua. Thư mục có nhiều file thì dòng `"""…"""` đầu `__init__.py` ghi nên đọc từ đâu.

```
cli.py                các lệnh `python -m backend <lệnh>`
paths.py              đường dẫn các thư mục dữ liệu, khai ở một chỗ
number_format.py      viết số kiểu Việt Nam

design/               bản thiết kế: khuôn mẫu (schema), đọc file (loader), kiểm nhất quán (consistency),
                      câu hỏi hình học 2D (queries), tầng điển hình (typical), từng nhà đứng riêng (houses), phát hiện khi
                      kiểm (findings)
building/             bản thiết kế → mô hình → file IFC
  assembly/             lắp từng phần: tường, cửa, sàn, mái, lan can, thang… (bắt đầu từ assembler.py: `run`)
  library/              hình cửa, cột, lan can, cầu thang; bảng vật liệu; gói phong cách (styles/*.json)
  geometry/             toán hình học thuần: lưới, mặt bằng, mái cong
  frame.py              khung bê tông, khung gỗ tự sinh; steel_shapes.py: tiết diện thép, mái tôn
  door_swing.py         chỗ cánh cửa quét qua; overhead.py: khoảng trống trên đầu, đo trên khối 3D
  stairwell.py          buồng thang từng tầng: chỗ đứng được, cửa nào vướng bậc (phần dựng và bộ luật dùng chung)
  model.py              mô hình trung gian (dữ liệu thuần); ifc_writer.py: nơi duy nhất ghi file IFC
rules/                bộ luật: công năng, quy chuẩn, buồng thang, thoát nạn, PCCC, khoảng cách giữa các nhà, kết cấu, trường học,
                      chung cư, nhà xưởng;
                      coverage.py: đã kiểm gì và chưa kiểm gì; sources.json: điều khoản trích dẫn
outputs/              mọi thứ xuất ra từ mô hình
  drawings/             bản vẽ 2D (bắt đầu từ drawing_set.py)
  quantities/  cost/    đo khối lượng; bảng đơn giá, ước tính, ghi Excel
  render/               views.py: mỗi công trình có những góc ảnh nào; runner.py gọi Blender; blender/ là phần chạy
                        bên trong Blender
  export.py             xuất trọn bộ; report.py: báo cáo bao-cao.md
ai/                   gọi model: Gemini, model trên máy, model giả để test (không biết gì về nhà cửa)
agent/                agent thiết kế: vòng lặp (loop), công cụ (tools), lời dặn (prompts), tự chấm ảnh (image_review)
benchmark/            chấm agent trên các ca ở eval/
server/               máy chủ web trên máy
  app.py  routes/       đường dẫn API, mỗi file một nhóm
  projects.py           dự án và trạng thái; job_queue.py, job_worker.py: việc nặng chạy lần lượt ở tiến trình con
  results, costs, glb   dữ liệu màn kết quả, màn chi phí, hình 3D cho trình duyệt
  cost_edits            người dùng sửa đơn giá, thêm hạng mục ngoài mô hình (cổng, tường rào…)
  draft, editor_form…   màn chuyên sâu: bản nháp, ô nhập, so sánh phiên bản, lịch sử
```

### frontend/src/

```
App.tsx  router.tsx   khung ứng dụng, đổi trang
api.ts                mọi lời gọi máy chủ
hooks/                theo dõi dự án trực tiếp, gửi lệnh cho dự án
screens/              mỗi màn một thư mục: start (bắt đầu), working (đang làm), result (kết quả), documents (bản vẽ,
                      chi phí), editor (chuyên sâu); QuestionScreen là màn hỏi lại
lib/design/           phép tính trên bản thiết kế, không vẽ gì: kéo tường ngăn (innerWalls), tường ngoài (outerWalls),
                      cửa (doorDrag), cột (columns); dời khối (moveBlock), thêm khối (addBlock), nhà phụ (outbuildings), nhân bản
                      (copyBlock), hầm và dốc xe (basement), cầu trục (cranes), phòng, cửa, tầng…
lib/project/          kiểu dữ liệu dự án, chọn màn theo trạng thái, câu chữ
lib/viewer3d.ts       trình xem 3D (three.js)
styles/               mỗi màn một file; màu và cỡ chữ chung ở base.css
```

`frontend/e2e/` là test bấm thật trên trình duyệt. `npm run build` ghi ra `frontend/dist`, máy chủ Python phục vụ luôn.

## 3. Muốn sửa gì thì mở file nào

| Muốn | Mở |
|---|---|
| Thêm một trường vào bản thiết kế | `backend/design/schema.py`, rồi nhãn ô nhập ở `backend/server/editor_form.py` |
| Đổi cách dựng tường, mái, thang, lan can… | file cùng tên trong `backend/building/assembly/` |
| Đổi hình dáng cửa, cột, lan can, cầu thang | `backend/building/library/*_shapes.py` |
| Thêm vật liệu, gói phong cách | `backend/building/library/materials.json`, `library/styles/*.json` |
| Thêm hay sửa một luật kiểm tra | file theo nhóm trong `backend/rules/`, rồi khai ở `rules/coverage.py` (quên thì test đỏ) |
| Sửa đơn giá mẫu, hệ số thép | `backend/outputs/cost/prices_tphcm_2026.json`, `outputs/quantities/coefficients.json` |
| Thêm hạng mục khối lượng | `backend/outputs/quantities/boq.py` |
| Đổi gợi ý hạng mục ngoài mô hình (cổng, tường rào…) | `backend/outputs/cost/suggestions.py` |
| Thêm tờ bản vẽ, đổi cách ghi chú | `backend/outputs/drawings/drawing_set.py`, `plan_view.py`, `elevation_view.py`, `roof_view.py` |
| Đổi tờ chi tiết thang | `backend/outputs/drawings/stair_sheets.py` (chọn hình), `stair_plan.py`, `stair_section.py` |
| Đổi cách chia bậc, chiếu nghỉ, lan can thang | `backend/building/library/u_stair.py`, `building/assembly/stairs.py` |
| Đổi cách chọn đầu đặt chân thang, bên đặt vế lên | `backend/building/assembly/stair_planning.py` |
| Đổi góc máy, ánh sáng, cây cối của ảnh render | `backend/outputs/render/blender/cameras.py`, `landscape.py` |
| Thêm một góc ảnh, đổi tên góc | `backend/outputs/render/views.py`, góc máy ở `render/blender/viewpoints.py` |
| Đổi ảnh cắt ngang (độ cao cắt, màu mặt cắt, tên phòng) | `backend/outputs/render/blender/cutaway.py`, `labels.py` |
| Đổi lời dặn hay công cụ của AI | `backend/agent/prompts.py`, `backend/agent/tools.py` |
| Thêm nhà cung cấp model AI | một file mới trong `backend/ai/`, chọn ở `ai/__init__.py` |
| Thêm đường dẫn API | `backend/server/routes/`, phần xử lý để ở file cạnh nó trong `server/` |
| Sửa một màn hình | thư mục của màn đó trong `frontend/src/screens/`, kiểu dáng ở `frontend/src/styles/` |
| Thêm nút việc ở màn chuyên sâu | `frontend/src/lib/design/actions.ts` |
| Đổi chỗ đặt, cỡ của khối mới | `frontend/src/lib/design/addBlock.ts`; cửa bị che thì `coveredDoors.ts` |
| Đổi cách chia hàng cột khung | `backend/building/frame.py` (`bay_lines`) và bản giống hệt ở `frontend/src/lib/design/columnLines.ts` |
| Đổi thứ dời cùng khối, chỗ dời được | `frontend/src/lib/design/moveUnit.ts` (gom), `moveRange.ts` (giới hạn), `moveBlock.ts` (thao tác, trổ lại cửa) |
| Đổi khoảng cách chống cháy giữa các nhà | luật: `backend/rules/house_spacing.py`, `fire_facades.py`; chỗ máy gợi ý: `frontend/src/lib/design/fireSpacing.ts` (sửa cả hai) |
| Đổi cỡ, cửa, mái của nhà bảo vệ, nhà xe | `frontend/src/lib/design/outbuildings.ts`; chỗ đặt ở `outbuildingSpots.ts`, lối xe ở `driveways.ts` |
| Đổi cách chép khối, chép cả nhà | `frontend/src/lib/design/copyPlacement.ts` (đặt ở đâu), `placement.ts` (dời hay soi gương), `copyParts.ts` (chép gì) |
| Đổi giới hạn khi kéo tường ngăn, tường ngoài | `frontend/src/lib/design/walls.ts` (chung), `outerWallLimits.ts` (tường ngoài) |
| Đổi thứ gì đi theo khi kéo tường ngoài (mái, ban công, bậc, cột) | `frontend/src/lib/design/followers.ts` |
| Đổi chỗ đặt được cửa, cột khi kéo | `frontend/src/lib/design/doorDrag.ts`, `columns.ts` |
| Thêm một thứ kéo được trên mặt bằng | `frontend/src/screens/editor/dragTargets.ts` |

## 4. Quy ước đặt tên

- **Code viết tiếng Anh:** tên file, hàm, lớp, hằng số, prop, state.
- **Dữ liệu nghiệp vụ viết tiếng Việt không dấu:** khoá JSON của bản thiết kế và API, lớp và trường pydantic tương ứng, tên
  vật liệu, id cấu kiện, lệnh dòng lệnh (`tang`, `phong`, `rong_m`, `Khoi`, `xuat`). Người dùng thấy chúng ở chế độ
  chuyên sâu và AI đọc chúng trong lời dặn. Kiểu TypeScript phản chiếu dữ liệu máy chủ giữ đúng tên đó (`Phong`, `Cua`),
  và biến chứa một phần dữ liệu mang luôn tên trường của nó.
- **Tên lớp CSS và chữ hiện cho người dùng:** tiếng Việt.
- **Chú thích:** tiếng Việt, nói vì sao hoặc điều không thấy được từ code. "Quyết định N" trỏ tới bảng ở
  [docs/thiet-ke.md](docs/thiet-ke.md).
- Dòng dài tối đa 120 ký tự, cả Python lẫn TypeScript.

## 5. Ranh giới giữa các phần

```
design  ◄─  building  ◄─  rules, outputs  ◄─  agent  ◄─  benchmark, server
                                               ai  ◄─┘
```

Mũi tên trỏ về phần được dùng. Không đi ngược chiều.

- `design` không biết gì về hình học 3D hay IFC. `building/geometry` là toán thuần, không biết gì về bản thiết kế.
- `building` là nơi duy nhất dựng mô hình và ghi IFC. Nhờ mô hình trung gian chỉ gồm dữ liệu, phần lớn được test mà không
  cần ghi file.
- `rules` và `outputs` chỉ đọc (bản thiết kế, mô hình, file IFC). Ngoại lệ duy nhất: `quantities.write_qto` ghi thêm bộ
  khối lượng vào file IFC.
- `outputs/render/blender/` chạy **bên trong Blender**, không import gì từ `backend`, chỉ đọc file IFC và bảng vật liệu.
- `ai` chỉ có tin nhắn, lời gọi công cụ, ảnh, JSON. `agent` gọi AI qua giao diện `Model`, nên test chạy bằng model giả,
  không tốn lượt Gemini.
- AI không tự quyết là đạt: công cụ `hoan_tat` do code kiểm. AI chỉ sửa bản thiết kế qua công cụ, mỗi lần sửa là một phiên
  bản mới, không ghi đè.
- Phần ghi chú và dàn trang bản vẽ (`elements`, `plan_view`, `elevation_view`, `sheet`) không biết định dạng file;
  `pdf.py` và `dxf.py` vẽ lại cùng các phần tử đó.

## 6. Luồng dữ liệu

### Dựng và xuất hồ sơ (không cần AI)

```
designs/biet-thu-mau.json
   │  design.loader.load(): kiểm khuôn mẫu + kiểm nhất quán (id, tham chiếu, phòng nằm trong khối…)
   ▼
BanThietKe (ý đồ: tầng, khối, phòng, cửa, mái, phong cách…)
   │  building.assembly: suy ra tường từ ranh giới phòng, sàn từ khối, lỗ mở, cấu kiện từ thư viện
   ▼
Model (danh sách cấu kiện + hình học, thuần dữ liệu)
   │  building.ifc_writer.write(): IFC4, đơn vị mét, GUID tất định
   ▼
model.ifc ─► đo khối lượng ─► Qto ghi vào model.ifc
   │            └─► bảng hạng mục ─► × đơn giá ─► chi-phi.xlsx, chi-phi.csv
   ├─► bộ luật (bản thiết kế + mô hình + IFC) ─► kiem-tra.txt, kiem-tra.json
   ├─► ifcopenshell.draw ─► nét theo mét ─► ghi chú, dàn trang ─► ban-ve.pdf, ban-ve.dxf, ban-ve/*.png
   └─► Blender ─► render/*.png, model.glb
                                    tất cả ─► bao-cao.md, xuat.json
```

```bash
.venv/Scripts/python -m backend xuat designs/biet-thu-mau.json [--no-render] [--don-gia file.json]
```

`dung` chỉ dựng IFC, `render` chỉ chụp ảnh từ IFC có sẵn: render hỏng thì chạy lại riêng render.

### Agent

```
lời mô tả ─► vòng lặp (loop.py) ─► AI (lời dặn + lịch sử + khai báo 8 công cụ)
                 ▲                       │ gọi công cụ
                 │                       ▼
                 └── kết quả công cụ ◄── tools.py: ghi_yeu_cau, viet_thiet_ke / sua_thiet_ke (lưu vNNN.json),
                                          dung_va_kiem_tra (IFC + bộ luật), render_va_cham (Blender + chấm ảnh),
                                          xem_thiet_ke, hoi_lai, hoan_tat (code kiểm đạt)
```

Phiên làm việc nằm trọn trong một thư mục trên đĩa (lời mô tả, từng bản thiết kế, IFC, ảnh, nhật ký, `state.json`), nên
dừng lúc nào cũng chạy tiếp được.

### Giao diện

```
trình duyệt ─► API (server/routes) ─► thư mục dự án du-an/<mã>/ (một phiên agent + thông tin dự án)
     ▲                                    │ việc nặng: job_queue ─► job_worker (tiến trình con, mỗi lúc một việc)
     └────── Server-Sent Events ◄─────────┘ file đổi thì đẩy ảnh chụp trạng thái mới
```

Mỗi thẻ kết quả là một đường dẫn: `/du-an/<mã>/{anh,ban-ve,khoi-luong,bao-cao}`, chế độ chuyên sâu là
`/du-an/<mã>/chuyen-sau?chon=<id>`. Màn chuyên sâu sửa bằng đúng các thao tác của công cụ `sua_thiet_ke`: giao diện tính
lô thao tác, máy chủ áp vào bản nháp `nhap.json` và kiểm nhanh, không dựng IFC.

## 7. Quy ước hình học

- Đơn vị **mét** ở mọi nơi: bản thiết kế, mô hình trung gian, IFC (`IfcSIUnit` LENGTHUNIT không tiền tố).
- Trục: **x** dọc mặt tiền (trái → phải khi đứng ngoài đường nhìn vào), **y** từ mép đất giáp đường vào trong, **z** hướng lên.
- Cao độ ±0.00 là mặt sàn tầng 1. Sân nằm ở `khu_dat.cot_san_m` (thường âm).
- Cạnh của phòng: `truoc` (phía đường, y nhỏ), `sau`, `trai` (x nhỏ), `phai`.
- Phòng của một tầng lát kín mặt bằng tầng đó, đo tới **mặt ngoài** tường bao. Tường bao nằm phía trong đường bao. Tường
  ngăn nằm giữa ranh giới hai phòng.
- Góc tường bao được vát chéo (mỗi tường là một hình thang trên mặt bằng), nên không có khối chồng lên nhau ở góc. Đầu
  tường giáp đoạn không tường của phòng hở thì cắt vuông.

## 8. Dựng tất định

- GUID của mỗi cấu kiện = băm (tên bản thiết kế + id cấu kiện), không ngẫu nhiên.
- Header IFC có dấu thời gian cố định. Thứ tự tạo thực thể chỉ phụ thuộc vào bản thiết kế.
- Test: dựng hai lần, so từng byte.

## 9. Công nghệ (phiên bản ghim)

| Phần | Công nghệ | Ghim ở | Ghi chú |
|---|---|---|---|
| Ngôn ngữ lõi | Python 3.11 | `pyproject.toml` | `.venv` trong dự án, cài bằng `python scripts/setup_env.py` |
| Khuôn mẫu bản thiết kế | pydantic 2.14.4 | `requirements.lock` | Khuôn này cũng là JSON Schema gửi cho AI |
| Ghi, đọc IFC | ifcopenshell 0.9.0.post1 | `requirements.lock` | Đúng bản Bonsai đang dùng, nên cả dự án chỉ có một phiên bản |
| Render, glTF | Blender 5.2.5 LTS + Bonsai 0.9.0-post1 | `tools.json` | Cài vào `.tools/` bằng `python scripts/setup_tools.py` |
| Hình học 2D | shapely 2.2.0, numpy 2.4.6 | `requirements.lock` | |
| Bản vẽ | ifcopenshell.draw, matplotlib 3.11.2 (PDF, PNG), ezdxf 1.4.5 (DXF) | `requirements.lock` | Không cần Blender |
| Bảng chi phí | openpyxl 3.1.5 | `requirements.lock` | Excel có công thức |
| Vật liệu có vân | Ảnh PBR CC0 (ambientCG) | `tools.json` | Tải vào `.tools/textures/`, có kiểm SHA-256 |
| AI | google-genai 3.7.0, model `gemini-3.8-flash`, gói miễn phí | `requirements.lock`, `backend/ai/config.py` | Key trong `.env`; đổi model bằng `BIM_MODEL` |
| Máy chủ web | FastAPI 0.166.0, uvicorn 0.56.0 | `requirements.lock` | Chỉ nghe ở 127.0.0.1 (quyết định 26) |
| Giao diện | React 19.3.1, TypeScript 7.0.2, Vite 8.4.2, three.js 0.187.0, font Be Vietnam Pro | `frontend/package.json` + `package-lock.json` | Node ≥ 24 chỉ để build |
| Test, lint | pytest 9.2.0, ruff 0.17.6, httpx 0.29.0; vitest 5.1.2, Playwright 1.65.2 (Edge có sẵn) | như trên | |
