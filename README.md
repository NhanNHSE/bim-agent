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

Gỡ: xoá thư mục `.tools/`.

## Ca kiểm thử "mô tả → mô hình"

[`eval/cases.toml`](eval/cases.toml) có 12 đoạn mô tả công trình đúng như người dùng sẽ gõ: nhà phố, nhà cấp 4, biệt thự, villa, chung cư, nhà xưởng, văn phòng, trường học, cầu, đường, chùa và một ca mô tả mâu thuẫn. Mỗi ca kèm điều kiện chấm file IFC sinh ra.

```bash
python scripts/check_cases.py             # kiểm tra file ca thử (tên lớp IFC kiểm theo đúng schema)
python -m unittest discover -s tests -v   # test của script kiểm tra
```

## Code cũ

Xem code cũ mà không đổi nhánh:

```bash
git show legacy-v1:backend/src/design_core/layout.py      # một file
git worktree add ../bim-agent-legacy legacy-v1            # cả repo, ở thư mục riêng
```
