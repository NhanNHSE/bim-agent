"""Bộ luật kiểm tra thiết kế: công năng, quy chuẩn, kết cấu sơ bộ, mô hình 3D.

Dùng: `check(bt)` (nhanh, không cần IFC) hoặc `check(bt, ifc_path=...)` để chạy cả các luật đọc file IFC.
Danh sách luật: `RULES`; nguồn điều khoản: `load_sources()` (nguon.json).
"""

from __future__ import annotations

from pathlib import Path

from bim_agent.build.assemble import Assembly
from bim_agent.design.findings import Finding
from bim_agent.design.schema import NHAN_CHUA_KIEM, BanThietKe
from bim_agent.design.typical import merge_copies
from bim_agent.rules import (  # noqa: F401  (đăng ký luật)
    chung_cu,
    cong_nang,
    ket_cau,
    mo_hinh,
    nha_xuong,
    quy_chuan,
    thoat_nan,
    truong_hoc,
)
from bim_agent.rules.base import NHOM_TEN, RULES, Context, Nguon, Rule, load_sources, run_rules
from bim_agent.rules.pham_vi import chua_kiem, chua_kiem_cho

__all__ = ["NHAN_CHUA_KIEM", "NHOM_TEN", "RULES", "Context", "Nguon", "Rule", "check", "chua_kiem", "chua_kiem_cho",
           "load_sources", "text_report"]


def check(bt: BanThietKe, asm: Assembly | None = None, ifc_path: str | Path | None = None,
          groups: list[str] | None = None) -> list[Finding]:
    """Chạy bộ luật. Kèm cả phát hiện của bước lắp mô hình (vd cửa không có tường)."""
    ctx = Context(bt, asm, ifc_path)
    return merge_copies([*ctx.model.findings, *run_rules(ctx, groups)], [t.id for t in bt.tang])


def text_report(findings: list[Finding]) -> str:
    """Báo cáo chữ ngắn theo nhóm, kèm nguồn điều khoản; dùng cho dòng lệnh."""
    sources = load_sources()
    lines: list[str] = []
    groups = [("", "Dựng mô hình"), *NHOM_TEN.items()]
    for key, name in groups:
        part = [f for f in findings if f.nhom == key]
        if not part:
            continue
        lines.append(name)
        for f in part:
            src = sources.get(f.nguon)
            tail = f"  ({src.nhan}{'' if src.xac_nhan else ', chưa xác nhận'})" if src and src.dieu else ""
            lines.append(f"  {f}{tail}")
    n = {m: sum(f.muc == m for f in findings) for m in ("loi", "canh_bao", "goi_y")}
    lines.append(f"Tổng: {n['loi']} lỗi, {n['canh_bao']} cảnh báo, {n['goi_y']} gợi ý")
    return "\n".join(lines)
