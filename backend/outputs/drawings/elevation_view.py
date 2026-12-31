"""Mặt đứng và mặt cắt: bỏ nét dưới mặt sân, đường mặt đất, chuỗi kích thước cao độ, ký hiệu cốt, trục định vị."""

from __future__ import annotations

from backend.building.assembly.assembler import Assembly
from backend.outputs.drawings.axes import AxisGrid, axis_grid, draw_axes
from backend.outputs.drawings.elements import Level, Panel, Poly, base_polys, chain, clip_cut_below
from backend.outputs.drawings.extract import View


def _axes_along_u(view: View, truc: AxisGrid) -> list[tuple[str, float]]:
    """Các trục vuông góc với mặt phẳng nhìn, theo toạ độ u từ trái sang phải của hình."""
    doc_x = abs(view.u_axis[0]) > 0.5
    pts = [(t.ten, view.to_view((t.pos, 0.0, 0.0) if doc_x else (0.0, t.pos, 0.0))[0])
           for t in (truc.x if doc_x else truc.y)]
    return sorted(pts, key=lambda t: t[1])


def _annotate(asm: Assembly, box: tuple[float, float, float, float], top: float, truc: list[tuple[str, float]],
              qua_nha: bool):
    """Đường mặt đất, chuỗi kích thước cao độ bên trái, ký hiệu cốt bên phải, trục bên dưới."""
    bt = asm.bt
    u0, _, u1, _ = box
    g = bt.khu_dat.cot_san_m

    def annotate(p: Panel, k: float) -> None:
        p.polys.append(Poly([(u0 - 12 * k, g), (u1 + 12 * k, g)], False, "ground"))
        levels = sorted({g, 0.0} | {z for t in bt.tang if (z := bt.top(t.id)) > g})
        if top > levels[-1] + max(0.6, 3.5 * k):  # đỉnh mái; thấp hơn thì là gờ, tường chắn mái: bỏ để chữ không đè
            levels.append(round(top, 3))
        p.dims += chain(levels, u0 - 10 * k, u0 - 18 * k, False, k)
        for z, tren in zip(levels, [*levels[1:], 1e9], strict=True):
            p.levels.append(Level(u1 + 10 * k, z, u1 + 2 * k, below=z == levels[0] and tren - z < 4.0 * k))
        if len(truc) > 1:
            draw_axes(p, truc, g, top if qua_nha else g, k, True, rows=(9.0, 16.0, 22.5 if len(truc) > 2 else 15.5))

    return annotate


def elevation_panel(view: View, asm: Assembly, title: str, truc: AxisGrid | None = None) -> Panel:
    """Mặt đứng chỉ ghi hai trục ngoài cùng (các trục giữa khuất sau tường)."""
    ds = _axes_along_u(view, truc or axis_grid(asm))
    ngoai = [ds[0], ds[-1]] if len(ds) > 1 else []
    ten = f"{title}, TRỤC {ngoai[0][0]} - {ngoai[1][0]}" if ngoai else title
    p = Panel(view.key, ten, view, title.split(" (")[0].capitalize())
    p.polys = base_polys(view, asm.bt.khu_dat.cot_san_m)
    top = max(q[1] for poly in p.polys for q in poly.pts)
    p.annotate = _annotate(asm, view.bounds(), top, ngoai, False)
    return p


def section_panel(view: View, asm: Assembly, title: str, truc: AxisGrid | None = None) -> Panel:
    p = Panel(view.key, title, view, "Mặt cắt " + title.split()[-1])
    g = asm.bt.khu_dat.cot_san_m
    p.polys = clip_cut_below(base_polys(view, g), g)
    top = max(q[1] for poly in p.polys for q in poly.pts)
    p.annotate = _annotate(asm, view.bounds(), top, _axes_along_u(view, truc or axis_grid(asm)), True)
    return p


ELEVATION_TITLES = {
    "md_truoc": "MẶT ĐỨNG CHÍNH (PHÍA ĐƯỜNG)",
    "md_sau": "MẶT ĐỨNG SAU",
    "md_trai": "MẶT ĐỨNG BÊN TRÁI",
    "md_phai": "MẶT ĐỨNG BÊN PHẢI",
}
