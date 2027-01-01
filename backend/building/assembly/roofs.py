"""Mái: chọn cách dựng theo kiểu mái; mái chóp dựng ngay ở đây."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building.assembly.curved_roof import add_curved_roof
from backend.building.assembly.flat_roof import add_flat_roof
from backend.building.assembly.metal_roof import add_metal_roof
from backend.building.geometry.mesh import clip, hip_roof
from backend.building.model import Element, MeshItem

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_roofs(asm: Assembly) -> None:
    for r in asm.bt.mai:
        if r.kieu == "bang":
            add_flat_roof(asm, r)
            continue
        if r.kieu == "cong":
            add_curved_roof(asm, r)
            continue
        if r.kieu == "ton":
            add_metal_roof(asm, r)
            continue
        v = r.vuon_m
        zp = asm.bt.top(r.tren_tang, r.hcn.centre)
        t = asm.st.t_roof
        z_eave = zp + t - v * math.tan(math.radians(r.doc_deg))
        parts = hip_roof(r.hcn.x - v, r.hcn.y - v, r.hcn.x2 + v, r.hcn.y2 + v, z_eave, r.doc_deg, t)
        # cạnh tựa tường khối cao hơn: cắt mái đúng mặt tường, không vươn vào trong khối đó
        cuts = {"trai": (0, r.hcn.x, False), "phai": (0, r.hcn.x2, True), "truoc": (1, r.hcn.y, False),
                "sau": (1, r.hcn.y2, True)}
        for side, abut in asm.roof_abutments(r).items():
            if abut:
                axis, value, below = cuts[side]
                parts = {k: clip(m, axis, value, below) for k, m in parts.items()}
        asm.add(Element(
            id=r.id, ifc_class="IfcRoof", predefined="HIP_ROOF", name="Mái chóp", storey=r.tren_tang,
            material=asm.m("mai"),
            items=[MeshItem(parts["mat"], asm.m("mai")), MeshItem(parts["diem"], asm.m("diem_mai")),
                   MeshItem(parts["bung"], asm.m("bung_mai"))],
            props={"doc_deg": r.doc_deg, "vuon_m": v},
        ))
