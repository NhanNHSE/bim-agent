"""Mặt đứng: vách kính treo và lam che nắng."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building import facade
from backend.building.assembly.records import GlassRun
from backend.building.assembly.spans import point_at
from backend.building.geometry.mesh import Frame
from backend.building.geometry.plan import point_on_loops
from backend.building.model import Element, Extrusion, unit
from backend.design.queries import face_segment

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_curtain_walls(asm: Assembly) -> None:
    """Mỗi vách kính, mỗi tầng một IfcCurtainWall; đố (IfcMember) và tấm kính (IfcPlate) gộp vào nó."""
    o_rong = {v.id: v.o_rong_m for v in asm.bt.vach_kinh}
    kinds = {"doc": ("IfcMember", "MULLION", "khung_vach", "Đố dọc", "D"),
             "ngang": ("IfcMember", "MEMBER", "khung_vach", "Đố ngang", "N"),
             "kinh": ("IfcPlate", "CURTAIN_PANEL", "kinh_vach", "Tấm kính", "K"),
             "bang": ("IfcPlate", "SHEET", "kinh_mo", "Kính mờ che đầu sàn", "B")}
    for t in asm.bt.tang:
        groups: dict[str, list[GlassRun]] = {}
        for r in asm.glass_runs.get(t.id, []):
            groups.setdefault(r.vach, []).append(r)
        for vid, runs in groups.items():
            cid = f"{vid}-{t.id}"
            length = round(sum(r.length for r in runs), 3)
            z0 = asm.bt.elevation(t.id, runs[0].a)
            h = round(asm.bt.top(t.id, runs[0].a) - z0, 6)
            asm.add(Element(
                id=cid, ifc_class="IfcCurtainWall", predefined="NOTDEFINED", name="Vách kính treo", storey=t.id,
                material=asm.m("khung_vach"), items=[], origin=(runs[0].a[0], runs[0].a[1], z0), xdir=runs[0].u,
                props={"vach_kinh": vid, "dai_m": length, "cao_m": h, "dien_tich_m2": round(length * h, 3),
                       "o_rong_m": o_rong[vid]},
            ))
            count: dict[str, int] = {}
            for r in runs:
                for pc in facade.curtain_layout(r.length, h, o_rong[vid], r.doors):
                    cls, pre, role, name, tag = kinds[pc.kind]
                    count[tag] = count.get(tag, 0) + 1
                    mat = asm.m(role)
                    asm.add(Element(
                        id=f"{cid}-{tag}{count[tag]:03d}", ifc_class=cls, predefined=pre, name=name, storey=t.id,
                        material=mat, origin=(r.a[0], r.a[1], z0), xdir=r.u, parent=cid,
                        items=[Extrusion(facade.piece_profile(pc), round(pc.z1 - pc.z0, 6), mat,
                                         Frame((0.0, 0.0, pc.z0)))],
                        props={"rong_m": round(pc.x1 - pc.x0, 3), "cao_m": round(pc.z1 - pc.z0, 3)},
                    ))


def add_fins(asm: Assembly) -> None:
    """Mỗi lam một IfcShadingDevice: các lam nhôm dọc cách đều trên mặt nhà, chạy suốt từ chân tầng đầu tới đỉnh
    tầng cuối. Mặt có vách kính thì lam đứng ngoài đố; đoạn mặt bị khối khác che (không nằm trên đường bao) thì
    bỏ."""
    khoi = {k.id: k for k in asm.bt.khoi}
    for lam in asm.bt.lam:
        span = asm.bt.face_storeys(lam)
        if lam.khoi not in khoi or not span:
            continue
        a, b = face_segment(khoi[lam.khoi], lam.canh)
        if lam.canh in ("sau", "trai"):  # đi theo chiều đường bao (ngược kim đồng hồ): mặt ngoài ở y âm
            a, b = b, a
        u = unit(b[0] - a[0], b[1] - a[1])
        length = math.dist(a, b)
        glass = any(v.khoi == lam.khoi and v.canh == lam.canh and set(asm.bt.face_storeys(v)) & set(span)
                    for v in asm.bt.vach_kinh)
        y0 = -facade.CW_OUT if glass else 0.0
        xs = [x for x in facade.fin_positions(length, lam.buoc_m, facade.FIN_T)
              if all(point_on_loops(point_at(a, u, x), asm.loops.get(s, [])) for s in span)]
        if not xs:
            continue
        z0 = asm.bt.elevation(span[0], a)
        h = round(asm.bt.top(span[-1], a) - z0, 6)
        mat = asm.m("lam")
        asm.add(Element(
            id=lam.id, ifc_class="IfcShadingDevice", predefined="USERDEFINED", object_type="LOUVER",
            name="Lam nhôm dọc", storey=span[0], material=mat, origin=(a[0], a[1], z0), xdir=u,
            items=[Extrusion(facade.fin_profile(x, y0, lam.sau_m), h, mat) for x in xs],
            props={"so_lam": len(xs), "buoc_m": lam.buoc_m, "sau_m": lam.sau_m, "cao_m": round(h, 3),
                   "dai_m": round(length, 3)},
        ))
