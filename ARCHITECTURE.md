# Kiến trúc bim-agent (bản xây lại)

> Thiết kế sản phẩm đã duyệt: [docs/thiet-ke.md](docs/thiet-ke.md). File này ghi **cách dựng** phần mềm: công nghệ, thư mục, ranh giới giữa các phần, luồng dữ liệu. Cập nhật mỗi khi đổi một trong các mục đó.
> Trạng thái: đợt 1 (dựng cho đẹp, chưa dùng AI). Các phần của đợt sau ghi "(đợt N)".

## 1. Công nghệ (phiên bản ghim)

| Phần | Công nghệ | Ghim ở | Ghi chú |
|---|---|---|---|
| Ngôn ngữ lõi | Python 3.11 | `pyproject.toml` | `.venv` trong dự án, cài bằng `python scripts/setup_env.py` |
| Khuôn mẫu bản thiết kế | pydantic 2.14.4 | `requirements.lock` | Đợt 3 dùng chính khuôn này làm JSON Schema cho Gemini |
| Ghi/đọc IFC | ifcopenshell 0.9.0.post1 | `requirements.lock` | Đúng bản Bonsai đang dùng, nên cả dự án chỉ có một phiên bản |
| Render, glTF, bản vẽ (đợt 2) | Blender 5.2.5 LTS + Bonsai 0.9.0-post1 | `tools.json` | Cài vào `.tools/` bằng `python scripts/setup_tools.py`; chạy ngầm, mỗi việc một tiến trình |
| Test, lint | pytest 9.2.0, ruff 0.17.6 | `requirements.lock` | |
| Vật liệu có vân | Ảnh PBR CC0 (ambientCG) | `tools.json` | Tải vào `.tools/textures/`, có kiểm SHA-256 |
| Web, hàng đợi, AI | (đợt 3–4) | | Chọn khi tới đợt đó |

## 2. Thư mục

```
bim_agent/
  design/      bản thiết kế: khuôn mẫu (schema.py), đọc file, kiểm tra tính nhất quán
  geometry/    hình học thuần Python: ghép hình chữ nhật, suy ra tường, mái chóp, quét profile, tiện tròn
  library/     thư viện cấu kiện (cửa vòm, cột tròn, lan can con tiện, phào chỉ, cầu thang…),
               gói phong cách (styles/*.json), bảng vật liệu (materials.json)
  build/       bản thiết kế → mô hình trung gian (model.py) → file IFC (ifc_writer.py)
  render/      chạy Blender: runner.py (trong .venv) gọi scene.py (chạy bên trong Blender)
  __main__.py  dòng lệnh: python -m bim_agent ...
designs/       bản thiết kế viết tay (JSON), vd biet-thu-mau.json
tests/         test nhanh (không cần Blender) và test đánh dấu `blender` (chậm)
scripts/       cài môi trường, công cụ; kiểm tra ca thử
eval/          12 ca "mô tả → mô hình" (đợt 3 chạy agent trên đó)
out/           kết quả sinh ra (gitignored)
```

Quy ước đặt tên: **dữ liệu nghiệp vụ** (khoá JSON của bản thiết kế, tên lớp pydantic tương ứng, tên vật liệu) viết tiếng Việt không dấu, như `tang`, `phong`, `cua`, `rong_m`, vì người dùng sẽ thấy chúng ở chế độ chuyên sâu. **Code** (module, hàm, biến) viết tiếng Anh.

## 3. Ranh giới giữa các phần

```
design  ←  geometry  ←  library  ←  build  ←  render
(chỉ dữ liệu)  (chỉ toán)    (cấu kiện)   (lắp ráp, ghi IFC)  (Blender)
```

- `design` không biết gì về hình học hay IFC.
- `geometry` là toán thuần (đa giác, lưới tam giác); không import ifcopenshell, không import pydantic.
- `library` dùng `geometry` để sinh hình học cấu kiện từ thông số; không ghi IFC.
- `build` là nơi duy nhất ghi IFC. Mô hình trung gian (`build/model.py`) chỉ gồm dữ liệu thuần: cấu kiện, lớp IFC, vị trí, các khối hình học (đùn profile, lưới, bản sao). Nhờ vậy phần lớn được test mà không cần ghi file.
- `render/scene.py` chạy **bên trong Blender** và chỉ đọc file IFC. Nó không import gì từ `bim_agent`, trừ bảng vật liệu dạng JSON.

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

## 5. Quy ước hình học

- Đơn vị **mét** ở mọi nơi: bản thiết kế, mô hình trung gian, IFC (`IfcSIUnit` LENGTHUNIT không tiền tố).
- Trục: **x** dọc mặt tiền (trái → phải khi đứng ngoài đường nhìn vào), **y** từ mép đất giáp đường vào trong, **z** hướng lên.
- Cao độ ±0.00 là mặt sàn tầng 1. Sân nằm ở `khu_dat.cot_san_m` (thường âm).
- Cạnh của phòng: `truoc` (phía đường, y nhỏ), `sau`, `trai` (x nhỏ), `phai`.
- Phòng của một tầng lát kín mặt bằng tầng đó, đo tới **mặt ngoài** tường bao. Tường bao nằm phía trong đường bao. Tường ngăn nằm giữa ranh giới hai phòng.
- Góc tường bao được vát chéo (mỗi tường là một hình thang trên mặt bằng), nên không có khối chồng lên nhau ở góc.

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
- Nền cỏ rộng 3 km (che hết phần trời dưới đường chân trời) ở cao độ sân `cot_san_m` (đọc từ pset `BimAgent_KhuDat` của `IfcSite`), sân lát trước nhà rộng bằng công trình.
- Máy ảnh: hướng nhìn cố định, khoảng cách tìm nhị phân sao cho mọi đỉnh của công trình nằm gọn trong khung; căn giữa bằng dịch ống kính (shift), nên ảnh tầm mắt giữ các cạnh đứng thẳng.
- Nắng chiếu từ phía trước bên phải (`sun_azimuth` 300°, cao 38°): mặt tiền sáng, mặt bên trái trong bóng, có bóng đổ rõ.
- Tham số góc nhìn, nắng, độ phơi sáng có thể đổi qua `extra` của `runner.render()` (`azimuth`, `elevation`, `eye_azimuth`, `sun_azimuth`, `sun_elevation`, `exposure`, `fill`).

## 8. Bẫy đã gặp

- **Không gọi `bpy.ops.wm.read_factory_settings()` và không chạy Blender với `--factory-startup`.** Cả hai tắt Bonsai, và Blender xoá luôn các thư viện đi kèm Bonsai trong `.tools/.../extensions/.local`. Lần mở sau Blender tự cài lại, nhưng tiến trình đang chạy sẽ lỗi (`No geometry kernel registered`). Muốn cảnh trống thì tự xoá đối tượng.
- `ifcopenshell.api.unit.assign_unit()` không truyền gì thì mặc định là **milimét**. Dự án luôn gán mét tường minh.
- Tên vật liệu trong `ifcopenshell.geom`: `material.name` chỉ là kiểu `IfcSurfaceStyleShading-94`. Tên thật lấy từ `file.by_id(material.instance_id()).Name`.
- Profile đặt trên mặt phẳng XZ để khoét qua tường: trục đùn phải là (0, −1, 0) thì trục Y cục bộ mới hướng lên.
- Các bẫy của bản cũ: [docs/legacy-v1.md](docs/legacy-v1.md) mục 5.
