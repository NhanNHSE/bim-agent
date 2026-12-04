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

## Dựng và render căn biệt thự mẫu (đợt 1)

```bash
.venv/Scripts/python -m bim_agent kiem designs/biet-thu-mau.json      # kiểm tra bản thiết kế
.venv/Scripts/python -m bim_agent dung designs/biet-thu-mau.json      # → out/biet-thu-mau/model.ifc
.venv/Scripts/python -m bim_agent render out/biet-thu-mau/model.ifc   # → render/*.png + model.glb
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m pytest -m "not blender"   # nhanh, không cần Blender
.venv/Scripts/python -m pytest -m blender         # render thật (~15 s)
```

## Ca kiểm thử "mô tả → mô hình"

[`eval/cases.toml`](eval/cases.toml) có 12 đoạn mô tả công trình đúng như người dùng sẽ gõ: nhà phố, nhà cấp 4, biệt thự, villa, chung cư, nhà xưởng, văn phòng, trường học, cầu, đường, chùa và một ca mô tả mâu thuẫn. Mỗi ca kèm điều kiện chấm file IFC sinh ra.

```bash
python scripts/check_cases.py             # kiểm tra file ca thử (tên lớp IFC kiểm theo đúng schema)
```

## Code cũ

Xem code cũ mà không đổi nhánh:

```bash
git show legacy-v1:backend/src/design_core/layout.py      # một file
git worktree add ../bim-agent-legacy legacy-v1            # cả repo, ở thư mục riêng
```
