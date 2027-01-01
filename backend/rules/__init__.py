"""Bộ luật kiểm tra thiết kế: công năng, quy chuẩn, kết cấu sơ bộ, mô hình 3D.

Dùng: `check(bt)` (nhanh, không cần IFC) hoặc `check(bt, ifc_path=...)` để chạy cả các luật đọc file IFC.
Danh sách luật: `RULES`; nguồn điều khoản: `load_sources()` (sources.json).
"""

from __future__ import annotations

from pathlib import Path

from backend.building.assembly.assembler import Assembly
from backend.design.consistency import consistency
from backend.design.findings import Finding
from backend.design.schema import UNCHECKED_LABEL, BanThietKe
from backend.design.typical import merge_copies

# Các module luật tự đăng ký khi được import; thứ tự import là thứ tự luật chạy và thứ tự phát hiện in ra.
# isort: off
from backend.rules import (  # noqa: F401
    apartments,
    functional,
    structural,
    model_checks,
    factories,
    building_code,
    egress_exits,
    egress_routes,
    stairwells,
    stair_headroom,
    fire_limits,
    house_spacing,
    schools,
)

# isort: on
from backend.rules.base import GROUP_NAMES, RULES, Context, Rule, Source, load_sources, run_rules
from backend.rules.coverage import unchecked_note, unchecked_note_for

__all__ = ["GROUP_NAMES", "RULES", "UNCHECKED_LABEL", "Context", "Rule", "Source", "check", "load_sources",
           "quick_check",
           "text_report", "unchecked_note", "unchecked_note_for"]


def check(bt: BanThietKe, asm: Assembly | None = None, ifc_path: str | Path | None = None,
          groups: list[str] | None = None) -> list[Finding]:
    """Chạy bộ luật. Kèm cả phát hiện của bước lắp mô hình (vd cửa không có tường)."""
    ctx = Context(bt, asm, ifc_path)
    return merge_copies([*ctx.model.findings, *run_rules(ctx, groups)], [t.id for t in bt.tang])


def quick_check(bt: BanThietKe) -> tuple[list[Finding], list[Finding]]:
    """Kiểm nhanh trên bản thiết kế (không ghi IFC): (phát hiện về dữ liệu, phát hiện của bộ luật).

    Còn lỗi dữ liệu thì vẫn chạy bộ luật, để thấy hết việc phải sửa trong một lần (trước 2026-12-31 bộ luật bị bỏ qua
    trong im lặng: agent thấy "còn 1 lỗi", sửa xong thì hiện ra vài chục lỗi). Phần không chạy được thì nói rõ bằng
    cảnh báo `chua_kiem_luat`."""
    data = consistency(bt)
    if not any(f.muc == "loi" for f in data):
        return data, check(bt)
    hong: list[str] = []
    try:
        ctx = Context(bt)
        found = merge_copies([*ctx.model.findings, *run_rules(ctx, hong=hong)], [t.id for t in bt.tang])
    except Exception:  # dữ liệu sai tới mức không lắp được mô hình (vd tên vật liệu, phòng không có)
        return data, [Finding("canh_bao", "chua_kiem_luat", "chưa kiểm được công năng, quy chuẩn, kết cấu vì bản "
                              "thiết kế còn lỗi dữ liệu; sửa lỗi dữ liệu xong có thể hiện thêm lỗi khác")]
    # mục đã có lỗi dữ liệu thì không báo thêm lần nữa (vd cửa ra ngoài cạnh phòng → "cửa không có tường")
    bad = {i for f in data if f.muc == "loi" for i in f.doi_tuong}
    found = [f for f in found if not f.doi_tuong or not set(f.doi_tuong) <= bad]
    if hong:
        found.insert(0, Finding("canh_bao", "chua_kiem_luat", f"{len(hong)} luật chưa kiểm được vì bản thiết kế còn "
                                f"lỗi dữ liệu: {', '.join(hong)}"))
    return data, found


def text_report(findings: list[Finding]) -> str:
    """Báo cáo chữ ngắn theo nhóm, kèm nguồn điều khoản; dùng cho dòng lệnh."""
    sources = load_sources()
    lines: list[str] = []
    groups = [("", "Dựng mô hình"), *GROUP_NAMES.items()]
    for key, name in groups:
        part = [f for f in findings if f.nhom == key]
        if not part:
            continue
        lines.append(name)
        for f in part:
            src = sources.get(f.nguon)
            tail = f"  ({src.label}{'' if src.xac_nhan else ', chưa xác nhận'})" if src and src.dieu else ""
            lines.append(f"  {f}{tail}")
    n = {m: sum(f.muc == m for f in findings) for m in ("loi", "canh_bao", "goi_y")}
    lines.append(f"Tổng: {n['loi']} lỗi, {n['canh_bao']} cảnh báo, {n['goi_y']} gợi ý")
    return "\n".join(lines)
