"""Bản vẽ 2D từ file IFC: mặt bằng các tầng và mái, 4 mặt đứng, 2 mặt cắt, chi tiết thang, thống kê cửa, xuất PDF (A3)
và DXF (mm, 1:1).

Luồng: extract (lõi vẽ ifcopenshell.draw → nét theo mét) → sheet (ghi chú, kích thước, cao độ, dàn trang)
→ pdf / dxf.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path

from backend.building.assembly.assembler import Assembly
from backend.building.ifc_writer import stable_guid
from backend.design.schema import UNCHECKED_LABEL
from backend.outputs.drawings.extract import Bounds, View, extract
from backend.outputs.drawings.planes import choose_cuts
from backend.outputs.drawings.sheet import Sheet, build_sheets
from backend.outputs.drawings.stair_groups import stair_passes


@dataclass
class DrawingSet:
    sheets: list[Sheet]
    views: list[View]
    pdf: Path | None = None
    dxf: Path | None = None
    png: list[Path] | None = None


def storey_ids(asm: Assembly) -> dict[str, str]:
    """GlobalId tầng trong IFC → id tầng trong bản thiết kế."""
    return {stable_guid(asm.bt.ten, f"storey/{t.id}"): t.id for t in asm.bt.tang}


def draw_bounds(asm: Assembly) -> Bounds:
    """Khối không gian camera mặt cắt cần bao: cả khu đất, từ dưới móng tới trên đỉnh mái."""
    bt = asm.bt
    top = sum(t.cao_m for t in bt.tang)
    return (-2.0, -2.0, bt.khu_dat.cot_san_m - 3.0, bt.khu_dat.rong_m + 2.0, bt.khu_dat.dai_m + 2.0, top + 8.0)


def make_drawings(asm: Assembly, ifc_path: str | Path, out_dir: str | Path, svg_cache: str | Path | None = None,
                  date: str | None = None, png: bool = True) -> DrawingSet:
    """Tạo `ban-ve.pdf`, `ban-ve.dxf` trong out_dir, và từng tờ riêng `ban-ve/KT-xx.{png,pdf,dxf}`."""
    from backend.outputs.drawings.dxf import write_dxf
    from backend.outputs.drawings.pdf import write_pdf

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    views = extract(ifc_path, choose_cuts(asm), draw_bounds(asm), storey_ids(asm), svg_cache, roof=bool(asm.bt.mai),
                    more=stair_passes(asm))
    sheets = build_sheets(views, asm)
    date = date or datetime.date.today().strftime("%d/%m/%Y")
    png_dir = out / "ban-ve" if png else None
    if png_dir is not None and png_dir.exists():
        for old in png_dir.glob("KT-*.*"):  # số tờ có thể ít đi so với lần trước
            old.unlink()
    note = UNCHECKED_LABEL if asm.bt.loai_cong_trinh != "nha_o" else None
    pdf = write_pdf(sheets, out / "ban-ve.pdf", asm.bt.tieu_de, date, png_dir, note=note)
    dxf = write_dxf(sheets, out / "ban-ve.dxf", asm.bt.tieu_de)
    if png_dir is not None:
        for sh in sheets:
            write_dxf([sh], png_dir / f"{sh.number}.dxf", asm.bt.tieu_de)
    pngs = sorted(png_dir.glob("KT-*.png")) if png_dir else None
    return DrawingSet(sheets, views, pdf, dxf, pngs)
