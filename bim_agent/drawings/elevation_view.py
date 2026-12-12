"""Mặt đứng và mặt cắt: bỏ nét dưới mặt sân, đường mặt đất, chuỗi kích thước cao độ, ký hiệu cốt."""

from __future__ import annotations

from bim_agent.build.assemble import Assembly
from bim_agent.drawings.elements import Level, Panel, Poly, base_polys, chain, clip_cut_below
from bim_agent.drawings.extract import View


def _vertical_annotations(p: Panel, asm: Assembly, top: float) -> None:
    """Đường mặt đất, chuỗi kích thước cao độ bên trái, ký hiệu cốt bên phải."""
    bt = asm.bt
    u0, _, u1, _ = p.view.bounds()
    g = bt.khu_dat.cot_san_m
    p.polys.append(Poly([(u0 - 1.2, g), (u1 + 1.2, g)], False, "ground"))
    levels = [g, 0.0] + [bt.top(t.id) for t in bt.tang]
    if top > levels[-1] + 0.6:  # đỉnh mái; thấp hơn thì chỉ là gờ, tường chắn mái: bỏ để chữ không đè nhau
        levels.append(round(top, 3))
    p.dims += chain(levels, u0 - 1.0, u0 - 1.8, False)
    for z in levels:
        p.levels.append(Level(u1 + 1.0, z, u1 + 0.2))


def elevation_panel(view: View, asm: Assembly, title: str) -> Panel:
    p = Panel(view.key, title, view, title.split(" (")[0].capitalize())
    g = asm.bt.khu_dat.cot_san_m
    p.polys = base_polys(view, g)
    top = max(q[1] for poly in p.polys for q in poly.pts)
    _vertical_annotations(p, asm, top)
    return p


def section_panel(view: View, asm: Assembly, title: str) -> Panel:
    p = Panel(view.key, title, view, "Mặt cắt " + title.split()[-1])
    g = asm.bt.khu_dat.cot_san_m
    p.polys = clip_cut_below(base_polys(view, g), g)
    top = max(q[1] for poly in p.polys for q in poly.pts)
    _vertical_annotations(p, asm, top)
    return p


ELEVATION_TITLES = {
    "md_truoc": "MẶT ĐỨNG CHÍNH (PHÍA ĐƯỜNG)",
    "md_sau": "MẶT ĐỨNG SAU",
    "md_trai": "MẶT ĐỨNG BÊN TRÁI",
    "md_phai": "MẶT ĐỨNG BÊN PHẢI",
}
