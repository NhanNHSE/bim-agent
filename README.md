# bim-agent

**Đang xây lại từ đầu** trên nhánh `rebuild` (từ 2026-12-03).

- Hệ thống cũ (chatbot QCVN + bộ sinh nhà phố) được giữ nguyên ở tag **`legacy-v1`** và trên nhánh `main` cho tới khi bản mới thay thế.
- Thiết kế bản mới (đã duyệt 2026-12-04): [docs/thiet-ke.md](docs/thiet-ke.md).
- Kiến thức chắt lọc từ bản cũ: [docs/legacy-v1.md](docs/legacy-v1.md).

## Cài công cụ

Blender 5.2.5 LTS + add-on Bonsai 0.9.0-post1 (ghim trong `tools.json`), cài vào `.tools/` trong dự án, không cài vào máy. Có kiểm SHA-256; chạy lại nhiều lần đều an toàn; log ở `.tools/setup.log`.

```bash
python scripts/setup_tools.py          # cài hoặc kiểm tra (Windows x64)
python scripts/setup_tools.py --check  # chỉ kiểm tra
```

Script này cũng tải 6 bộ ảnh vân vật liệu (CC0, ambientCG; ghim mã và SHA-256 trong `tools.json`) vào `.tools/textures/`.

Gỡ: xoá thư mục `.tools/`.

## Môi trường Python

`.venv` trong dự án (Python 3.11), thư viện ghim trong `pyproject.toml` và `requirements.lock`.

```bash
python scripts/setup_env.py           # tạo .venv và cài đúng requirements.lock (chạy lại an toàn)
python scripts/setup_env.py --check   # chỉ kiểm tra
python scripts/setup_env.py --relock  # sau khi sửa pyproject.toml: cài lại và ghi lại requirements.lock
```

Gỡ: xoá thư mục `.venv/`.

## Giao diện web (đợt 4)

Thư viện giao diện cài vào `web/node_modules` (ghim trong `web/package.json` + `web/package-lock.json`); Node ≥ 24 chỉ cần
để build. Chạy lại an toàn:

```bash
cd web && npm ci && npm run build     # cài đúng lockfile, kiểm kiểu TypeScript, build ra web/dist
python -m bim_agent web               # mở http://127.0.0.1:8765 (chỉ trên máy này; Ctrl+C để tắt)
```

Kiểm thử giao diện: `cd web && npm test` (logic) và `npm run e2e` (Playwright mở trang thật bằng Edge có sẵn trên
Windows, máy chủ riêng ở cổng 8766, dự án thử ở `out/e2e/`, ảnh chụp từng màn ở `web/e2e/anh/`). E2E dùng model giả
theo kịch bản `web/e2e/kich-ban.json` và render giả (chép ảnh `web/e2e/phoi-canh-mau.png`): không tốn lượt Gemini, không
chạy Blender (việc xuất vẫn chạy thật nhưng bỏ render). Luồng e2e đi: mô tả → agent làm → màn kết quả (3D, bấm chọn cấu
kiện, báo cáo, tải về) → bản vẽ (đổi tờ, phóng to, tải PDF/DXF) → khối lượng (sửa đơn giá, tổng đổi ngay, tải lại trang
vẫn giữ, về giá mẫu) → sửa bằng lời → hoàn tác → chế độ chuyên sâu (sửa thông số một cửa, bản nháp và kiểm tra nhanh,
xem dạng mã, kiểm tra đầy đủ và dựng lại thành phiên bản mới, so sánh, quay lại bản cũ, cài đặt agent). Muốn thử giao
diện bằng tay theo cách đó:

```bash
BIM_AI=gia:web/e2e/kich-ban.json BIM_RENDER=gia:web/e2e/phoi-canh-mau.png BIM_TU_XUAT=0 python -m bim_agent web --du-an out/thu
```

Biến môi trường của việc nặng: `BIM_AI=gia:<kịch bản.json>` (model giả), `BIM_RENDER=0` (bỏ render) hoặc
`BIM_RENDER=gia:<ảnh.png>` (render giả), `BIM_TU_XUAT=0` (không tự xuất hồ sơ khi agent xong).
Dự án của người dùng lưu ở `du-an/` (không lên git). Gỡ: xoá `web/node_modules/` và `web/dist/`.

## Key Gemini (đợt 3)

Agent gọi Gemini bằng key Google AI Studio, gói miễn phí (model mặc định `gemini-3.8-flash`).

```bash
cp .env.example .env                       # rồi dán key lấy ở https://aistudio.google.com/apikey vào GEMINI_API_KEY=
.venv/Scripts/python -m bim_agent ai-thu   # thử key, model, mạng (tốn 1 lượt gọi)
.venv/Scripts/python scripts/do_model.py   # model nào dùng được với key này (gọi công cụ, đọc ảnh; 2 lượt mỗi model)
```

- Đổi model: đặt `BIM_MODEL=<tên>` trong `.env` hoặc biến môi trường (biến môi trường thắng). Đợt chấm mặc định đặt tên
  theo model nên đổi model là sang đợt mới.
- Lỗi 402 "prepayment credits are depleted" khoá cả dự án Google của key, model nào cũng vậy (kể cả Gemma). Muốn chạy
  miễn phí thì tạo key ở một dự án **không gắn thanh toán** rồi thay `GEMINI_API_KEY`.

- `.env` nằm trong `.gitignore`; key không bao giờ được in ra log.
- Gói miễn phí giới hạn số lượt mỗi phút và mỗi ngày (xem số thật ở https://aistudio.google.com/rate-limit). Chương trình tự giãn nhịp
  theo `GEMINI_RPM` (mặc định 5 lượt/phút); hết lượt trong ngày thì dừng, lưu trạng thái, chạy tiếp sau khi lượt được cấp lại.
- Gói miễn phí: Google được dùng nội dung gửi lên để cải thiện sản phẩm. Chương trình chỉ gửi lời mô tả, bản thiết kế và ảnh xem trước.
- Test gọi Gemini thật bị bỏ qua mặc định; chạy riêng bằng `BIM_GOI_GEMINI=1 .venv/Scripts/python -m pytest -m gemini`.

## Dựng và render căn biệt thự mẫu (đợt 1)

```bash
.venv/Scripts/python -m bim_agent kiem designs/biet-thu-mau.json      # kiểm tra bản thiết kế
.venv/Scripts/python -m bim_agent dung designs/biet-thu-mau.json      # → out/biet-thu-mau/model.ifc
.venv/Scripts/python -m bim_agent render out/biet-thu-mau/model.ifc   # → render/*.png + model.glb
.venv/Scripts/python -m bim_agent render out/nha-xuong-mau/model.ifc --views ben_trong --no-gltf   # ảnh trong lòng nhà
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m pytest -m "not blender"   # không cần Blender (~1 phút, có chạy lõi vẽ bản vẽ)
.venv/Scripts/python -m pytest -m blender         # render thật (~15 s)
```

## Xuất trọn bộ (đợt 2)

Một lệnh làm hết: dựng IFC, đo khối lượng, kiểm tra theo bộ luật, ước tính chi phí, vẽ bản vẽ 2D, render ảnh, viết báo cáo. Kết quả vào `out/<ten>/`; chạy lại thì ghi đè, kết quả như cũ.

```bash
.venv/Scripts/python -m bim_agent xuat designs/biet-thu-mau.json             # trọn bộ, có render (vài phút)
.venv/Scripts/python -m bim_agent xuat designs/biet-thu-mau-loi.json --no-render   # bản cố tình sai, bỏ render
```

| File | Nội dung |
|---|---|
| `bao-cao.md` | Báo cáo đọc được: lỗi, chi phí, khối lượng chính, ảnh các tờ bản vẽ, phối cảnh |
| `model.ifc` | Mô hình IFC4, kèm bộ khối lượng `Qto_*BaseQuantities` |
| `kiem-tra.txt`, `kiem-tra.json` | Kết quả bộ luật, có nguồn điều khoản |
| `chi-phi.xlsx`, `chi-phi.csv` | Ước tính chi phí; Excel có công thức, sửa đơn giá ngay trong file được |
| `ban-ve.pdf`, `ban-ve.dxf`, `ban-ve/KT-xx.png` | Mặt bằng các tầng, 4 mặt đứng, 2 mặt cắt; A3, 1:100 |
| `render/*.png`, `model.glb` | Ảnh phối cảnh và mô hình 3D |
| `xuat.json` | Nhật ký máy đọc: số lỗi, tổng chi phí, danh sách tờ, thời gian từng bước |

Mã thoát 1 khi bản thiết kế còn lỗi (vẫn xuất đủ file để xem). Đơn giá: `bim_agent/cost/don_gia_tphcm_2026.json` (đơn giá tham khảo TP.HCM 2026, chưa thuế); muốn dùng bảng khác thì chép file, sửa cột `don_gia`, rồi chạy với `--don-gia <file>`. Hệ số hàm lượng thép và mở rộng hố móng: `bim_agent/quantities/he_so.json`.

## Ca kiểm thử "mô tả → mô hình"

[`eval/cases.toml`](eval/cases.toml) có 12 đoạn mô tả công trình đúng như người dùng sẽ gõ: nhà phố, nhà cấp 4, biệt thự, villa, chung cư, nhà xưởng, văn phòng, trường học, cầu, đường, chùa và một ca mô tả mâu thuẫn. Mỗi ca kèm điều kiện chấm file IFC sinh ra.

```bash
python scripts/check_cases.py             # kiểm tra file ca thử (tên lớp IFC kiểm theo đúng schema)
```

Bộ chấm agent (đợt 3) chạy agent trên các ca, đọc IFC sinh ra và so với `mong_doi` của từng ca:

```bash
.venv/Scripts/python -m bim_agent cham-ca                    # 12 ca × 3 lần, có render và chấm ảnh
.venv/Scripts/python -m bim_agent cham-ca --ca 02,03,12 --lan 1 --khong-render   # thử nhanh, ít lượt gọi
```

- Kết quả ở `eval/ket-qua/<đợt chấm>/bang-diem.md` (đọc) và `bang-diem.json` (máy đọc); `anh.md` cùng chỗ gom ảnh phối
  cảnh bản bàn giao của từng lần để duyệt bằng mắt (VS Code: Ctrl+Shift+V; chỉ có trên máy). Tên đợt chấm mặc định là tên model
  kèm dấu vân tay của lời dặn: đổi prompt hoặc model là sang đợt mới, giữ nguyên thì chạy lại là **làm tiếp**.
- Gói miễn phí hết lượt trong ngày thì lệnh dừng (mã thoát 3) và in lệnh chạy tiếp; hôm sau chạy lại đúng lệnh đó,
  lần nào đã xong thì bỏ qua. Lần chạy dở vì lỗi AI cũng được làm tiếp như vậy.
- Thư mục từng lần chạy (bản thiết kế, IFC, ảnh, nhật ký) chỉ để trên máy; bảng điểm được giữ trong git để so sánh.

## Code cũ

Xem code cũ mà không đổi nhánh:

```bash
git show legacy-v1:backend/src/design_core/layout.py      # một file
git worktree add ../bim-agent-legacy legacy-v1            # cả repo, ở thư mục riêng
```
