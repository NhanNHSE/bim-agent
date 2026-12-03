# bim-agent

**Đang xây lại từ đầu** trên nhánh `rebuild` (từ 2026-12-03).

- Hệ thống cũ (chatbot QCVN + bộ sinh nhà phố) được giữ nguyên ở tag **`legacy-v1`** và trên nhánh `main` cho tới khi bản mới thay thế.
- Kiến thức chắt lọc từ bản cũ: [docs/legacy-v1.md](docs/legacy-v1.md).

## Cài công cụ

Blender 5.2.5 LTS + add-on Bonsai 0.9.0-post1 (ghim trong `tools.json`), cài vào `.tools/` trong dự án, không cài vào máy. Có kiểm SHA-256; chạy lại nhiều lần đều an toàn; log ở `.tools/setup.log`.

```bash
python scripts/setup_tools.py          # cài hoặc kiểm tra (Windows x64)
python scripts/setup_tools.py --check  # chỉ kiểm tra
```

Gỡ: xoá thư mục `.tools/`.

## Code cũ

Xem code cũ mà không đổi nhánh:

```bash
git show legacy-v1:backend/src/design_core/layout.py      # một file
git worktree add ../bim-agent-legacy legacy-v1            # cả repo, ở thư mục riêng
```
