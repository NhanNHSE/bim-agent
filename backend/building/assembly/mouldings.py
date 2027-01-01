"""Phào chân tường, phào tầng, phào đỉnh tường."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.building.assembly.spans import loop_minus
from backend.building.geometry.mesh import P2, Frame, sweep
from backend.building.geometry.plan import Loop, polyline_length
from backend.building.model import Element, MeshItem

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_mouldings(asm: Assembly) -> None:
    tang = asm.bt.tang
    prof = asm.st.profiles
    # đỉnh tường đỡ mái chóp thì là phào đỉnh tường; mái bằng: phào tầng ở cốt sàn mái
    roofed = {(r.tren_tang, asm.bt.top(r.tren_tang, r.hcn.centre)) for r in asm.bt.mai if r.kieu == "chop"}
    base = asm.storey_loops(asm.footprint(asm.bt.tang_1))

    def cuts(*storeys: str) -> list[tuple[P2, P2]]:  # phào không chạy qua mặt vách kính
        return [(r.a, r.b) for s in storeys for r in asm.glass_runs.get(s, [])]

    def items(key: str, loops: list[Loop], z: float, cut: list[tuple[P2, P2]]) -> tuple[list, float]:
        if key not in prof:  # gói không có phào (công nghiệp)
            return [], 0.0
        plane = Frame((0.0, 0.0, z), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
        paths = [pc for lp in loops for pc in loop_minus(lp, cut)]
        return ([MeshItem(sweep(prof[key], pts, closed, plane), asm.m("phao")) for pts, closed in paths],
                round(sum(polyline_length(pts, closed=closed) for pts, closed in paths), 3))

    # phào chân cao hơn mặt sàn: chạy qua mép phòng hở thì thành gờ chắn lối đi, chắn xe vào
    walk_in = [(e.a, e.b) for e in asm.open_edges.get(asm.bt.tang_1, [])]
    by_floor: dict[float, list[Loop]] = {}  # nhà phụ đứng rời có cốt nền riêng
    for lp in base:
        by_floor.setdefault(asm.bt.elevation(asm.bt.tang_1, lp[0]), []).append(lp)
    for n, (z, group) in enumerate(sorted(by_floor.items(), reverse=True), start=1):
        its, run = items("chan", group, z, [*cuts(asm.bt.tang_1), *walk_in])
        if its:
            asm.add(Element(
                id="PHAO-CHAN" if n == 1 else f"PHAO-CHAN-{n}", ifc_class="IfcCovering", predefined="MOLDING",
                name="Phào chân tường", storey=asm.bt.tang_1, material=asm.m("phao"), items=its, props={"dai_m": run},
            ))
    for i, t in enumerate(tang):
        loops = asm.loops.get(t.id)
        if not loops or t.ham:
            continue
        above = [tang[i + 1].id] if i + 1 < len(tang) else []
        by_top: dict[float, list[Loop]] = {}  # khối thấp đứng rời có đỉnh tường riêng
        for lp in loops:
            by_top.setdefault(asm.bt.top(t.id, lp[0]), []).append(lp)
        for n, (z, group) in enumerate(sorted(by_top.items(), reverse=True), start=1):
            key = "dinh" if (t.id, z) in roofed else "tang"
            its, run = items(key, group, z, cuts(t.id, *above))
            if its:
                asm.add(Element(
                    id=f"PHAO-{t.id}" if n == 1 else f"PHAO-{t.id}-{n}", ifc_class="IfcCovering", predefined="MOLDING",
                    name="Phào đỉnh tường" if key == "dinh" else "Phào tầng", storey=t.id, material=asm.m("phao"),
                    items=its, props={"dai_m": run},
                ))
