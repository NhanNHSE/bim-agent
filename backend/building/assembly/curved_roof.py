"""Mái cong đầu đao, mái chồng diêm (gói truyền thống Bắc Bộ)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building.geometry import roof
from backend.building.geometry.mesh import Mesh, clip
from backend.building.geometry.plan import Rect
from backend.building.model import Element, MeshItem
from backend.design.schema import Mai

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_curved_roof(asm: Assembly, r: Mai) -> None:
    """Mái cong (quyết định 53, 54): một tầng mái, hoặc chồng diêm — mái vành bao quanh, cổ diêm gỗ trên hình chữ
    nhật lùi vào `lui_m`, tầng mái trên phủ hình chữ nhật đó. Bờ nóc, bờ dải, đầu đao ở các góc cong."""
    v, t, h = r.vuon_m, asm.st.t_roof, r.hcn
    zp = asm.bt.top(r.tren_tang, r.hcn.centre)
    outer = asm.eave_rect(r)
    lifted = free_corners(asm, r, outer)
    tiers: list[roof.CurvedRoof] = []
    w_in, d_in = h.rong - 2 * r.lui_m, h.sau - 2 * r.lui_m  # hình chữ nhật cổ diêm (mái chồng diêm)
    extra: list[MeshItem] = []
    if not r.chong_diem:
        run = min(outer[2] - outer[0], outer[3] - outer[1]) / 2
        tiers.append(roof.curved_roof(outer, roof.eave_for(zp + t, v, run, r.doc_deg), r.doc_deg, t,
                                      lifted=lifted))
    else:
        lui = r.lui_m
        inner = (h.x + lui, h.y + lui, h.x2 - lui, h.y2 - lui)
        low = roof.curved_roof(outer, roof.eave_for(zp + t, v, v + lui, r.doc_deg), r.doc_deg, t,
                               inner=inner, lifted=lifted)
        # co_diem_m là khoảng cổ diêm lộ ra: từ đỉnh mái dưới lên tới mép giữa của tầng mái trên
        v2 = min(v, 0.8 * lui)
        outer2 = (inner[0] - v2, inner[1] - v2, inner[2] + v2, inner[3] + v2)
        up = roof.curved_roof(outer2, low.z_top + r.co_diem_m, r.doc_deg, t)
        tiers += [low, up]
        band, posts = roof.co_diem(inner, low.z_top - 0.3, lambda x, y: up.z_fn(x, y) - t)
        extra += [MeshItem(band, asm.m("co_diem")), MeshItem(posts, asm.m("khung_go"))]
    items: list[MeshItem] = []
    for tier in tiers:
        items += [MeshItem(tier.mat, asm.m("mai")), MeshItem(tier.diem, asm.m("diem_mai")),
                  MeshItem(tier.bung, asm.m("bung_mai"))]
    bo = Mesh()
    for tier in tiers:
        bo.add(roof.ornaments(tier))
    items.append(MeshItem(bo, asm.m("bo_mai")))
    items += extra
    cuts = {"trai": (0, h.x, False), "phai": (0, h.x2, True), "truoc": (1, h.y, False), "sau": (1, h.y2, True)}
    for side, abut in asm.roof_abutments(r).items():
        if abut:
            axis, value, below = cuts[side]
            items = [MeshItem(clip(it.mesh, axis, value, below), it.style) for it in items]
    ridges = sum(math.dist(a[:2], b[:2]) for tier in tiers if tier.ridge for a, b in [tier.ridge])
    hips = sum(sum(math.dist(p, q) for p, q in zip(hp, hp[1:], strict=False)) for tier in tiers for hp in tier.hips)
    asm.add(Element(
        id=r.id, ifc_class="IfcRoof", predefined="HIP_ROOF",
        name="Mái cong chồng diêm" if r.chong_diem else "Mái cong đầu đao", storey=r.tren_tang,
        material=asm.m("mai"), items=[it for it in items if it.mesh.faces],
        props={"doc_deg": r.doc_deg, "vuon_m": v, "kieu": "cong", "chong_diem": int(r.chong_diem),
               **({"lui_m": r.lui_m, "co_diem_m": r.co_diem_m,
                   "dien_tich_co_diem_m2": round(2 * (w_in + d_in) * r.co_diem_m, 3)} if r.chong_diem else {}),
               "dien_tich_m2": round(sum(tier.area for tier in tiers), 3),
               "dai_bo_m": round(ridges + hips, 3),
               "so_dau_dao": sum(c.lifted for tier in tiers for c in tier.corners)},
    ))


def free_corners(asm: Assembly, r: Mai, outer: Rect) -> tuple[bool, bool, bool, bool]:
    """Góc mép mái nào được cong vút: không nằm dưới mái dốc khác (chỗ hai toà nối nhau) và không ở cạnh tựa vào
    khối cao hơn."""
    x0, y0, x1, y1 = outer
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    sides = [("truoc", "trai"), ("truoc", "phai"), ("sau", "phai"), ("sau", "trai")]
    abut = asm.roof_abutments(r)
    lvl = asm.bt.storey_index(r.tren_tang)
    others = [asm.eave_rect(o) for o in asm.bt.mai
              if o.id != r.id and o.kieu != "bang" and asm.bt.storey_index(o.tren_tang) >= lvl]
    out = []
    for (px, py), (a, b) in zip(pts, sides, strict=True):
        covered = any(e[0] + 0.05 < px < e[2] - 0.05 and e[1] + 0.05 < py < e[3] - 0.05 for e in others)
        out.append(not covered and not abut[a] and not abut[b])
    return tuple(out)
