"""Cầu trục nhà xưởng: dầm ray, vai cột, cầu trục."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.building import steel_shapes
from backend.building.assembly.spans import EPS
from backend.building.geometry.mesh import Frame, box
from backend.building.model import Element, Extrusion, MeshItem
from backend.design.queries import crane_rails

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_cranes(asm: Assembly) -> None:
    """Cầu trục: dầm ray thép chữ I mỗi khoang trên vai cột dọc hai hàng cột của nhịp, ray trên dầm, cầu trục dầm
    hộp có palăng giữa xưởng (IfcTransportElement CRANEWAY)."""
    steel = asm.m("thep_ket_cau")
    for ct in asm.bt.cau_truc:
        rails = crane_rails(asm.bt, ct)
        k = next((k for k in asm.bt.khoi if k.id == ct.khoi), None)
        if rails is None or k is None:
            continue
        axis, ua, ub, lo, hi = rails
        along_y = axis == "y"
        ca, cb = (columns_on_line(asm, u, along_y, lo, hi) for u in (ua, ub))
        if not ca or not cb:
            continue
        face_a = max((g[0] + g[2] / 2) if along_y else (g[1] + g[3] / 2) for g in ca)
        face_b = min((g[0] - g[2] / 2) if along_y else (g[1] - g[3] / 2) for g in cb)
        ra, rb = face_a + 0.35, face_b - 0.35  # tim ray cách mặt cột 0,35 m
        vs = [g[1] if along_y else g[0] for g in ca]
        bay = max((b - a for a, b in zip(vs, vs[1:], strict=False)), default=hi - lo)
        sec = steel_shapes.runway_section(bay, ct.tai_trong_t)
        z_top = ct.cao_ray_m - 0.1  # ray cao 0,1 m trên mặt dầm
        n = 0
        for r_u in (ra, rb):
            for v0, v1 in zip([lo, *vs[1:-1]], [*vs[1:-1], hi], strict=False):
                n += 1
                start = (r_u, v0) if along_y else (v0, r_u)
                rail = [(-0.03, 0.0), (0.03, 0.0), (0.03, 0.1), (-0.03, 0.1)]
                asm.add(Element(
                    id=f"{ct.id}-DR{n:02d}", ifc_class="IfcBeam", predefined="BEAM",
                    name=f"Dầm ray cầu trục {sec.name}", storey=k.tu_tang, material=steel, group="ket_cau",
                    origin=(round(start[0], 6), round(start[1], 6), round(z_top, 6)),
                    xdir=(0.0, 1.0) if along_y else (1.0, 0.0),
                    items=[Extrusion(sec.outline(), round(v1 - v0, 6), steel,
                                     Frame((0.0, 0.0, -sec.d / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                                     shape=sec.shape),
                           Extrusion(rail, round(v1 - v0, 6), asm.m("lan_can_thep"),
                                     Frame((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))],
                    props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "dai_m": round(v1 - v0, 3),
                           "loai": "dam_ray", "lo_ra": 1},
                ))
        for g, sign in [(g, 1.0) for g in ca] + [(g, -1.0) for g in cb]:
            n += 1
            x, y = g[0], g[1]
            inner = (g[0] + sign * g[2] / 2) if along_y else (g[1] + sign * g[3] / 2)
            outer = inner + sign * 0.6
            u0, u1 = sorted((inner, outer))
            v = y if along_y else x
            zb = z_top - sec.d
            corbel = box(u0, v - 0.15, zb - 0.5, u1, v + 0.15, zb) if along_y else \
                box(v - 0.15, u0, zb - 0.5, v + 0.15, u1, zb)
            asm.add(Element(
                id=f"{ct.id}-VC{n:02d}", ifc_class="IfcMember", predefined="MEMBER", name="Vai cột đỡ dầm ray",
                storey=k.tu_tang, material=steel, group="ket_cau", items=[MeshItem(corbel, steel)],
                props={"thep": 1, "loai": "vai_cot", "the_tich_m3": round(0.6 * 0.3 * 0.5 * 0.25, 4), "lo_ra": 1},
            ))
        parts = steel_shapes.crane_meshes(ra, rb, (lo + hi) / 2, ct.cao_ray_m, ct.tai_trong_t, along_y)
        asm.add(Element(
            id=ct.id, ifc_class="IfcTransportElement", predefined="CRANEWAY",
            name=f"Cầu trục dầm đơn {ct.tai_trong_t:g} tấn", storey=k.tu_tang, material=asm.m("cau_truc"),
            items=[MeshItem(mesh, asm.m(role)) for mesh, role in parts],
            props={"tai_trong_t": ct.tai_trong_t, "khau_do_m": round(rb - ra, 3), "cao_ray_m": ct.cao_ray_m,
                   "nhip": ct.nhip},
        ))


def columns_on_line(asm: Assembly, u: float, along_y: bool, lo: float,
                    hi: float) -> list[tuple[float, float, float, float]]:
    """Các cột thép (x, y, dx, dy) trên hàng cột dọc tại toạ độ u của trục ngắn, xếp theo trục dài. Chỉ lấy từ lo tới
    hi: khối hay nhà khác có thể đứng cùng hàng cột."""
    src = {f"{c.id}-": c.src for c in asm.frame.columns}
    out = []
    for cid, g in asm.steel_cols.items():
        p = src.get(cid[: cid.index("-", 2) + 1])
        if p is None:
            continue
        across, along = (p[0], p[1]) if along_y else (p[1], p[0])
        if abs(across - u) < EPS and lo - EPS < along < hi + EPS:
            out.append(g)
    return sorted(out, key=lambda g: g[1] if along_y else g[0])
