"""Ban công, sảnh, sân thượng."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.building.assembly.railings import make_railing
from backend.building.assembly.spans import cut_runs, open_runs_of_rect, steps_top_edge, touches_any
from backend.building.geometry.mesh import Frame, sweep
from backend.building.geometry.plan import polyline_length
from backend.building.model import Element, Extrusion, MeshItem
from backend.design.queries import rect
from backend.design.schema import BanCong

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

BALCONY_TILE = 0.02  # lớp gạch lát trên sàn ban công treo


def add_balcony(asm: Assembly, b: BanCong) -> None:
    z = asm.bt.elevation(b.tang)
    r = rect(b.hcn)
    corners = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
    g = asm.bt.ground_index
    if b.co_san:
        ground = asm.bt.storey_index(b.tang) == g
        z0 = asm.bt.khu_dat.cot_san_m if ground else z - asm.st.t_slab
        if ground:
            items = [Extrusion(corners, round(z - z0, 6), asm.m("san_ngoai"))]
        else:  # sàn treo: thân sàn sơn như tường ngoài (thấy mặt dưới, mép), chỉ mặt trên lát gạch
            body = round(z - z0 - BALCONY_TILE, 6)
            items = [Extrusion(corners, body, asm.m("tuong_ngoai")),
                     Extrusion(corners, BALCONY_TILE, asm.m("san_ngoai"), Frame((0.0, 0.0, body)))]
        asm.add(Element(
            id=f"{b.id}-SAN", ifc_class="IfcSlab", predefined="FLOOR", name=f"Sàn {b.ten.lower()}",
            storey=b.tang, material=asm.m("san_ngoai"), origin=(0.0, 0.0, round(z0, 6)), items=items,
        ))
    else:  # sân thượng nằm trên sàn sẵn có: chỉ thêm lớp gạch lát ngoài trời
        asm.add(Element(
            id=f"{b.id}-LAT", ifc_class="IfcCovering", predefined="FLOORING", name=f"Lát nền {b.ten.lower()}",
            storey=b.tang, material=asm.m("san_ngoai"), origin=(0.0, 0.0, round(z, 6)),
            items=[Extrusion(corners, 0.02, asm.m("san_ngoai"))],
        ))
    fp = asm.footprint(b.tang)
    names = ["truoc", "phai", "sau", "trai"]
    edges = list(zip(corners, corners[1:] + corners[:1], strict=True))
    if b.canh_lan_can is not None:
        is_open = [n in b.canh_lan_can for n in names]
    else:
        is_open = [not touches_any(e, fp) for e in edges]
    if b.lan_can == "khong" or not any(is_open):
        return
    inset = 0.12
    x0 = r[0] + (inset if is_open[3] else 0)
    x1 = r[2] - (inset if is_open[1] else 0)
    y0 = r[1] + (inset if is_open[0] else 0)
    y1 = r[3] - (inset if is_open[2] else 0)
    ic = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    paths = open_runs_of_rect(ic, is_open)
    if asm.bt.storey_index(b.tang) == g:  # sảnh, hiên tầng 1: chừa lối lên ở chỗ có bậc tam cấp
        for s in asm.bt.bac:
            paths = cut_runs(paths, *steps_top_edge(s), inset + 0.1)
    if not paths:
        return
    asm.add(make_railing(asm, f"{b.id}-LC", b.tang, z, paths, b.lan_can))
    if b.co_san and asm.bt.storey_index(b.tang) > g and "tang" in asm.st.profiles:
        plane = Frame((0.0, 0.0, z), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
        runs = open_runs_of_rect(corners, is_open)
        items = [MeshItem(sweep(asm.st.profiles["tang"], path, False, plane), asm.m("phao")) for path in runs]
        asm.add(Element(
            id=f"{b.id}-PHAO", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chỉ mép ban công",
            storey=b.tang, material=asm.m("phao"), items=items,
            props={"dai_m": round(sum(polyline_length(r) for r in runs), 3)},
        ))
