"""Lan can: con tiện, song thép, tường lửng, kính."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.building.assembly.records import OpenEdge
from backend.building.assembly.spans import chain_paths
from backend.building.geometry.mesh import P2
from backend.building.geometry.plan import polyline_length
from backend.building.library import railing_shapes
from backend.building.model import Element, MeshItem

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

PARAPET_T = 0.11  # bề dày lan can tường lửng


def make_railing(asm: Assembly, eid: str, storey: str, z: float, paths: list[list[P2]], kind: str) -> Element:
    """Lan can theo kiểu (con tiện, song thép, tường lửng) dọc các đường gấp khúc, chân ở cao độ z."""
    h = asm.railing_h
    if kind == "song_thep":
        parts = [x for pth in paths for x in railing_shapes.steel_railing(pth, h)]
        name, mat, pre = "Lan can song thép", asm.m("lan_can_thep"), "GUARDRAIL"
        props: dict[str, float | int | str] = {"cao_m": h, "khe_ho_m": railing_shapes.steel_railing_gap()}
    elif kind == "tuong_lung":
        parts = [x for pth in paths for x in railing_shapes.parapet(pth, h, PARAPET_T)]
        name, mat, pre = "Lan can tường lửng", asm.m("tuong_ngoai"), "GUARDRAIL"
        props = {"cao_m": h, "day_m": PARAPET_T}
    elif kind == "kinh":
        parts = [x for pth in paths for x in railing_shapes.glass_railing(pth, h)]
        name, mat, pre = "Lan can kính", asm.m("lan_can_thep"), "GUARDRAIL"
        props = {"cao_m": h}
    else:
        parts = [x for pth in paths for x in railing_shapes.balustrade(pth, h)]
        name, mat, pre = "Lan can con tiện", asm.m("lan_can"), "BALUSTRADE"
        props = {"cao_m": h, "khe_ho_m": railing_shapes.baluster_clear_gap()}
    props |= {"dai_m": round(sum(polyline_length(pth) for pth in paths), 3), "kieu": kind}
    return Element(
        id=eid, ifc_class="IfcRailing", predefined=pre, name=name, storey=storey, material=mat,
        origin=(0.0, 0.0, z), items=[MeshItem(mesh, asm.m(role)) for mesh, role in parts], props=props,
    )


def add_open_room_railings(asm: Assembly) -> None:
    """Lan can dọc các cạnh không tường của phòng hở, từ tầng 2 trở lên (tầng 1 đi thẳng ra sân)."""
    for t in asm.bt.tang[asm.bt.ground_index + 1:]:
        edges = asm.open_edges.get(t.id, [])
        for p in asm.bt.phong:
            if p.tang != t.id or p.ho in (None, "khong"):
                continue
            mine = [e for e in edges if e.room == p.id]
            if mine:
                paths = railing_paths(asm, t.id, mine, asm.st.t_ext / 2)
                asm.add(make_railing(asm, f"{p.id}-LC", t.id, asm.bt.elevation(t.id), paths, p.ho))


def railing_paths(asm: Assembly, s: str, edges: list[OpenEdge], d: float) -> list[list[P2]]:
    """Nối các đoạn không tường liền nhau qua góc thành đường gấp khúc, lùi vào trong khoảng d."""
    out: list[list[P2]] = []
    for li in sorted({e.loop for e in edges}):
        out += chain_paths(asm.loops[s][li], li, edges, d)
    return out
