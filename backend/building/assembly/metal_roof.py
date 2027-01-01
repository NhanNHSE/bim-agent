"""Mái tôn nhà xưởng: tấm tôn, tôn đầu hồi, kèo thép, xà gồ mái, cửa trời, xà gồ tường."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building import steel_shapes
from backend.building.assembly.spans import EPS, complement, point_at
from backend.building.geometry.mesh import Frame
from backend.building.geometry.plan import Rect
from backend.building.model import Element, Extrusion, MeshItem, unit
from backend.design.queries import rect
from backend.design.schema import Mai

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

MONITOR_INSET = 8.0  # cửa trời lùi vào từ đầu hồi khi không tìm được hàng cột ngang (TCVN 4604 mục 4.2.7: một bước cột)


def metal_roof_shape(asm: Assembly, r: Mai) -> steel_shapes.MetalRoof:
    """Hình học mái tôn: mặt dưới tôn ở mép tường nằm trên xà gồ đặt trên đỉnh cột; không vươn ở phía giáp mái tôn
    khác (khe mái) hoặc tựa vào khối cao hơn."""
    x0, y0, x1, y1 = rect(r.hcn)
    along_y = (y1 - y0) >= (x1 - x0) - EPS
    # thứ tự (đầu s, cuối s, mép t âm, mép t dương)
    sides = ("truoc", "sau", "trai", "phai") if along_y else ("trai", "phai", "sau", "truoc")
    abut = asm.roof_abutments(r)
    shared = shared_roof_edges(asm, r)
    free = tuple(not abut[sd] and sd not in shared for sd in sides)
    asm.roof_free[r.id] = free  # type: ignore[assignment]
    over = tuple(r.vuon_m if f else 0.0 for f in free)
    length = (y1 - y0) if along_y else (x1 - x0)
    monitor = None
    if r.cua_troi:  # lùi vào một bước cột từ mỗi đầu hồi (TCVN 4604 mục 4.2.7)
        inner = [s for s in portal_lines(asm, (x0, y0, x1, y1), along_y) if EPS < s < length - EPS]
        fallback = min(MONITOR_INSET, length / 6)
        start = inner[0] if inner and inner[0] <= length / 3 else fallback
        end = inner[-1] if inner and inner[-1] >= 2 * length / 3 else length - fallback
        monitor = (r.cua_troi_rong_m, round(start, 6), round(end, 6))
    return steel_shapes.MetalRoof((x0, y0, x1, y1), round(asm.bt.top(r.tren_tang) + steel_shapes.PURLIN[0], 6),
                                  r.doc_deg,
                                  over, monitor)  # type: ignore[arg-type]


def shared_roof_edges(asm: Assembly, r: Mai) -> set[str]:
    """Cạnh của mái tôn r trùng cạnh một mái tôn khác cùng cao độ (hai mái nối nhau ở khe mái)."""
    x0, y0, x1, y1 = rect(r.hcn)
    out = set()
    for o in asm.bt.mai:
        if o.id == r.id or o.kieu != "ton" or o.tren_tang != r.tren_tang:
            continue
        a0, b0, a1, b1 = rect(o.hcn)
        if min(y1, b1) - max(y0, b0) > EPS:
            if abs(a1 - x0) < EPS:
                out.add("trai")
            if abs(a0 - x1) < EPS:
                out.add("phai")
        if min(x1, a1) - max(x0, a0) > EPS:
            if abs(b1 - y0) < EPS:
                out.add("truoc")
            if abs(b0 - y1) < EPS:
                out.add("sau")
    return out


def frame_lines(asm: Assembly, mr: steel_shapes.MetalRoof) -> list[float]:
    """Toạ độ s của các hàng cột ngang (khung cổng) dưới mái: có cột ở cả hai mép dài."""
    return portal_lines(asm, mr.rect, mr.along_y)


def portal_lines(asm: Assembly, rect_: Rect, along_y: bool) -> list[float]:
    """Toạ độ s (dọc nóc, tính từ mép đầu) của các hàng cột có cột ở cả hai mép dài của hình chữ nhật mái."""
    x0, y0, x1, y1 = rect_
    edge_a, edge_b = set(), set()
    for c in asm.frame.columns:
        if c.round:
            continue
        x, y = c.src
        if along_y and y0 - EPS <= y <= y1 + EPS:
            if abs(x - x0) < EPS:
                edge_a.add(round(y - y0, 6))
            if abs(x - x1) < EPS:
                edge_b.add(round(y - y0, 6))
        elif not along_y and x0 - EPS <= x <= x1 + EPS:
            if abs(y - y0) < EPS:
                edge_a.add(round(x - x0, 6))
            if abs(y - y1) < EPS:
                edge_b.add(round(x - x0, 6))
    return sorted(edge_a & edge_b)


def roof_span(asm: Assembly, mr: steel_shapes.MetalRoof) -> float:
    """Nhịp kèo lớn nhất dưới mái: khoảng cách lớn nhất giữa hai cột liền nhau trên một hàng cột ngang."""
    x0, y0, x1, y1 = mr.rect
    ts = sorted({round(mr.st(*c.src)[1], 6) for c in asm.frame.columns if not c.round
                 and x0 - EPS <= c.src[0] <= x1 + EPS and y0 - EPS <= c.src[1] <= y1 + EPS})
    gaps = [b - a for a, b in zip(ts, ts[1:], strict=False)]
    return max(gaps) if gaps else 2 * mr.half


def add_metal_roof(asm: Assembly, r: Mai) -> None:
    """Mái tôn: tấm tôn sóng (IfcRoof), tôn ốp hai tam giác đầu hồi, kèo thép chữ I trên mỗi hàng cột ngang, xà
    gồ chữ C mỗi khoang, cột cửa trời."""
    mr = asm.metal[r.id]
    meshes = mr.meshes()
    ton = asm.m("ton_mai")
    items = [MeshItem(meshes["ton"], ton), MeshItem(meshes["up_noc"], ton)]
    if meshes["la_chop"].faces:
        items.append(MeshItem(meshes["la_chop"], asm.m("ton_tuong")))
    if meshes["mang"].faces:
        items.append(MeshItem(meshes["mang"], asm.m("lan_can_thep")))
    props: dict[str, float | int | str] = {
        "doc_deg": r.doc_deg, "doc_phan_tram": round(mr.tan * 100, 1), "vuon_m": r.vuon_m,
        "dien_tich_m2": mr.top_area(), "cao_do_noc_m": round(mr.ridge + steel_shapes.SHEET_T, 3)}
    if mr.monitor is not None:
        props |= {"cua_troi_dai_m": round(mr.monitor[2] - mr.monitor[1], 3), "cua_troi_rong_m": mr.monitor[0]}
    asm.add(Element(
        id=r.id, ifc_class="IfcRoof", predefined="GABLE_ROOF",
        name="Mái tôn có cửa trời" if mr.monitor else "Mái tôn", storey=r.tren_tang, material=ton, items=items,
        props=props,
    ))
    # tam giác đầu hồi: ở hai đầu không giáp mái hay khối khác
    free = asm.roof_free[r.id]
    for at_start, ok in ((True, free[0]), (False, free[1])):
        if not ok:
            continue
        g = mr.gable(at_start)
        area = mr.half * (mr.ridge - mr.z0)
        asm.add(Element(
            id=f"{r.id}-HOI{1 if at_start else 2}", ifc_class="IfcCovering", predefined="CLADDING",
            name="Tôn ốp đầu hồi", storey=r.tren_tang, material=asm.m("ton_tuong"),
            items=[MeshItem(g, asm.m("ton_tuong"))], props={"dien_tich_m2": round(area, 3)},
        ))
    add_rafters_and_purlins(asm, r, mr)


def add_rafters_and_purlins(asm: Assembly, r: Mai, mr: steel_shapes.MetalRoof) -> None:
    steel, xg = asm.m("thep_ket_cau"), asm.m("xa_go")
    a = math.radians(mr.slope_deg)
    ca, sa = math.cos(a), math.sin(a)
    xdir = (1.0, 0.0) if mr.along_y else (0.0, -1.0)  # hướng t tăng trên mặt bằng
    sdir = (0.0, 1.0) if mr.along_y else (1.0, 0.0)  # hướng s tăng
    sec = steel_shapes.rafter_section(roof_span(asm, mr))
    lines = frame_lines(asm, mr)
    free = asm.roof_free[r.id]  # mép giáp mái khác (khe mái): kèo chạy tới tim hàng cột giữa
    t_in = [mr.half - (asm.st.t_ext if free[2] else 0.0), mr.half - (asm.st.t_ext if free[3] else 0.0)]
    n = 0
    for s in lines:
        for side in (-1, 1):
            t_edge = side * t_in[0 if side < 0 else 1]
            ta, tb = (t_edge, 0.0) if side < 0 else (0.0, t_edge)
            rising = side < 0
            z_a = mr.z_under(ta) - steel_shapes.PURLIN[0]
            length = (tb - ta) / ca
            v = (-sa, 0.0, ca) if rising else (sa, 0.0, ca)
            off = (-v[0] * sec.d / 2, 0.0, -v[2] * sec.d / 2)
            n += 1
            asm.add(Element(
                id=f"{r.id}-KEO{n:02d}", ifc_class="IfcBeam", predefined="BEAM", name=f"Kèo thép {sec.name}",
                storey=r.tren_tang, material=steel, group="ket_cau",
                origin=mr.world(s, ta, z_a), xdir=xdir,
                items=[Extrusion(sec.outline(), round(length, 6), steel, Frame(off, (0.0, 1.0, 0.0), v),
                                 shape=sec.shape)],
                props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "dai_m": round(length, 3),
                       "loai": "keo", "lo_ra": 1},
            ))
    # xà gồ: mỗi hàng trên mỗi mái, mỗi khoang giữa hai hàng cột (khoang đầu, cuối vươn ra theo mái)
    d, b, t, lip = steel_shapes.PURLIN
    bounds = [-mr.over[0], *lines[1:-1], mr.length + mr.over[1]] if len(lines) >= 2 else \
        [-mr.over[0], mr.length + mr.over[1]]
    inner = mr.monitor[0] / 2 + 0.15 if mr.monitor else 0.2
    k = 0
    for side in (-1, 1):
        t_out = t_in[0 if side < 0 else 1] - 0.15
        run = (t_out - inner) / ca
        count = max(1, math.ceil(run / r.xa_go_m - 1e-9))
        for j in range(count + 1):
            tp = side * (inner + (t_out - inner) * j / count)
            z_top = mr.z_under(tp)
            for s0, s1 in zip(bounds, bounds[1:], strict=False):
                if mr.monitor and abs(tp) < mr.monitor[0] / 2 and mr.monitor[1] < (s0 + s1) / 2 < mr.monitor[2]:
                    continue
                k += 1
                asm.add(Element(
                    id=f"{r.id}-XG{k:03d}", ifc_class="IfcMember", predefined="PURLIN",
                    name="Xà gồ thép C200", storey=r.tren_tang, material=xg, group="ket_cau",
                    origin=mr.world(s0, tp, z_top), xdir=sdir,
                    items=[Extrusion(steel_shapes.c_outline(d, b, t, lip), round(s1 - s0, 6), xg,
                                     Frame((0.0, 0.0, -d / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                                     shape=steel_shapes.c_shape(steel_shapes.PURLIN))],
                    props={"thep": 1, "tiet_dien": "C200×70×20×2", "dai_m": round(s1 - s0, 3),
                           "kg_m": round(steel_shapes.c_area(steel_shapes.PURLIN) * steel_shapes.DENSITY_T_M3 * 1000,
                                         2), "loai": "xa_go",
                           "lo_ra": 1},
                ))
    if mr.monitor is not None:  # cột cửa trời trên mỗi hàng kèo
        w, m0, m1 = mr.monitor
        post = steel_shapes.ISection(0.1, 0.1, 0.006, 0.008)
        for s in [x for x in lines if m0 - EPS <= x <= m1 + EPS] or [m0, m1]:
            for side in (-1, 1):
                tp = side * w / 2
                z0 = mr.z_under(tp)
                k += 1
                asm.add(Element(
                    id=f"{r.id}-CT{k:03d}", ifc_class="IfcMember", predefined="POST", name="Cột cửa trời I100",
                    storey=r.tren_tang, material=steel, group="ket_cau", origin=mr.world(s, tp, z0), xdir=sdir,
                    items=[Extrusion(post.outline(), round(mr.monitor_z() - z0, 6), steel, shape=post.shape)],
                    props={"thep": 1, "tiet_dien": "I100×100", "kg_m": post.kg_m,
                           "dai_m": round(mr.monitor_z() - z0, 3), "loai": "cot_cua_troi", "lo_ra": 1},
                ))


def add_girts(asm: Assembly) -> None:
    """Xà gồ tường chữ C phía trong tôn ốp: các hàng cách đều không quá GIRT_STEP, ngắt ở lỗ cửa."""
    d, b, t, lip = steel_shapes.GIRT
    mat = asm.m("xa_go")
    k = 0
    for cl in asm.clads:
        u = unit(cl.b[0] - cl.a[0], cl.b[1] - cl.a[1])
        length = math.dist(cl.a, cl.b)
        for z in steel_shapes.levels(cl.z0, cl.z1 - 0.25, steel_shapes.GIRT_STEP):
            cuts = [(x0 - 0.1, x1 + 0.1) for x0, x1, z0, z1 in cl.opens if z0 - 0.1 <= z <= z1 + 0.1]
            for g0, g1 in complement(length, cuts):
                if g1 - g0 < 0.3:
                    continue
                k += 1
                o = point_at(cl.a, u, g0)
                asm.add(Element(
                    id=f"XGT{k:03d}", ifc_class="IfcMember", predefined="MEMBER", name="Xà gồ tường C150",
                    storey=cl.storey, material=mat, group="ket_cau",
                    origin=(round(o[0], 6), round(o[1], 6), round(z, 6)), xdir=u,
                    items=[Extrusion(steel_shapes.c_outline(d, b, t, lip), round(g1 - g0, 6), mat,
                                     Frame((0.0, steel_shapes.CLAD_T + b / 2, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                                     shape=steel_shapes.c_shape(steel_shapes.GIRT))],
                    props={"thep": 1, "tiet_dien": "C150×65×20×1,8", "dai_m": round(g1 - g0, 3),
                           "kg_m": round(steel_shapes.c_area(steel_shapes.GIRT) * steel_shapes.DENSITY_T_M3 * 1000, 2),
                           "loai": "xa_go_tuong", "lo_ra": 1},
                ))
