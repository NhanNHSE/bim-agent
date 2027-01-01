# Hướng dẫn cho người phát triển

> Chi tiết cài đặt, biến môi trường, kiểm thử và bộ chấm. Giới thiệu chung và cách chạy nhanh: [README](../README.md).
> Kiến trúc: [ARCHITECTURE.md](../ARCHITECTURE.md). Thiết kế sản phẩm và các quyết định: [thiet-ke.md](thiet-ke.md).

Mọi lệnh chạy từ thư mục gốc của dự án. Đường dẫn `.venv/Scripts/python` là trên Windows (Linux/macOS: `.venv/bin/python`).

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

## Giao diện web

Thư viện giao diện cài vào `frontend/node_modules` (ghim trong `frontend/package.json` + `frontend/package-lock.json`); Node ≥ 24 chỉ cần
để build. Chạy lại an toàn:

```bash
cd frontend && npm ci && npm run build     # cài đúng lockfile, kiểm kiểu TypeScript, build ra frontend/dist
python -m backend web               # mở http://127.0.0.1:8765 (chỉ trên máy này; Ctrl+C để tắt)
```

Kiểm thử giao diện: `cd frontend && npm test` (logic) và `npm run e2e` (Playwright mở trang thật bằng Edge có sẵn trên
Windows, mỗi file test một máy chủ riêng ở cổng 8766–8769 và chạy song song, dự án thử ở `out/e2e/`, ảnh chụp từng màn ở `frontend/e2e/screenshots/`). E2E dùng model giả
theo kịch bản `frontend/e2e/fake-agent.json` và render giả (chép ảnh `frontend/e2e/fake-render.png`): không tốn lượt Gemini, không
chạy Blender (việc xuất vẫn chạy thật nhưng bỏ render). Luồng e2e đi: mô tả → agent làm → màn kết quả (3D, bấm chọn cấu
kiện, báo cáo, tải về) → bản vẽ (đổi tờ, phóng to, tải PDF/DXF) → khối lượng (sửa đơn giá, tổng đổi ngay, tải lại trang
vẫn giữ, về giá mẫu; thêm, sửa, xoá hạng mục tự thêm) → sửa bằng lời → hoàn tác → chế độ chuyên sâu (sửa thông số một cửa, bản nháp và kiểm tra nhanh,
xem dạng mã, kiểm tra đầy đủ và dựng lại thành phiên bản mới, so sánh, quay lại bản cũ, cài đặt agent). `plan-drag.spec.ts` kéo tường ngăn, tường ngoài, cửa, cột trên mặt bằng. Muốn thử giao
diện bằng tay theo cách đó:

```bash
BIM_AI=gia:frontend/e2e/fake-agent.json BIM_RENDER=gia:frontend/e2e/fake-render.png BIM_TU_XUAT=0 python -m backend web --du-an out/thu
```

Biến môi trường của việc nặng: `BIM_AI=gia:<kịch bản.json>` (model giả), `BIM_RENDER=0` (bỏ render) hoặc
`BIM_RENDER=gia:<ảnh.png>` (render giả), `BIM_TU_XUAT=0` (không tự xuất hồ sơ khi agent xong).
Dự án của người dùng lưu ở `du-an/` (không lên git). Gỡ: xoá `frontend/node_modules/` và `frontend/dist/`.

## Key Gemini

Agent gọi Gemini bằng key Google AI Studio, gói miễn phí (model mặc định `gemini-3.8-flash`).

```bash
cp .env.example .env                       # rồi dán key lấy ở https://aistudio.google.com/apikey vào GEMINI_API_KEY=
.venv/Scripts/python -m backend ai-thu   # thử key, model, mạng (tốn 1 lượt gọi)
.venv/Scripts/python scripts/measure_model.py   # model nào dùng được với key này (gọi công cụ, đọc ảnh; 2 lượt mỗi model)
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

## Model chạy trên máy (thử nghiệm, 2026-12-12)

Thay Gemini bằng model chạy local qua llama.cpp: không giới hạn lượt, không gửi dữ liệu ra ngoài, nhưng chậm hơn và
(model nhỏ) dễ sai hơn. Phiên bản ghim trong `tools.json`: llama.cpp v1.1.1 (b12977, bản Vulkan) vào `.tools/`,
Qwen3.5-9B Q4_K_M + phần nhìn ảnh mmproj-F16 (unsloth/Qwen3.5-9B-GGUF, Apache-2.0, ~6,6 GB) vào `models/` (gitignored).

```bash
.venv/Scripts/python scripts/setup_tools.py --ai-local            # tải, kiểm SHA-256; chạy lại an toàn, tải tiếp khi bị ngắt
BIM_MODEL=qwen3.5-9b .venv/Scripts/python -m backend ai-thu     # thử: tự bật llama-server, trả lời một câu
BIM_MODEL=qwen3.5-9b .venv/Scripts/python -m backend cham-ca --ca 02,03 --lan 1   # so với Gemini trên bộ chấm
```

- `BIM_MODEL` trùng tên một model trong mục `models` của `tools.json` thì chạy local; còn lại là Gemini.
- llama-server tự bật ở lượt gọi đầu (cổng `BIM_LOCAL_PORT`, mặc định 8090) và tắt khi chương trình thoát; nhật ký ở
  `out/llama-server.log`. Ngữ cảnh `BIM_LOCAL_CTX` (mặc định 65536 token); llama.cpp tự chia lớp model lên card cho vừa.
- Thông số chạy của từng model nằm trong `tools.json` (giải thích ở khoá `_chay`): lấy mẫu theo trang model (Qwen:
  presence_penalty 1.5 để chống lặp chữ), giới hạn suy nghĩ `reasoning_budget`, giới hạn cả câu trả lời `max_tokens`,
  bộ nhớ đệm KV `kv_cache` (q8_0: card 8 GB không bị tràn ở ngữ cảnh 65k). Câu trả lời rỗng hoặc bị cắt thì tự gọi lại
  kèm câu nhắc.
- Kết quả đo (2026-12-12, đợt `qwen3.5-9b-nang-cap`): Qwen3.5-9B chưa đạt ca nào. Ca 02 đạt 0/18 tiêu chí, ca 03 đạt
  0/26, so với Gemini 17/18 và 24/26: model không xếp nổi phòng vào khối nhà. Phần chạy thì ổn: không lượt nào rỗng
  hay bị cắt, viết 20–27 token/giây trên RTX 5060 8 GB. Vì vậy vẫn giữ Gemini làm mặc định (quyết định 68, 69).
- Qwen4-35B-A3B (2026-12-17, đợt `qwen4-35b-a3b-365755`; UD-Q4_K_M 35 GB, phần lớn chuyên gia nằm trong RAM, card dùng
  5–7 GB): khá hơn hẳn Qwen3.5-9B nhưng vẫn chưa đạt ca nào. Ca 02 đạt 17/18 tiêu chí (bằng Gemini) nhưng mất 20 phút
  so với 7,6 phút. Ca 03 đạt 0/26: 8 vòng, 49 lượt gọi, 107 phút; 7 lần xuống còn 1 lỗi quy chuẩn rồi lại viết lại cả
  bản và lỗi tăng lên, hết vòng mà không có bản nào sạch lỗi để dựng. Ca 03 cần `BIM_LOCAL_CTX=131072` (ở 65536
  cuộc trò chuyện tràn ngữ cảnh sau 19 lượt gọi). Vẫn giữ Gemini làm mặc định.

  ```bash
  BIM_MODEL=qwen4-35b-a3b BIM_LOCAL_CTX=131072 .venv/Scripts/python -m backend cham-ca --ca 02,03 --lan 1
  ```
- Gỡ: xoá `models/` và `.tools/llama-*`.

## Dựng và render căn biệt thự mẫu

```bash
.venv/Scripts/python -m backend kiem designs/biet-thu-mau.json      # kiểm tra bản thiết kế
.venv/Scripts/python -m backend dung designs/biet-thu-mau.json      # → out/biet-thu-mau/model.ifc
.venv/Scripts/python -m backend render out/biet-thu-mau/model.ifc   # → render/*.png + model.glb
.venv/Scripts/python -m backend render out/nha-xuong-mau/model.ifc --views ben_trong --no-gltf   # ảnh trong lòng nhà
.venv/Scripts/python -m backend render out/biet-thu-mau/model.ifc --views cat_1 cat_2 --corner sau_phai --no-gltf   # cắt ngang tầng 1, 2, nhìn từ phía sau bên phải
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m pytest -m "not blender"   # không cần Blender (~1 phút, có chạy lõi vẽ bản vẽ)
.venv/Scripts/python -m pytest -m blender         # render thật (~15 s)
```

## Xuất trọn bộ

Một lệnh làm hết: dựng IFC, đo khối lượng, kiểm tra theo bộ luật, ước tính chi phí, vẽ bản vẽ 2D, render ảnh, viết báo cáo. Kết quả vào `out/<ten>/`; chạy lại thì ghi đè, kết quả như cũ.

```bash
.venv/Scripts/python -m backend xuat designs/biet-thu-mau.json             # trọn bộ, có render (vài phút)
.venv/Scripts/python -m backend xuat designs/biet-thu-mau-loi.json --no-render   # bản cố tình sai, bỏ render
```

Mỗi loại công trình khác có một căn cố tình sai `designs/<loai>-mau-loi.json`, sinh từ căn mẫu đã duyệt. Sửa căn mẫu
thì sinh lại (test `tests/rules/test_faulty_designs.py` đỏ nếu quên):

```bash
.venv/Scripts/python scripts/make_faulty_designs.py          # sinh lại cả 5 căn sai
.venv/Scripts/python scripts/make_faulty_designs.py --kiem   # chỉ kiểm file còn khớp, không ghi
.venv/Scripts/python -m backend kiem designs/chung-cu-mau-loi.json   # xem các lỗi bộ luật bắt được
```

| File | Nội dung |
|---|---|
| `bao-cao.md` | Báo cáo đọc được: lỗi, chi phí, khối lượng chính, ảnh các tờ bản vẽ, phối cảnh |
| `model.ifc` | Mô hình IFC4, kèm bộ khối lượng `Qto_*BaseQuantities` |
| `kiem-tra.txt`, `kiem-tra.json` | Kết quả bộ luật, có nguồn điều khoản |
| `chi-phi.xlsx`, `chi-phi.csv` | Ước tính chi phí; Excel có công thức, sửa đơn giá ngay trong file được |
| `ban-ve.pdf`, `ban-ve.dxf`, `ban-ve/KT-xx.png` | Mặt bằng các tầng (trục, tên cửa), mặt bằng mái, 4 mặt đứng, 2 mặt cắt, chi tiết thang, thống kê cửa; A3, tỉ lệ tự chọn |
| `render/*.png`, `model.glb` | Ảnh phối cảnh, tầm mắt, cắt ngang từng tầng (`cat_1.png` là tầng thấp nhất), trong lòng nhà với xưởng và chùa; mô hình 3D |
| `xuat.json` | Nhật ký máy đọc: số lỗi, tổng chi phí, danh sách tờ, thời gian từng bước |

Mã thoát 1 khi bản thiết kế còn lỗi (vẫn xuất đủ file để xem). Đơn giá: `backend/outputs/cost/prices_tphcm_2026.json` (đơn giá tham khảo TP.HCM 2026, chưa thuế); muốn dùng bảng khác thì chép file, sửa cột `don_gia`, rồi chạy với `--don-gia <file>`. File đó có thể kèm hạng mục ngoài mô hình ở khoá `tu_them` (khuôn ghi đầu file `backend/outputs/cost/estimate.py`). Hệ số hàm lượng thép và mở rộng hố móng: `backend/outputs/quantities/coefficients.json`.

## Ca kiểm thử "mô tả → mô hình"

[`eval/cases.toml`](../eval/cases.toml) có 12 đoạn mô tả công trình đúng như người dùng sẽ gõ: nhà phố, nhà cấp 4, biệt thự, villa, chung cư, nhà xưởng, văn phòng, trường học, cầu, đường, chùa và một ca mô tả mâu thuẫn. Mỗi ca kèm điều kiện chấm file IFC sinh ra.

```bash
python scripts/check_cases.py             # kiểm tra file ca thử (tên lớp IFC kiểm theo đúng schema)
```

Bộ chấm agent chạy agent trên các ca, đọc IFC sinh ra và so với `mong_doi` của từng ca:

```bash
.venv/Scripts/python -m backend cham-ca                    # 12 ca × 3 lần, có render và chấm ảnh
.venv/Scripts/python -m backend cham-ca --ca 02,03,12 --lan 1 --khong-render   # thử nhanh, ít lượt gọi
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
