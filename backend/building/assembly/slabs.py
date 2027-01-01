"""Nền, sàn các tầng, bản đáy hầm; lỗ sàn cho cầu thang và giếng thang máy."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.building.assembly.spans import difference_loops
from backend.building.assembly.stairs import stair_hole
from backend.building.geometry.mesh import P2
from backend.building.geometry.plan import Grid, group_loops, loops_from_cells, offset_loop, rects_overlap, union_cells
from backend.building.model import Element, Extrusion
from backend.design.queries import rect

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

BASEMENT_SLAB = 0.3  # bản đáy tầng hầm (khớp FrameRules.basement_slab)


def add_slabs(asm: Assembly) -> None:
    tang = asm.bt.tang
    t = asm.st.t_slab
    g = asm.bt.ground_index
    # nền tầng 1: từ cốt sân lên ±0.00, nhô ra 5 cm làm chân nhà; phần nằm trên tầng hầm đã có sàn
    base = asm.footprint(tang[g].id)
    basement = asm.footprint(tang[g - 1].id) if g > 0 else []
    z_san = asm.bt.khu_dat.cot_san_m
    loops = difference_loops(base, basement) if basement else asm.storey_loops(base)
    for k, (outer, holes) in enumerate(group_loops(loops), start=1):
        thick = round(asm.bt.elevation(tang[g].id, outer[0]) - z_san, 6)
        asm.add(Element(
            id=f"NEN-{k}", ifc_class="IfcSlab", predefined="BASESLAB", name="Nền tầng 1", storey=tang[g].id,
            material=asm.m("nen"), origin=(0.0, 0.0, z_san),
            items=[Extrusion(offset_loop(outer, -0.05), thick, asm.m("nen"),
                             holes=[offset_loop(h, -0.05) for h in holes])],
        ))
    if g > 0:  # bản đáy BTCT dưới tầng hầm thấp nhất
        z_h = asm.bt.elevation(tang[0].id)
        for k, (outer, holes) in enumerate(group_loops(asm.storey_loops(asm.footprint(tang[0].id))), start=1):
            asm.add(Element(
                id=f"NEN-{tang[0].id}-{k}", ifc_class="IfcSlab", predefined="BASESLAB", name="Bản đáy hầm",
                storey=tang[0].id, material=asm.m("san"), origin=(0.0, 0.0, round(z_h - BASEMENT_SLAB, 6)),
                items=[Extrusion(outer, BASEMENT_SLAB, asm.m("san"), holes=holes)],
            ))
    for i in range(1, len(tang) + 1):
        # lòng khối thông tầng không có sàn ở giữa; sàn lửng là khối thường chồng trong lòng nó
        hall = {k.id for k in asm.bt.khoi if k.thong_tang and asm.active(k, i - 1) and asm.active(k, i)}
        below = [rect(k.hcn) for k in asm.bt.khoi if asm.active(k, i - 1) and k.id not in hall]
        # sàn ở ±0.00 trên tầng hầm chỉ phủ phần trên hầm: phần tầng 1 ngoài hầm đã có nền
        above = ([rect(k.hcn) for k in asm.bt.khoi if asm.active(k, i) and k.id not in hall]
                 if i < len(tang) and i != g else [])
        # mái tôn đặt thẳng lên tường, không có sàn mái (trừ chỗ còn tầng phía trên)
        ton = [rect(r.hcn) for r in asm.bt.mai if r.kieu == "ton" and r.tren_tang == tang[i - 1].id]
        storey = tang[i].id if i < len(tang) else tang[-1].id
        holes_extra = shaft_holes(asm, i)
        if ton:
            grid = Grid(below + above + ton)
            cells = (set(union_cells(grid, below + above)) - set(union_cells(grid, ton))) | set(
                union_cells(grid, above))
            loops = loops_from_cells(grid, cells) if cells else []
        else:
            loops = asm.storey_loops(below + above)
        for k, (outer, holes) in enumerate(group_loops(loops), start=1):
            level = asm.bt.top(tang[i - 1].id, outer[0])
            is_roof = i == len(tang)
            asm.add(Element(
                id=f"SAN-{storey}-{k}" if not is_roof else f"SAN-MAI-{k}", ifc_class="IfcSlab",
                predefined="ROOF" if is_roof else "FLOOR",
                name="Sàn mái" if is_roof else f"Sàn {tang[i].ten.lower()}", storey=storey,
                material=asm.m("san"), origin=(0.0, 0.0, round(level - t, 6)),
                items=[Extrusion(outer, t, asm.m("san"), holes=[*holes, *holes_extra])],
            ))


def shaft_holes(asm: Assembly, i: int) -> list[list[P2]]:
    """Lỗ sàn ở cao độ đỉnh tầng i−1 cho cầu thang bộ và giếng thang máy đi từ tầng i−1 lên tầng i."""
    tang = asm.bt.tang
    if i >= len(tang):
        return []
    out = [stair_hole(asm, st) for st in asm.stairs.values() if st.room.tang == tang[i - 1].id]
    for p in asm.bt.phong:
        if p.tang == tang[i - 1].id and p.loai == "thang_may" and any(
                q.tang == tang[i].id and q.loai == "thang_may" and rects_overlap(rect(p.hcn), rect(q.hcn))
                for q in asm.bt.phong):
            x0, y0, x1, y1 = asm.clear_rect(p)
            out.append([(x0, y0), (x0, y1), (x1, y1), (x1, y0)])
    return out
