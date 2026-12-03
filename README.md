# bim-agent

**Đang xây lại từ đầu** trên nhánh `rebuild` (từ 2026-12-03).

- Hệ thống cũ (chatbot QCVN + bộ sinh nhà phố) được giữ nguyên ở tag **`legacy-v1`** và trên nhánh `main` cho tới khi bản mới thay thế.
- Kiến thức chắt lọc từ bản cũ: [docs/legacy-v1.md](docs/legacy-v1.md).

Xem code cũ mà không đổi nhánh:

```bash
git show legacy-v1:backend/src/design_core/layout.py      # một file
git worktree add ../bim-agent-legacy legacy-v1            # cả repo, ở thư mục riêng
```
